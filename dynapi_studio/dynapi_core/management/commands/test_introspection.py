from django.core.management.base import BaseCommand

from dynapi_core.db_introspection import DatabaseIntrospector


class Command(BaseCommand):
    help = "Teste l'introspection des tables PostgreSQL"

    def handle(self, *args, **options):
        introspector = DatabaseIntrospector()
        tables = introspector.list_tables()

        self.stdout.write(f"Tables détectées : {len(tables)}")

        for table in tables:
            if table.startswith("django_") or table.startswith("auth_"):
                continue

            columns = introspector.get_table_columns(table)
            self.stdout.write(f"\n{table} : {len(columns)} colonnes")

            for col in columns:
                self.stdout.write(f"  - {col.name} ({col.data_type})")