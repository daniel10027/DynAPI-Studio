from django.core.management.base import BaseCommand
from dynapi_core.api_router import reload_dynamic_routes

class Command(BaseCommand):
    help = "Charge manuellement les routes dynamiques"

    def handle(self, *args, **options):
        try:
            registered = reload_dynamic_routes()
            self.stdout.write(
                self.style.SUCCESS(
                    f"✅ {len(registered)} tables dynamiques chargées avec succès:"
                )
            )
            for route in registered:
                self.stdout.write(f"   - {route['table']} → {route['route_prefix']}")
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"❌ Erreur lors du chargement: {e}")
            )