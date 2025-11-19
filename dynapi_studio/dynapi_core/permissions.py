from typing import Any

from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import UserRole


class TablePermission(BasePermission):
    """
    Permission DRF basée sur le contenu de la table UserRole.

    On suppose qu'une vue qui utilise cette permission définit un attribut
    `table_name` (ex : 'product', 'customer', etc.).
    """

    message = "Vous n'avez pas les permissions nécessaires pour cette ressource."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        table_name = getattr(view, "table_name", None)
        if not table_name:
            # Si la vue n'a pas de table_name, on laisse passer (à affiner ensuite)
            return True

        try:
            perm = UserRole.objects.get(user=user, table_name=table_name)
        except UserRole.DoesNotExist:
            # Par défaut, pas de permission explicite → refus
            return False

        if request.method in SAFE_METHODS:
            return perm.can_read

        if request.method == "POST":
            return perm.can_create
        if request.method in ("PUT", "PATCH"):
            return perm.can_update
        if request.method == "DELETE":
            return perm.can_delete

        return False
