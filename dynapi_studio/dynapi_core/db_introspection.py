from dataclasses import dataclass
from typing import List, Dict, Optional

from django.db import connection


@dataclass
class ColumnInfo:
    """
    Informations sur une colonne d'une table PostgreSQL.
    """
    name: str
    data_type: str
    is_nullable: bool
    is_primary_key: bool = False
    foreign_table: Optional[str] = None
    foreign_column: Optional[str] = None


@dataclass
class TableInfo:
    """
    Informations sur une table PostgreSQL :
    - nom
    - liste des colonnes
    """
    name: str
    columns: List[ColumnInfo]


class DatabaseIntrospector:
    """
    Service d'introspection de la base PostgreSQL.

    Permet de récupérer :
    - la liste des tables (schéma public)
    - la liste des colonnes par table
    - les relations de type ForeignKey
    """

    def list_tables(self) -> List[str]:
        """
        Retourne la liste des tables du schéma 'public'.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT tablename
                FROM pg_catalog.pg_tables
                WHERE schemaname = 'public'
                ORDER BY tablename;
                """
            )
            rows = cursor.fetchall()
        return [r[0] for r in rows]

    def _get_foreign_keys(self, table_name: str) -> Dict[str, Dict[str, str]]:
        """
        Retourne un dict {column_name: {"foreign_table": ..., "foreign_column": ...}}
        pour toutes les ForeignKey de la table.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    kcu.column_name,
                    ccu.table_name AS foreign_table_name,
                    ccu.column_name AS foreign_column_name
                FROM information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                    ON tc.constraint_name = kcu.constraint_name
                    AND tc.table_schema = kcu.table_schema
                JOIN information_schema.constraint_column_usage AS ccu
                    ON ccu.constraint_name = tc.constraint_name
                    AND ccu.table_schema = tc.table_schema
                WHERE tc.constraint_type = 'FOREIGN KEY'
                  AND tc.table_schema = 'public'
                  AND tc.table_name = %s;
                """,
                [table_name],
            )
            rows = cursor.fetchall()

        fk_map: Dict[str, Dict[str, str]] = {}
        for column_name, foreign_table, foreign_column in rows:
            fk_map[column_name] = {
                "foreign_table": foreign_table,
                "foreign_column": foreign_column,
            }
        return fk_map

    def get_table_columns(self, table_name: str) -> List[ColumnInfo]:
        """
        Retourne la liste des colonnes pour une table donnée.
        """
        fk_map = self._get_foreign_keys(table_name)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    a.attname AS column_name,
                    pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
                    NOT a.attnotnull AS is_nullable,
                    coalesce(i.indisprimary, false) AS is_primary_key
                FROM pg_attribute a
                JOIN pg_class c ON a.attrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                LEFT JOIN pg_index i
                    ON c.oid = i.indrelid
                    AND a.attnum = ANY(i.indkey)
                    AND i.indisprimary = true
                WHERE
                    n.nspname = 'public'
                    AND c.relname = %s
                    AND a.attnum > 0
                    AND NOT a.attisdropped
                ORDER BY a.attnum;
                """,
                [table_name],
            )
            rows = cursor.fetchall()

        columns: List[ColumnInfo] = []
        for column_name, data_type, is_nullable, is_primary in rows:
            fk_info = fk_map.get(column_name)
            foreign_table = fk_info["foreign_table"] if fk_info else None
            foreign_column = fk_info["foreign_column"] if fk_info else None
            columns.append(
                ColumnInfo(
                    name=column_name,
                    data_type=data_type,
                    is_nullable=is_nullable,
                    is_primary_key=is_primary,
                    foreign_table=foreign_table,
                    foreign_column=foreign_column,
                )
            )

        return columns

    def get_all_tables_info(self) -> List[TableInfo]:
        """
        Retourne la liste des TableInfo pour toutes les tables du schéma public.
        """
        tables = self.list_tables()
        return [
            TableInfo(name=t, columns=self.get_table_columns(t))
            for t in tables
        ]
