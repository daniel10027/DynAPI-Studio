"""
Registry pour gérer les modèles dynamiques et éviter les doubles enregistrements.
"""
from typing import Dict, Type, Optional
from django.db import models


class DynamicModelRegistry:
    def __init__(self):
        self._models: Dict[str, Type[models.Model]] = {}
        self._registered = False

    def register_model(self, model_class: Type[models.Model]) -> None:
        """Enregistre un modèle dynamique dans le registre."""
        model_name = model_class.__name__
        if model_name not in self._models:
            self._models[model_name] = model_class

    def get_model(self, model_name: str) -> Optional[Type[models.Model]]:
        """Récupère un modèle dynamique par son nom."""
        return self._models.get(model_name)

    def clear(self) -> None:
        """Vide le registre."""
        self._models.clear()
        self._registered = False


# Instance globale du registre
registry = DynamicModelRegistry()