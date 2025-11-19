"""
Système simple de hooks de validation pour les modèles dynamiques.

Principe :
- Un registre global basé sur le nom de table (db_table) et le nom de champ.
- Chaque hook reçoit (instance, data, action, user) et peut lever une ValidationError.
"""

from typing import Callable, Dict, Any, Optional
from rest_framework.exceptions import ValidationError

HookFunc = Callable[[Any, dict, str, Any], None]


class ValidationHookRegistry:
    def __init__(self):
        # ex: {"public.product": {"price": [func1, func2], "__table__": [func3]}}
        self._hooks: Dict[str, Dict[str, list[HookFunc]]] = {}

    def register(
        self,
        table_name: str,
        field_name: Optional[str] = None,
        func: Optional[HookFunc] = None,
    ):
        """
        Usage décorateur:
        @validation_hooks.register("product", "price")
        def check_price(instance, data, action, user): ...
        """
        if func is None:
            def decorator(f: HookFunc):
                self._add(table_name, field_name, f)
                return f
            return decorator
        self._add(table_name, field_name, func)
        return func

    def _add(self, table_name: str, field_name: Optional[str], func: HookFunc):
        table_key = table_name
        if table_key not in self._hooks:
            self._hooks[table_key] = {}
        field_key = field_name or "__table__"
        self._hooks[table_key].setdefault(field_key, []).append(func)

    def run(
        self,
        table_name: str,
        instance: Any,
        data: dict,
        action: str,
        user: Any,
    ):
        errors = {}
        table_hooks = self._hooks.get(table_name, {})
        # Hooks au niveau table
        for func in table_hooks.get("__table__", []):
            try:
                func(instance, data, action, user)
            except ValidationError as exc:
                errors.setdefault("non_field_errors", []).extend(exc.detail)

        # Hooks par champ
        for field_name, value in data.items():
            for func in table_hooks.get(field_name, []):
                try:
                    func(instance, data, action, user)
                except ValidationError as exc:
                    errors.setdefault(field_name, []).extend(exc.detail)

        if errors:
            raise ValidationError(errors)


validation_hooks = ValidationHookRegistry()
