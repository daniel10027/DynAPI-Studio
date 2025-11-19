"""
Registry pour définir des actions custom par table.
"""

from typing import Callable, Dict, Any

ActionFunc = Callable[[Any, Any, dict], Any]


class CustomActionRegistry:
    def __init__(self):
        # {"table_name": {"action_name": func}}
        self._actions: Dict[str, Dict[str, ActionFunc]] = {}

    def register(self, table_name: str, action_name: str):
        def decorator(func: ActionFunc):
            self._actions.setdefault(table_name, {})[action_name] = func
            return func
        return decorator

    def get(self, table_name: str, action_name: str) -> ActionFunc | None:
        return self._actions.get(table_name, {}).get(action_name)


custom_actions = CustomActionRegistry()
