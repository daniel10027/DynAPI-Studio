from __future__ import annotations

from typing import List, Dict

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework.views import APIView
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework import status

from .views import (
    HealthCheckView,
    UserViewSet,
    RoleViewSet,
    UserRoleViewSet,
    LoginView,
    RegisterView,
    ChangePasswordView,
    AdminResetPasswordView,
    AdminConfigView
)
from .generation import get_dynamic_resources, reset_dynamic_resources_cache

def is_database_ready():
    """
    Vérifie si la base de données est prête pour l'introspection.
    """
    from django.db import connection
    try:
        connection.ensure_connection()
        # Test simple pour vérifier que les tables système existent
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_tables WHERE schemaname = 'public' LIMIT 1")
        return True
    except Exception:
        return False

router = DefaultRouter()

# ---------- ViewSets "statiques" gérés à la main ----------
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")
router.register("user-roles", UserRoleViewSet, basename="user-role")

DYN_PREFIX = "dyn/"
DYN_BASENAME_PREFIX = "dyn-"


def _clear_dynamic_routes() -> None:
    """
    Supprime toutes les routes dynamiques du router (celles dont le prefix
    commence par 'dyn/' ou le basename par 'dyn-').
    """
    global router
    new_registry = []
    for prefix, viewset, basename in router.registry:
        if prefix.startswith(DYN_PREFIX) or basename.startswith(DYN_BASENAME_PREFIX):
            continue
        new_registry.append((prefix, viewset, basename))

    router.registry = new_registry

    # Nettoyer les caches internes du router DRF pour forcer la reconstruction des URLs
    if hasattr(router, "_urls"):
        router._urls = None
    if hasattr(router, "_view_paths"):
        router._view_paths = None


def _register_dynamic_routes() -> List[Dict]:
    """
    Enregistre toutes les routes dynamiques dans le router.
    """
    global router

    if not is_database_ready():
        print("[DynAPI] Base de données non prête, skip des routes dynamiques.")
        return []

    dynamic_resources = get_dynamic_resources()
    registered: List[Dict] = []

    for table_name, resources in dynamic_resources.items():
        route_prefix = f"{DYN_PREFIX}{table_name}"
        basename = f"{DYN_BASENAME_PREFIX}{table_name.replace('_', '-')}"
        router.register(route_prefix, resources.viewset, basename=basename)
        registered.append({
            "table": table_name,
            "route_prefix": route_prefix,
            "basename": basename,
        })

    # Reset des URLs cachées
    if hasattr(router, "_urls"):
        router._urls = None
    if hasattr(router, "_view_paths"):
        router._view_paths = None

    return registered


def reload_dynamic_routes() -> List[Dict]:
    """
    Réinitialise le cache de génération, supprime les anciennes routes dynamiques
    et enregistre les nouvelles. Retourne la liste des tables exposées.
    """
    reset_dynamic_resources_cache()
    _clear_dynamic_routes()
    return _register_dynamic_routes()


# Initialisation des routes dynamiques au démarrage
_register_dynamic_routes()


class DynamicReloadView(APIView):
    """
    Endpoint d'admin pour relancer la génération dynamique à chaud.

    POST /api/dyn/reload/

    Retourne la liste des tables dynamiques exposées et leurs préfixes de routes.
    """
    permission_classes = [IsAdminUser]

    def post(self, request, *args, **kwargs):
        registered = reload_dynamic_routes()
        return Response(
            {
                "detail": "Routes dynamiques rechargées.",
                "count": len(registered),
                "tables": registered,
            },
            status=status.HTTP_200_OK,
        )


urlpatterns = [
    # Santé
    path("health/", HealthCheckView.as_view(), name="health"),

    # Admin dynapi : reload routes dynamiques
    path("dyn/reload/", DynamicReloadView.as_view(), name="dyn-reload"),

    # Authentification
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/password/change/", ChangePasswordView.as_view(), name="password-change"),
    path(
        "auth/password/reset/admin/",
        AdminResetPasswordView.as_view(),
        name="password-reset-admin",
    ),

    # Routeurs ViewSets (statiques + dynamiques)
    path("", include(router.urls)),
    path("dyn/config/", AdminConfigView.as_view(), name="dyn-config"),
]