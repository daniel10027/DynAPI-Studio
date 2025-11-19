import json
from typing import Dict, Any, List
from django.contrib.auth import get_user_model

from .models import UserRole, Role

User = get_user_model()


def export_api_config() -> Dict[str, Any]:
    """
    Exporte la configuration de base de DynAPI :
    - Roles
    - UserRole
    """
    roles = list(
        Role.objects.all().values("id", "name", "description")
    )
    userroles = list(
        UserRole.objects.all().values(
            "user_id",
            "role_id",
            "table_name",
            "can_create",
            "can_read",
            "can_update",
            "can_delete",
        )
    )
    return {
        "roles": roles,
        "userroles": userroles,
    }


def import_api_config(config: Dict[str, Any]) -> Dict[str, int]:
    """
    Importe une configuration d'API (roles + userroles).
    Suppose que les users existent déjà (user_id).
    """
    role_map: Dict[str, int] = {}
    created_roles = 0

    for r in config.get("roles", []):
        role, created = Role.objects.get_or_create(
            name=r["name"],
            defaults={"description": r.get("description", "")},
        )
        role_map[r["name"]] = role.id
        if created:
            created_roles += 1

    created_ur, updated_ur = 0, 0
    for ur in config.get("userroles", []):
        role_id = ur.get("role_id")
        if isinstance(role_id, str):
            role_id = role_map.get(role_id)

        obj, created = UserRole.objects.update_or_create(
            user_id=ur["user_id"],
            table_name=ur["table_name"],
            defaults={
                "role_id": role_id,
                "can_create": ur["can_create"],
                "can_read": ur["can_read"],
                "can_update": ur["can_update"],
                "can_delete": ur["can_delete"],
            },
        )
        if created:
            created_ur += 1
        else:
            updated_ur += 1

    return {
        "roles_created": created_roles,
        "userroles_created": created_ur,
        "userroles_updated": updated_ur,
    }
