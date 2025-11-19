from django.contrib.auth import get_user_model, password_validation
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
        help_text="Mot de passe du nouvel utilisateur.",
    )
    password_confirm = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
        help_text="Confirmation du mot de passe.",
    )

    class Meta:
        model = User
        fields = ["id", "username", "email", "contact", "password", "password_confirm"]

    def validate(self, attrs):
        pwd = attrs.get("password")
        pwd2 = attrs.get("password_confirm")
        if pwd != pwd2:
            raise serializers.ValidationError({"password_confirm": _("Les mots de passe ne correspondent pas.")})
        password_validation.validate_password(pwd)
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm", None)
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, style={"input_type": "password"})
    new_password = serializers.CharField(write_only=True, style={"input_type": "password"})
    new_password_confirm = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        user = self.context["request"].user
        old = attrs.get("old_password")
        new = attrs.get("new_password")
        new2 = attrs.get("new_password_confirm")

        if not user.check_password(old):
            raise serializers.ValidationError({"old_password": _("Ancien mot de passe incorrect.")})

        if new != new2:
            raise serializers.ValidationError({"new_password_confirm": _("Les mots de passe ne correspondent pas.")})

        password_validation.validate_password(new, user=user)
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        new = self.validated_data["new_password"]
        user.set_password(new)
        user.save()
        return user


class AdminResetPasswordSerializer(serializers.Serializer):
    """
    Reset simple de mot de passe par un admin (sans email pour l’instant).
    """
    user_id = serializers.IntegerField()
    new_password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        user_id = attrs.get("user_id")
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            raise serializers.ValidationError({"user_id": _("Utilisateur introuvable.")})

        attrs["user"] = user
        password_validation.validate_password(attrs["new_password"], user=user)
        return attrs

    def save(self, **kwargs):
        user = self.validated_data["user"]
        pwd = self.validated_data["new_password"]
        user.set_password(pwd)
        user.save()
        return user
