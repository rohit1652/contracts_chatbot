"""
Tests for the database migration runner.

These tests pin the contract that MigrationManager talks to the database
exclusively through the pool-backed PostgresDBUtils context manager
(`with PostgresDBUtils() as db: db.cursor.execute(...)`).
"""
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.db.migrations import Migration, MigrationManager


def _wire_db_utils(mock_db_utils, fetchall_result=None):
    """
    Configure a patched PostgresDBUtils mock to behave as a context manager.

    Returns the mock cursor so assertions can inspect executed SQL.
    """
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = fetchall_result or []

    mock_db = MagicMock()
    mock_db.cursor = mock_cursor

    mock_instance = mock_db_utils.return_value
    mock_instance.__enter__.return_value = mock_db
    mock_instance.__exit__.return_value = False

    return mock_cursor


class TestMigrationManager:
    """Regression tests for the previously-broken migration runner."""

    @patch('src.db.migrations.PostgresDBUtils')
    def test_constructs_and_ensures_migrations_table(self, mock_db_utils):
        """MigrationManager() must construct without error and create the tracking table."""
        mock_cursor = _wire_db_utils(mock_db_utils)

        MigrationManager()

        executed_sql = " ".join(
            str(call.args[0]) for call in mock_cursor.execute.call_args_list
        )
        assert "schema_migrations" in executed_sql
        assert "CREATE TABLE" in executed_sql.upper()

    @patch('src.db.migrations.PostgresDBUtils')
    def test_get_applied_migrations(self, mock_db_utils):
        """Applied versions are read back from the tracking table."""
        _wire_db_utils(mock_db_utils, fetchall_result=[(1,), (2,)])

        manager = MigrationManager()
        applied = manager.get_applied_migrations()

        assert applied == [1, 2]

    @patch('src.db.migrations.PostgresDBUtils')
    def test_apply_migration_executes_sql_and_records_version(self, mock_db_utils):
        """apply_migration runs the migration SQL and inserts a tracking row."""
        mock_cursor = _wire_db_utils(mock_db_utils)

        manager = MigrationManager()
        mock_cursor.reset_mock()  # ignore the _ensure_migrations_table call

        migration = Migration(
            name="add widget table",
            version=2,
            sql="CREATE TABLE personal_apps.widget (id INT);",
        )
        result = manager.apply_migration(migration)

        assert result is True
        executed = [str(call.args[0]) for call in mock_cursor.execute.call_args_list]
        assert any("CREATE TABLE personal_apps.widget" in s for s in executed)
        insert_calls = [
            call for call in mock_cursor.execute.call_args_list
            if "INSERT INTO personal_apps.schema_migrations" in str(call.args[0])
        ]
        assert len(insert_calls) == 1
        assert insert_calls[0].args[1] == (2, "add widget table", migration.checksum)

    @patch('src.db.migrations.PostgresDBUtils')
    def test_apply_migration_returns_false_on_error(self, mock_db_utils):
        """A failing statement is reported as False, not raised."""
        mock_cursor = _wire_db_utils(mock_db_utils)

        manager = MigrationManager()
        mock_cursor.execute.side_effect = Exception("boom")

        migration = Migration(name="bad", version=99, sql="NOT SQL;")
        assert manager.apply_migration(migration) is False


class TestSplitSql:
    """`_split_sql` must respect dollar-quoted blocks and strip comments."""

    def test_keeps_dollar_quoted_function_intact(self):
        sql = """
        CREATE OR REPLACE FUNCTION f() RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ language 'plpgsql';
        """
        stmts = MigrationManager._split_sql(sql)

        assert len(stmts) == 1
        assert "RETURN NEW;" in stmts[0]
        assert stmts[0].count("$$") == 2

    def test_strips_leading_comments_and_splits(self):
        sql = """
        -- header comment
        CREATE EXTENSION IF NOT EXISTS vector;
        -- another comment
        CREATE SCHEMA IF NOT EXISTS personal_apps;
        """
        stmts = MigrationManager._split_sql(sql)

        assert len(stmts) == 2
        assert any("CREATE EXTENSION" in s for s in stmts)
        assert any("CREATE SCHEMA" in s for s in stmts)
        assert all(not s.lstrip().startswith("--") for s in stmts)

    def test_real_v001_migration_splits_cleanly(self):
        """The shipped V001 migration (with a $$ trigger fn) must split intact."""
        import src.db.migrations as migrations_module
        from pathlib import Path

        v001 = (
            Path(migrations_module.__file__).parent
            / "migrations"
            / "V001__initial_schema.sql"
        )
        stmts = MigrationManager._split_sql(v001.read_text())

        # The CREATE EXTENSION line must survive (it follows a leading comment)
        assert any("CREATE EXTENSION" in s for s in stmts)
        # The trigger function body must stay in a single statement
        func_stmts = [
            s for s in stmts if "update_updated_at_column" in s and "$$" in s
        ]
        assert len(func_stmts) == 1
        assert func_stmts[0].count("$$") == 2
        assert "RETURN NEW;" in func_stmts[0]
