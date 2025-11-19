from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Type, List

from django.db import models, connection
from django.db.utils import ProgrammingError, OperationalError
from rest_framework import serializers, viewsets, status
from rest_framework.response import Response

from .db_introspection import TableInfo, ColumnInfo, DatabaseIntrospector
from .permissions import TablePermission
from .dynamic_registry import registry

from .hooks import validation_hooks

# Filtrage / recherche avancés
from rest_framework.filters import SearchFilter, OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend

from .custom_actions import custom_actions
from rest_framework.decorators import action


@dataclass
class GeneratedResources:
    model: Type[models.Model]
    serializer: Type[serializers.ModelSerializer]
    viewset: Type[viewsets.ModelViewSet]


# Cache global pour éviter de régénérer à chaque appel
_DYNAMIC_RESOURCES_CACHE: Dict[str, GeneratedResources] | None = None

# Tables qu'on NE veut PAS exposer dynamiquement
EXCLUDED_TABLES: set[str] = {
    "django_migrations",
    "django_content_type",
    "django_admin_log",
    "django_session",
    "auth_permission",
    "auth_group",
    "auth_group_permissions",
    "auth_user_groups",
    "auth_user_user_permissions",
    # Tables dynapi_core (modèles gérés à la main)
    "dynapi_core_user",
    "dynapi_core_role",
    "dynapi_core_userrole",
    # Tables techniques liées à l'auth / tokens qu'on ne veut pas exposer
    "authtoken_token",
    "dynapi_core_user_groups",
    "dynapi_core_user_user_permissions",
}


class APIGenerator:
    def __init__(self) -> None:
        self.introspector = DatabaseIntrospector()
        self._resources: Dict[str, GeneratedResources] = {}

    def build_all(self) -> Dict[str, GeneratedResources]:
        """
        Génère les ressources pour toutes les tables (sauf EXCLUDED_TABLES).
        """
        if self._resources:
            return self._resources

        try:
            tables_info: List[TableInfo] = self.introspector.get_all_tables_info()
        except (ProgrammingError, OperationalError):
            # Base pas prête (migrations en cours, DB down, etc.) → on ne génère rien
            self._resources = {}
            return self._resources

        # Nettoyer le registre avant de générer de nouveaux modèles
        registry.clear()

        # Première passe : créer tous les modèles sans les FK
        temp_models = {}
        for table_info in tables_info:
            if table_info.name in EXCLUDED_TABLES:
                continue
            if not table_info.columns:
                print(f"[DynAPI] Table '{table_info.name}' ignorée : aucune colonne détectée.")
                continue

            try:
                # Créer le modèle sans FK d'abord
                model_cls = self._create_model_skeleton(table_info)
                temp_models[table_info.name] = model_cls
            except Exception as e:
                import traceback
                print(f"[DynAPI] Erreur génération table '{table_info.name}':")
                traceback.print_exc()
                continue

        # Deuxième passe : créer les ressources complètes avec FK
        for table_info in tables_info:
            if table_info.name in EXCLUDED_TABLES or table_info.name not in temp_models:
                continue

            try:
                resources = self.generate_for_table(table_info, temp_models)
                self._resources[table_info.name] = resources
                # Enregistrer le modèle dans le registre
                registry.register_model(resources.model)
            except Exception as e:
                import traceback
                print(f"[DynAPI] Erreur finalisation table '{table_info.name}':")
                traceback.print_exc()
                continue

        return self._resources

    def _create_model_skeleton(self, table_info: TableInfo) -> Type[models.Model]:
        """
        Crée un modèle de base sans ForeignKey pour éviter les dépendances circulaires.
        """
        attrs: Dict[str, object] = {}

        # Définition des champs NON ForeignKey d'abord
        for col in table_info.columns:
            # Pour l'instant, on ignore les FK
            if col.foreign_table:
                continue

            field = self._django_field_from_column(col, skip_fk=True)
            if field is not None:
                attrs[col.name] = field

        # Meta interne
        class Meta:
            db_table = table_info.name
            managed = False
            app_label = "dynapi_core"

        attrs["Meta"] = Meta
        attrs["__module__"] = "dynapi_core.dynamic_models"

        class_name = self._model_name_from_table(table_info.name)
        model_cls = type(class_name, (models.Model,), attrs)

        return model_cls

    def generate_for_table(self, table_info: TableInfo, temp_models: Dict) -> GeneratedResources:
        """
        Génère les classes dynamiques complètes pour une table donnée.
        """
        model_cls = self._enhance_model_with_fk(table_info, temp_models)
        serializer_cls = self._create_serializer_class(table_info, model_cls)
        viewset_cls = self._create_viewset_class(table_info, model_cls, serializer_cls)

        return GeneratedResources(
            model=model_cls,
            serializer=serializer_cls,
            viewset=viewset_cls,
        )

    def _enhance_model_with_fk(self, table_info: TableInfo, temp_models: Dict) -> Type[models.Model]:
        """
        Ajoute les ForeignKey au modèle skeleton.
        """
        model_cls = temp_models[table_info.name]

        # Ajouter les ForeignKey
        for col in table_info.columns:
            if col.foreign_table and col.foreign_table in temp_models:
                field = self._create_foreign_key_field(col, temp_models)
                if field:
                    setattr(model_cls, col.name, field)

        return model_cls

    def _create_foreign_key_field(self, col: ColumnInfo, temp_models: Dict) -> models.ForeignKey | None:
        """
        Crée un champ ForeignKey en utilisant les modèles temporaires.
        """
        if col.foreign_table not in temp_models:
            return None

        rel_model = temp_models[col.foreign_table]

        field_kwargs = {
            "null": col.is_nullable,
            "blank": col.is_nullable,
            "db_column": col.name,
            "on_delete": models.DO_NOTHING,
        }

        return models.ForeignKey(rel_model, **field_kwargs)

    def _model_name_from_table(self, table_name: str) -> str:
        parts = table_name.split("_")
        camel = "".join(p.capitalize() for p in parts if p)
        return f"Dynamic{camel or 'Table'}"

    def _django_field_from_column(self, col: ColumnInfo, skip_fk: bool = False) -> models.Field | None:
        """
        Mappe un type PostgreSQL vers un Field Django basique.
        """
        if col.foreign_table and not skip_fk:
            # Les FK sont gérées séparément
            return None

        data_type = (col.data_type or "").lower()
        field_kwargs = {
            "null": col.is_nullable,
            "blank": col.is_nullable,
        }

        # Clé primaire simple → AutoField
        if col.is_primary_key and not col.foreign_table:
            return models.AutoField(primary_key=True)

        # Types entiers
        if "integer" in data_type or data_type.startswith("int"):
            return models.IntegerField(**field_kwargs)

        if "bigint" in data_type:
            return models.BigIntegerField(**field_kwargs)

        if "smallint" in data_type:
            return models.SmallIntegerField(**field_kwargs)

        # Booléen
        if "boolean" in data_type:
            return models.BooleanField(**field_kwargs)

        # Texte / Char
        if "character varying" in data_type or "varchar" in data_type:
            max_length = 255
            if "(" in data_type and ")" in data_type:
                try:
                    length_part = data_type.split("(", 1)[1].split(")", 1)[0]
                    max_length = int(length_part)
                except Exception:
                    max_length = 255
            return models.CharField(max_length=max_length, **field_kwargs)

        if data_type == "text":
            return models.TextField(**field_kwargs)

        # Numérique
        if "numeric" in data_type or "decimal" in data_type:
            return models.DecimalField(
                max_digits=20,
                decimal_places=6,
                **field_kwargs,
            )

        if "double precision" in data_type or data_type == "float8":
            return models.FloatField(**field_kwargs)

        # Dates / heures
        if data_type.startswith("timestamp"):
            return models.DateTimeField(**field_kwargs)

        if data_type == "date":
            return models.DateField(**field_kwargs)

        if data_type.startswith("time"):
            return models.TimeField(**field_kwargs)

        # UUID
        if "uuid" in data_type:
            from django.db.models import UUIDField
            return UUIDField(**field_kwargs)

        # Types ENUM ou inconnus → fallback TextField
        return models.TextField(**field_kwargs)

    def _create_serializer_class(
            self,
            table_info: TableInfo,
            model_cls: Type[models.Model],
    ) -> Type[serializers.ModelSerializer]:
        class DynamicSerializer(serializers.ModelSerializer):
            class Meta:
                model = model_cls
                fields = "__all__"

        serializer_name = f"{model_cls.__name__}Serializer"
        DynamicSerializer.__name__ = serializer_name
        return DynamicSerializer

    def _create_viewset_class(
            self,
            table_info: TableInfo,
            model_cls: Type[models.Model],
            serializer_cls: Type[serializers.ModelSerializer],
    ) -> Type[viewsets.ModelViewSet]:
        # Préparation pour optimisation (select_related)
        fk_fields = [
            f.name
            for f in model_cls._meta.get_fields()
            if isinstance(getattr(f, "remote_field", None), models.ForeignObjectRel) is False
            and isinstance(f, models.ForeignKey)
        ]



        class DynamicViewSet(viewsets.ModelViewSet):
            """
            ViewSet dynamique généré à partir de la table PostgreSQL.
            """
            table_name = table_info.name
            queryset = model_cls.objects.select_related(*fk_fields).all()
            serializer_class = serializer_cls
            permission_classes = [TablePermission]
            table_name = table_name


            filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
            # Tous les champs → filtrables
            filterset_fields = [f.name for f in model_cls._meta.get_fields()
                                if getattr(f, "name", None)
                                and not f.many_to_many
                                and not f.one_to_many]
            # Recherche sur les champs texte
            search_fields = [f.name for f in model_cls._meta.get_fields()
                             if isinstance(f, models.CharField) or isinstance(f, models.TextField)]
            ordering_fields = filterset_fields
            ordering = ["-pk"]

            def perform_create(self, serializer):
                data = dict(serializer.validated_data)
                instance = model_cls()
                # Hooks avant save
                validation_hooks.run(
                    table_name=self.table_name,
                    instance=instance,
                    data=data,
                    action="create",
                    user=self.request.user,
                )
                instance = serializer.save()
                self._notify_ws("created", instance)

            def perform_update(self, serializer):
                instance = self.get_object()
                data = dict(serializer.validated_data)
                validation_hooks.run(
                    table_name=self.table_name,
                    instance=instance,
                    data=data,
                    action="update",
                    user=self.request.user,
                )
                instance = serializer.save()
                self._notify_ws("updated", instance)

            def perform_destroy(self, instance):
                self._notify_ws("deleted", instance)
                return super().perform_destroy(instance)

            def _notify_ws(self, event_type: str, instance):
                """
                Notifie via WebSocket (channels) si configuré.
                """
                try:
                    from asgiref.sync import async_to_sync
                    from channels.layers import get_channel_layer

                    channel_layer = get_channel_layer()
                    if not channel_layer:
                        return
                    group_name = f"dynapi_{self.table_name}"
                    payload = {
                        "type": "dynapi.event",
                        "event": event_type,
                        "table": self.table_name,
                        "pk": instance.pk,
                    }
                    async_to_sync(channel_layer.group_send)(group_name, payload)
                except Exception:
                    # On ne casse pas la requête HTTP pour un problème WS
                    pass

            @action(detail=True, methods=["post"], url_path="action/(?P<action_name>[^/.]+)")
            def custom_action(self, request, pk=None, action_name=None):
                """
                Endpoint générique pour les actions custom d'une ressource.
                POST /api/dyn/<table>/<pk>/action/<action_name>/
                Body JSON → payload transmis à la fonction custom.
                """
                instance = self.get_object()
                func = custom_actions.get(self.table_name, action_name)
                if not func:
                    return Response(
                        {"detail": f"Action '{action_name}' non définie pour {self.table_name}."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                result = func(instance, request.user, request.data or {})
                return Response(result, status=status.HTTP_200_OK)

        viewset_name = f"{model_cls.__name__}ViewSet"
        DynamicViewSet.__name__ = viewset_name
        return DynamicViewSet


def get_dynamic_resources() -> Dict[str, GeneratedResources]:
    global _DYNAMIC_RESOURCES_CACHE

    if _DYNAMIC_RESOURCES_CACHE is not None:
        return _DYNAMIC_RESOURCES_CACHE

    try:
        connection.ensure_connection()
    except Exception:
        _DYNAMIC_RESOURCES_CACHE = {}
        return _DYNAMIC_RESOURCES_CACHE

    generator = APIGenerator()
    _DYNAMIC_RESOURCES_CACHE = generator.build_all()
    return _DYNAMIC_RESOURCES_CACHE


def reset_dynamic_resources_cache() -> None:
    global _DYNAMIC_RESOURCES_CACHE
    _DYNAMIC_RESOURCES_CACHE = None
    registry.clear()