#!/usr/bin/env python
import os
import sys


def main() -> None:
    """Point d’entrée principal de la ligne de commande Django."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "dynapi_studio.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
            raise ImportError(
                "Impossible d'importer Django. Vérifie que Django est bien installé "
                "et que ton environnement virtuel est activé."
            ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()