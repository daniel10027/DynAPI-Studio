from django.apps import AppConfig

class DynapiCoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dynapi_core"
    verbose_name = "DynAPI Studio Core"

    def ready(self):
        """
        Désactivé temporairement pour éviter les conflits de chargement.
        Les routes seront chargées à la demande via l'endpoint /api/dyn/reload/
        """
        pass