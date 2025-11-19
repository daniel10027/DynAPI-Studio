from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.db import models

from .models import UserRole
from .generation import get_dynamic_resources, reset_dynamic_resources_cache
from . import api_router


User = get_user_model()


class DynamicAPIPipelineTests(TestCase):
    """
    Tests de bout en bout pour le pipeline DynAPI-Studio :

    - Création de tables dynamiques en SQL brut
    - Introspection PostgreSQL
    - Génération des modèles / serializers / viewsets
    - Enregistrement dans le router DRF
    - Permissions basées sur UserRole
    """

    @classmethod
    def setUpTestData(cls):
        # Création de deux tables dynamiques dans la base de tests
        # 1) Table parent : test_dynamic_table
        # 2) Table enfant : test_dynamic_child avec ForeignKey(parent_id)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS test_dynamic_table (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE
                );
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS test_dynamic_child (
                    id SERIAL PRIMARY KEY,
                    parent_id INTEGER NOT NULL REFERENCES test_dynamic_table(id),
                    label VARCHAR(100) NOT NULL
                );
                """
            )

        # Forcer la régénération des ressources dynamiques
        reset_dynamic_resources_cache()
        # Recharger les routes dynamiques dans le router
        api_router.reload_dynamic_routes()

        # Générer les ressources pour inspecter les modèles
        cls._resources = get_dynamic_resources()

        # Créer un utilisateur de test + permissions pour les deux tables
        cls.user = User.objects.create_user(
            username="test_user",
            email="testuser@example.com",
            password="TestUser@1234",
        )
        # Permissions sur la table parent
        UserRole.objects.create(
            user=cls.user,
            role=None,
            table_name="test_dynamic_table",
            can_create=True,
            can_read=True,
            can_update=True,
            can_delete=False,
        )
        # Permissions sur la table enfant
        UserRole.objects.create(
            user=cls.user,
            role=None,
            table_name="test_dynamic_child",
            can_create=True,
            can_read=True,
            can_update=True,
            can_delete=True,
        )

        # Admin pour tester le reload endpoint
        cls.admin = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="Admin@1234",
        )

    def setUp(self):
        self.client = APIClient()

    def test_dynamic_models_generated(self):
        """
        Vérifie que les modèles dynamiques ont bien été générés
        pour les tables créées.
        """
        self.assertIn("test_dynamic_table", self._resources)
        self.assertIn("test_dynamic_child", self._resources)

        parent_model = self._resources["test_dynamic_table"].model
        child_model = self._resources["test_dynamic_child"].model

        # Vérifier la présence des champs de base
        parent_fields = {f.name: f for f in parent_model._meta.get_fields()}
        self.assertIn("id", parent_fields)
        self.assertIn("name", parent_fields)
        self.assertIn("is_active", parent_fields)

        # Vérifier que parent_id est bien une ForeignKey dans la table enfant
        child_fields = {f.name: f for f in child_model._meta.get_fields()}
        self.assertIn("parent_id", child_fields)
        parent_id_field = child_fields["parent_id"]
        self.assertTrue(isinstance(parent_id_field, models.ForeignKey))
        self.assertEqual(parent_id_field.db_column, "parent_id")

    def test_dynamic_crud_with_permissions(self):
        """
        Vérifie qu'un utilisateur avec des UserRole appropriés peut
        effectuer des opérations CRUD sur les routes dynamiques.
        """
        self.client.force_authenticate(user=self.user)

        # 1) Création d'un enregistrement dans test_dynamic_table
        resp_create_parent = self.client.post(
            "/api/dyn/test_dynamic_table/",
            {"name": "Parent 1", "is_active": True},
            format="json",
        )
        self.assertEqual(resp_create_parent.status_code, status.HTTP_201_CREATED)
        parent_id = resp_create_parent.data.get("id")
        self.assertIsNotNone(parent_id)

        # 2) Lecture (liste) sur la table parent
        resp_list_parent = self.client.get("/api/dyn/test_dynamic_table/")
        self.assertEqual(resp_list_parent.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(resp_list_parent.data), 1)

        # 3) Création dans la table enfant avec la FK
        resp_create_child = self.client.post(
            "/api/dyn/test_dynamic_child/",
            {"parent_id": parent_id, "label": "Child 1"},
            format="json",
        )
        self.assertEqual(resp_create_child.status_code, status.HTTP_201_CREATED)
        child_id = resp_create_child.data.get("id")
        self.assertIsNotNone(child_id)

        # 4) Lecture détail enfant
        resp_child_detail = self.client.get(
            f"/api/dyn/test_dynamic_child/{child_id}/"
        )
        self.assertEqual(resp_child_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_child_detail.data["label"], "Child 1")

        # 5) Update sur parent (autorisé)
        resp_update_parent = self.client.patch(
            f"/api/dyn/test_dynamic_table/{parent_id}/",
            {"name": "Parent 1 - updated"},
            format="json",
        )
        self.assertEqual(resp_update_parent.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_update_parent.data["name"], "Parent 1 - updated")

        # 6) Delete sur parent (interdit car can_delete=False)
        resp_delete_parent = self.client.delete(
            f"/api/dyn/test_dynamic_table/{parent_id}/"
        )
        self.assertEqual(resp_delete_parent.status_code, status.HTTP_403_FORBIDDEN)

        # 7) Delete sur enfant (autorisé car can_delete=True sur test_dynamic_child)
        resp_delete_child = self.client.delete(
            f"/api/dyn/test_dynamic_child/{child_id}/"
        )
        self.assertEqual(resp_delete_child.status_code, status.HTTP_204_NO_CONTENT)

    def test_dynamic_reload_endpoint(self):
        """
        Vérifie que l'endpoint d'admin /api/dyn/reload/ fonctionne
        et renvoie bien la liste des tables dynamiques exposées.
        """
        self.client.force_authenticate(user=self.admin)

        resp = self.client.post("/api/dyn/reload/", {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("tables", resp.data)
        tables = [t["table"] for t in resp.data["tables"]]
        self.assertIn("test_dynamic_table", tables)
        self.assertIn("test_dynamic_child", tables)
