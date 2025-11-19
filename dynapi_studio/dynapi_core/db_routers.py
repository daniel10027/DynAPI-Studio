from typing import Optional
from django.db import models


class DynAPIDatabaseRouter:
    """
    Route les modèles dynapi_core.dynamic_models vers différentes DB
    en fonction de logiques de naming (préfixes de table, config, etc.).
    """

    def db_for_read(self, model: type[models.Model], **hints) -> Optional[str]:
        if model.__module__ == "dynapi_core.dynamic_models":
            table = model._meta.db_table
            # Exemple: les tables commençant par "ext_" vont sur 'secondary'
            if table.startswith("ext_"):
                return "secondary"
        return None

    def db_for_write(self, model: type[models.Model], **hints) -> Optional[str]:
        return self.db_for_read(model, **hints)

    def allow_relation(self, obj1, obj2, **hints):
        return None

    def allow_migrate(self, db: str, app_label: str, model_name: str | None = None, **hints):
        # Les modèles dynamiques sont managed=False, donc pas de migrations.
        return None
