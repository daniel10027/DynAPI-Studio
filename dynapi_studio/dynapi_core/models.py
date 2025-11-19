from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Utilisateur principal du système DynAPI-Studio.

    Champs principaux :
    - username : identifiant unique
    - email : adresse email
    - contact : numéro de téléphone / contact
    - password : géré par AbstractUser
    """
    contact = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="Numéro de contact ou téléphone de l'utilisateur.",
    )

    def __str__(self) -> str:
        return self.username or self.email or f"User #{self.pk}"


class Role(models.Model):
    """
    Rôle fonctionnel ou métier (Admin, Manager, Lecteur, etc.).
    """
    name = models.CharField(
        max_length=100,
        unique=True,
        help_text="Nom du rôle (ex : Admin, Manager, Lecteur).",
    )
    description = models.TextField(
        blank=True,
        help_text="Description optionnelle du rôle.",
    )

    def __str__(self) -> str:
        return self.name


class UserRole(models.Model):
    """
    Permissions dynamiques par utilisateur et par table.

    Exemple :
    - user : user_1
    - table_name : 'product'
    - can_create / can_read / can_update / can_delete : booléens
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="table_permissions",
        help_text="Utilisateur concerné par ces permissions.",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="user_roles",
        help_text="Rôle lié facultatif (regroupement logique).",
    )
    table_name = models.CharField(
        max_length=150,
        help_text="Nom de la table ou du modèle concerné.",
    )

    can_create = models.BooleanField(default=False)
    can_read = models.BooleanField(default=True)
    can_update = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)

    class Meta:
        unique_together = ("user", "table_name")
        verbose_name = "Permission de table par utilisateur"
        verbose_name_plural = "Permissions de table par utilisateur"

    def __str__(self) -> str:
        return (
            f"{self.user} → {self.table_name} "
            f"(C:{self.can_create} R:{self.can_read} "
            f"U:{self.can_update} D:{self.can_delete})"
        )