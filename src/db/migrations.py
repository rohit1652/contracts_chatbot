"""
Database migration system for Contracts Chatbot.

Provides schema versioning and migration capabilities.
"""
import os
import logging
from typing import List, Optional
from datetime import datetime
from pathlib import Path
import hashlib

from src.config import Config
from src.db.utils import PostgresDBUtils

logger = logging.getLogger(__name__)


class Migration:
    """Represents a single database migration."""

    def __init__(self, name: str, version: int, sql: str, rollback_sql: Optional[str] = None):
        self.name = name
        self.version = version
        self.sql = sql
        self.rollback_sql = rollback_sql
        self.checksum = hashlib.md5(sql.encode()).hexdigest()

    def __repr__(self):
        return f"Migration(version={self.version}, name='{self.name}')"


class MigrationManager:
    """
    Manages database schema migrations.
    """

    def __init__(self):
        """Initialize migration manager."""
        self.migrations_dir = Path(__file__).parent / "migrations"
        self.migrations_dir.mkdir(exist_ok=True)
        self._ensure_migrations_table()

    def _ensure_migrations_table(self):
        """Ensure the schema and migrations tracking table exist."""
        try:
            with PostgresDBUtils() as db:
                db.cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {Config.DB_SCHEMA};")
                db.cursor.execute(f"""
                    CREATE TABLE IF NOT EXISTS {Config.DB_SCHEMA}.schema_migrations (
                        version INTEGER PRIMARY KEY,
                        name VARCHAR(255) NOT NULL,
                        checksum VARCHAR(32) NOT NULL,
                        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
            logger.info("Migrations table verified")

        except Exception as e:
            logger.error(f"Failed to create migrations table: {e}")
            raise

    def get_applied_migrations(self) -> List[int]:
        """Get list of applied migration versions."""
        try:
            with PostgresDBUtils() as db:
                db.cursor.execute(
                    f"SELECT version FROM {Config.DB_SCHEMA}.schema_migrations ORDER BY version"
                )
                versions = [row[0] for row in db.cursor.fetchall()]
            return versions

        except Exception as e:
            logger.error(f"Failed to get applied migrations: {e}")
            return []

    def get_pending_migrations(self) -> List[Migration]:
        """Get list of pending migrations."""
        applied = set(self.get_applied_migrations())
        all_migrations = self._load_migrations()
        return [m for m in all_migrations if m.version not in applied]

    def _load_migrations(self) -> List[Migration]:
        """Load all migration files from the migrations directory."""
        migrations = []

        for migration_file in sorted(self.migrations_dir.glob("*.sql")):
            # Parse version and name from filename: V001__description.sql
            parts = migration_file.stem.split("__", 1)
            if len(parts) != 2 or not parts[0].startswith("V"):
                logger.warning(f"Skipping invalid migration file: {migration_file.name}")
                continue

            try:
                version = int(parts[0][1:])  # Remove 'V' prefix
                name = parts[1].replace("_", " ").title()

                # Read SQL content
                with open(migration_file, 'r') as f:
                    sql = f.read()

                # Check for rollback file
                rollback_file = migration_file.parent / f"{migration_file.stem}.rollback.sql"
                rollback_sql = None
                if rollback_file.exists():
                    with open(rollback_file, 'r') as f:
                        rollback_sql = f.read()

                migrations.append(Migration(name, version, sql, rollback_sql))

            except (ValueError, IOError) as e:
                logger.error(f"Failed to load migration {migration_file}: {e}")

        return sorted(migrations, key=lambda m: m.version)

    def apply_migration(self, migration: Migration) -> bool:
        """
        Apply a single migration.

        Args:
            migration: Migration to apply

        Returns:
            True if successful
        """
        try:
            # The context manager runs all statements in one transaction:
            # it commits on success and rolls back if any statement raises.
            with PostgresDBUtils() as db:
                for statement in self._split_sql(migration.sql):
                    if statement.strip():
                        db.cursor.execute(statement)

                # Record migration
                db.cursor.execute(
                    f"INSERT INTO {Config.DB_SCHEMA}.schema_migrations "
                    "(version, name, checksum) VALUES (%s, %s, %s)",
                    (migration.version, migration.name, migration.checksum)
                )

            logger.info(f"Applied migration: {migration}")
            return True

        except Exception as e:
            logger.error(f"Failed to apply migration {migration}: {e}")
            return False

    def rollback_migration(self, migration: Migration) -> bool:
        """
        Rollback a migration using its rollback SQL.

        Args:
            migration: Migration to rollback

        Returns:
            True if successful
        """
        if not migration.rollback_sql:
            logger.error(f"No rollback SQL available for {migration}")
            return False

        try:
            with PostgresDBUtils() as db:
                # Execute rollback SQL
                for statement in self._split_sql(migration.rollback_sql):
                    if statement.strip():
                        db.cursor.execute(statement)

                # Remove migration record
                db.cursor.execute(
                    f"DELETE FROM {Config.DB_SCHEMA}.schema_migrations WHERE version = %s",
                    (migration.version,)
                )

            logger.info(f"Rolled back migration: {migration}")
            return True

        except Exception as e:
            logger.error(f"Failed to rollback migration {migration}: {e}")
            return False

    def migrate(self, target_version: Optional[int] = None) -> bool:
        """
        Run all pending migrations up to target version.

        Args:
            target_version: Optional target version. If None, runs all pending.

        Returns:
            True if all migrations applied successfully
        """
        pending = self.get_pending_migrations()

        if not pending:
            logger.info("No pending migrations")
            return True

        if target_version:
            pending = [m for m in pending if m.version <= target_version]

        logger.info(f"Applying {len(pending)} pending migrations...")

        for migration in pending:
            if not self.apply_migration(migration):
                logger.error(f"Migration failed at version {migration.version}")
                return False

        logger.info("All migrations applied successfully")
        return True

    def status(self) -> dict:
        """Get migration status."""
        applied = self.get_applied_migrations()
        pending = self.get_pending_migrations()

        return {
            "applied_count": len(applied),
            "pending_count": len(pending),
            "current_version": max(applied) if applied else 0,
            "latest_version": max([m.version for m in self._load_migrations()]) if pending else (max(applied) if applied else 0),
            "pending_migrations": [str(m) for m in pending]
        }

    def create_migration(self, name: str, sql: str, rollback_sql: Optional[str] = None) -> Migration:
        """
        Create a new migration file.

        Args:
            name: Migration name/description
            sql: Migration SQL
            rollback_sql: Optional rollback SQL

        Returns:
            Created Migration object
        """
        # Determine next version number
        migrations = self._load_migrations()
        next_version = (max([m.version for m in migrations]) + 1) if migrations else 1

        # Create migration file
        filename = f"V{next_version:03d}__{name.lower().replace(' ', '_')}.sql"
        filepath = self.migrations_dir / filename

        with open(filepath, 'w') as f:
            f.write(f"-- Migration: {name}\n")
            f.write(f"-- Version: {next_version}\n")
            f.write(f"-- Created: {datetime.now().isoformat()}\n\n")
            f.write(sql)

        # Create rollback file if provided
        if rollback_sql:
            rollback_filepath = self.migrations_dir / f"{filepath.stem}.rollback.sql"
            with open(rollback_filepath, 'w') as f:
                f.write(f"-- Rollback for: {name}\n")
                f.write(f"-- Version: {next_version}\n\n")
                f.write(rollback_sql)

        logger.info(f"Created migration file: {filename}")

        return Migration(name, next_version, sql, rollback_sql)

    @staticmethod
    def _split_sql(sql: str) -> List[str]:
        """
        Split SQL content into individual statements.

        Splits on top-level semicolons while respecting:
        - PostgreSQL dollar-quoted blocks ($$ ... $$ / $tag$ ... $tag$), e.g.
          PL/pgSQL function bodies, where inner semicolons are NOT separators
        - single-quoted string literals (including '' escapes)
        - line comments (-- ...), which are stripped out entirely

        Args:
            sql: SQL content

        Returns:
            List of non-empty SQL statements
        """
        statements: List[str] = []
        current: List[str] = []
        i = 0
        n = len(sql)
        in_single_quote = False
        dollar_tag: Optional[str] = None  # active dollar-quote tag, e.g. "$$"

        while i < n:
            char = sql[i]

            # Inside a dollar-quoted block: only the matching tag closes it
            if dollar_tag is not None:
                if sql.startswith(dollar_tag, i):
                    current.append(dollar_tag)
                    i += len(dollar_tag)
                    dollar_tag = None
                else:
                    current.append(char)
                    i += 1
                continue

            # Inside a single-quoted literal
            if in_single_quote:
                current.append(char)
                if char == "'":
                    if i + 1 < n and sql[i + 1] == "'":  # escaped quote ''
                        current.append("'")
                        i += 2
                        continue
                    in_single_quote = False
                i += 1
                continue

            # Line comment: skip to end of line (keep the newline as whitespace)
            if char == '-' and i + 1 < n and sql[i + 1] == '-':
                newline = sql.find('\n', i)
                i = n if newline == -1 else newline
                continue

            # Possible start of a dollar-quoted block ($$ or $tag$)
            if char == '$':
                end = sql.find('$', i + 1)
                if end != -1:
                    tag = sql[i:end + 1]
                    if tag == '$$' or tag[1:-1].isidentifier():
                        dollar_tag = tag
                        current.append(tag)
                        i = end + 1
                        continue

            if char == "'":
                in_single_quote = True
                current.append(char)
                i += 1
                continue

            if char == ';':
                current.append(char)
                statements.append(''.join(current).strip())
                current = []
                i += 1
                continue

            current.append(char)
            i += 1

        if current:
            statements.append(''.join(current).strip())

        # Comments were stripped, so anything left empty is just whitespace
        return [s for s in statements if s]


# CLI interface for migrations
def run_migrations():
    """Run pending migrations."""
    manager = MigrationManager()
    if manager.migrate():
        print("✅ Migrations applied successfully")
        print(manager.status())
    else:
        print("❌ Migration failed")
        exit(1)


def show_migration_status():
    """Show migration status."""
    manager = MigrationManager()
    status = manager.status()
    print(f"Applied: {status['applied_count']}")
    print(f"Pending: {status['pending_count']}")
    print(f"Current version: {status['current_version']}")
    if status['pending_migrations']:
        print("Pending migrations:")
        for m in status['pending_migrations']:
            print(f"  - {m}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        if sys.argv[1] == "status":
            show_migration_status()
        elif sys.argv[1] == "migrate":
            run_migrations()
        else:
            print("Usage: python migrations.py [status|migrate]")
    else:
        run_migrations()
