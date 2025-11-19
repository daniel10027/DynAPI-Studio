from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Role, UserRole

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "contact"]


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "name", "description"]


class UserRoleSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        source="user",
        write_only=True,
    )

    class Meta:
        model = UserRole
        fields = [
            "id",
            "user",
            "user_id",
            "role",
            "table_name",
            "can_create",
            "can_read",
            "can_update",
            "can_delete",
        ]


class UserRoleBulkUpdateSerializer(serializers.Serializer):
    """
    Payload pour mettre à jour en masse les permissions d'une liste de UserRole.
    """
    ids = serializers.ListField(
        child=serializers.IntegerField(),
        help_text="Liste des IDs UserRole à mettre à jour.",
    )
    can_create = serializers.BooleanField(required=False)
    can_read = serializers.BooleanField(required=False)
    can_update = serializers.BooleanField(required=False)
    can_delete = serializers.BooleanField(required=False)


class UserRoleBulkAssignSerializer(serializers.Serializer):
    """
    Créer ou mettre à jour des permissions pour plusieurs tables en une fois.
    """
    user_id = serializers.IntegerField()
    role_id = serializers.IntegerField(required=False, allow_null=True)
    table_names = serializers.ListField(
        child=serializers.CharField(),
        help_text="Liste des noms de tables concernées.",
    )
    can_create = serializers.BooleanField(default=False)
    can_read = serializers.BooleanField(default=True)
    can_update = serializers.BooleanField(default=False)
    can_delete = serializers.BooleanField(default=False)
