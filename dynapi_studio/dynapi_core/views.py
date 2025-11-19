from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from django.db.models import Q

from .models import Role, UserRole
from .serializers import (
    UserSerializer,
    RoleSerializer,
    UserRoleSerializer,
    UserRoleBulkUpdateSerializer,
    UserRoleBulkAssignSerializer,
)
from .auth_serializers import (
    RegisterSerializer,
    ChangePasswordSerializer,
    AdminResetPasswordSerializer,
)

from .api_config import export_api_config, import_api_config

User = get_user_model()


# =========================
#  Health check
# =========================
class HealthCheckView(APIView):
    """
    Endpoint simple pour vérifier que l'API DynAPI-Studio fonctionne.
    """
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        return Response(
            {"status": "ok", "message": "DynAPI-Studio is running."},
            status=status.HTTP_200_OK,
        )


# =========================
#  Auth / JWT
# =========================
class DynAPITokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Serializer JWT custom pour inclure quelques infos utilisateur.
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Infos supplémentaires dans le payload
        token["username"] = user.username
        token["email"] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        update_last_login(None, user)
        data["user"] = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "contact": getattr(user, "contact", None),
        }
        return data


class LoginView(TokenObtainPairView):
    """
    Endpoint de login JWT : renvoie access + refresh + infos user.
    """
    permission_classes = [AllowAny]
    serializer_class = DynAPITokenObtainPairSerializer


class RegisterView(APIView):
    """
    Endpoint d'inscription d'un nouvel utilisateur.
    Renvoie aussi un couple de tokens access/refresh.
    """
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        data = {
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "contact": user.contact,
            },
            "tokens": {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
        }
        return Response(data, status=status.HTTP_201_CREATED)


class ChangePasswordView(APIView):
    """
    Endpoint pour permettre à un utilisateur authentifié de changer son mot de passe.
    """
    def post(self, request, *args, **kwargs):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        return Response(
            {"detail": "Mot de passe mis à jour avec succès."},
            status=status.HTTP_200_OK,
        )


class AdminResetPasswordView(APIView):
    """
    Endpoint d'admin pour reset le mot de passe d'un utilisateur.
    (pas d'email pour le moment, purement API interne)
    """
    permission_classes = [IsAdminUser]

    def post(self, request, *args, **kwargs):
        serializer = AdminResetPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        return Response(
            {
                "detail": "Mot de passe réinitialisé.",
                "user": {"id": user.id, "username": user.username},
            },
            status=status.HTTP_200_OK,
        )


# =========================
#  ViewSets métier (User / Role / UserRole)
# =========================
class UserViewSet(viewsets.ModelViewSet):
    """
    CRUD de base pour les utilisateurs DynAPI-Studio.
    """
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer

    @action(detail=False, methods=["get"])
    def me(self, request):
        if not request.user.is_authenticated:
            return Response(
                {"detail": "Non authentifié."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)


class RoleViewSet(viewsets.ModelViewSet):
    queryset = Role.objects.all().order_by("name")
    serializer_class = RoleSerializer



class UserRoleViewSet(viewsets.ModelViewSet):
    queryset = UserRole.objects.select_related("user", "role").all().order_by("id")
    serializer_class = UserRoleSerializer

    def get_queryset(self):
        """
        Filtrage avancé:
        - ?user=ID ou ?user_username=xxx
        - ?table_name=xxx
        - ?role=ID
        - ?search=texte (username/email/table_name)
        """
        qs = super().get_queryset()
        user_id = self.request.query_params.get("user")
        user_username = self.request.query_params.get("user_username")
        table_name = self.request.query_params.get("table_name")
        role_id = self.request.query_params.get("role")
        search = self.request.query_params.get("search")

        if user_id:
            qs = qs.filter(user_id=user_id)
        if user_username:
            qs = qs.filter(user__username__icontains=user_username)
        if table_name:
            qs = qs.filter(table_name__icontains=table_name)
        if role_id:
            qs = qs.filter(role_id=role_id)
        if search:
            qs = qs.filter(
                Q(user__username__icontains=search)
                | Q(user__email__icontains=search)
                | Q(table_name__icontains=search)
            )
        return qs

    @action(detail=False, methods=["post"], url_path="bulk-update")
    def bulk_update_permissions(self, request):
        """
        POST /api/user-roles/bulk-update/
        {
          "ids": [1,2,3],
          "can_create": true,
          "can_read": true,
          ...
        }
        """
        serializer = UserRoleBulkUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        ids = data.pop("ids")

        qs = self.get_queryset().filter(id__in=ids)
        updated = 0
        for ur in qs:
            for field in ("can_create", "can_read", "can_update", "can_delete"):
                if field in data:
                    setattr(ur, field, data[field])
            ur.save()
            updated += 1

        return Response(
            {"detail": f"{updated} permissions mises à jour."},
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"], url_path="bulk-assign")
    def bulk_assign_permissions(self, request):
        """
        POST /api/user-roles/bulk-assign/
        Permet de créer/mettre à jour les droits d'un user sur plusieurs tables.

        {
          "user_id": 1,
          "role_id": 2,      // optionnel
          "table_names": ["product", "order"],
          "can_create": true,
          "can_read": true,
          "can_update": false,
          "can_delete": false
        }
        """
        serializer = UserRoleBulkAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user_id = data["user_id"]
        role_id = data.get("role_id")
        table_names = data["table_names"]

        created, updated = 0, 0
        for table_name in table_names:
            ur, is_created = UserRole.objects.get_or_create(
                user_id=user_id,
                table_name=table_name,
                defaults={
                    "role_id": role_id,
                    "can_create": data["can_create"],
                    "can_read": data["can_read"],
                    "can_update": data["can_update"],
                    "can_delete": data["can_delete"],
                },
            )
            if not is_created:
                ur.role_id = role_id
                ur.can_create = data["can_create"]
                ur.can_read = data["can_read"]
                ur.can_update = data["can_update"]
                ur.can_delete = data["can_delete"]
                ur.save()
                updated += 1
            else:
                created += 1

        return Response(
            {
                "detail": "Permissions appliquées.",
                "created": created,
                "updated": updated,
            },
            status=status.HTTP_200_OK,
        )


from .api_config import export_api_config, import_api_config

# ...

class AdminConfigView(APIView):
    """
    Export / import de la configuration DynAPI.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, *args, **kwargs):
        """
        GET /api/dyn/config/ → renvoie un JSON complet de la config.
        """
        conf = export_api_config()
        return Response(conf, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        """
        POST /api/dyn/config/ avec le JSON exporté → applique la config.
        """
        result = import_api_config(request.data)
        return Response(result, status=status.HTTP_200_OK)
