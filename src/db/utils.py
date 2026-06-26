import psycopg2
from psycopg2 import pool
import pandas as pd
from typing import Optional, List
import logging

logger = logging.getLogger(__name__)


class PostgresDB:
    """Database connection manager with connection pooling."""

    _connection_pool: Optional[pool.SimpleConnectionPool] = None
    _pool_config = {
        "minconn": 1,
        "maxconn": 5
    }

    @classmethod
    def initialize_pool(cls, connection_params: dict):
        """Initialize the connection pool with given parameters."""
        if cls._connection_pool is None:
            try:
                cls._connection_pool = pool.SimpleConnectionPool(
                    cls._pool_config["minconn"],
                    cls._pool_config["maxconn"],
                    **connection_params
                )
                logger.info("Database connection pool initialized successfully")
            except psycopg2.Error as e:
                logger.error(f"Failed to initialize connection pool: {e}")
                raise

    @classmethod
    def get_connection(cls):
        """Get a connection from the pool."""
        if cls._connection_pool is None:
            raise RuntimeError("Connection pool not initialized. Call initialize_pool() first.")
        try:
            return cls._connection_pool.getconn()
        except psycopg2.Error as e:
            logger.error(f"Failed to get connection from pool: {e}")
            raise

    @classmethod
    def return_connection(cls, conn):
        """Return a connection to the pool."""
        if cls._connection_pool and conn:
            cls._connection_pool.putconn(conn)

    @classmethod
    def close_all_connections(cls):
        """Close all connections in the pool."""
        if cls._connection_pool:
            cls._connection_pool.closeall()
            cls._connection_pool = None
            logger.info("All database connections closed")


class PostgresDBUtils:
    """Database utility functions for contract embeddings operations."""

    def __init__(self):
        from src.config import Config
        Config.validate()

        # Initialize connection pool if not already done
        if PostgresDB._connection_pool is None:
            PostgresDB.initialize_pool(Config.get_db_connection_params())

        self.conn = None
        self.cursor = None

    def __enter__(self):
        """Context manager entry."""
        self.conn = PostgresDB.get_connection()
        self.cursor = self.conn.cursor()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensures connection is returned to pool."""
        if exc_type is not None:
            self.conn.rollback()
        else:
            self.conn.commit()
        if self.cursor:
            self.cursor.close()
        if self.conn:
            PostgresDB.return_connection(self.conn)
        return False

    def insert_embeddings(self, df: pd.DataFrame) -> bool:
        """
        Insert embeddings into the database.

        Args:
            df: DataFrame with columns [content, embedding_value, file_name]

        Returns:
            True if successful
        """
        from src.config import Config

        insert_query = f"""
            INSERT INTO {Config.DB_SCHEMA}.{Config.DB_TABLE}
            (content, embedding_value, doc_name, created_by, creation_date, last_updated_by, last_update_date)
            VALUES (%s, %s, %s, 'Contracts_Chatbot', current_date, 'Contracts_Chatbot', current_date)
        """

        try:
            with self as db:
                data_tuples = [
                    (row['content'], row['embedding_value'], row['file_name'])
                    for _, row in df.iterrows()
                ]
                db.cursor.executemany(insert_query, data_tuples)
                logger.info(f"Inserted {len(data_tuples)} embedding records")
            return True
        except psycopg2.Error as e:
            logger.error(f"Failed to insert embeddings: {e}")
            raise

    def get_embeddings(self, query_embedding: List[float], doc_name: Optional[str] = None) -> pd.DataFrame:
        """
        Retrieve similar embeddings using cosine similarity search.

        Args:
            query_embedding: Query vector as list of floats
            doc_name: Optional document name to filter results

        Returns:
            DataFrame with columns [content, embedding_value, doc_name]
        """
        from src.config import Config

        # Convert embedding list to string format for pgvector
        embedding_str = str(query_embedding)

        if doc_name and doc_name != "All Documents":
            query = f"""
                SELECT content, embedding_value, doc_name
                FROM {Config.DB_SCHEMA}.{Config.DB_TABLE}
                WHERE doc_name = %s
                ORDER BY embedding_value <=> %s::vector
                LIMIT %s
            """
            params = (doc_name, embedding_str, Config.TOP_K_RESULTS)
        else:
            query = f"""
                SELECT content, embedding_value, doc_name
                FROM {Config.DB_SCHEMA}.{Config.DB_TABLE}
                ORDER BY embedding_value <=> %s::vector
                LIMIT %s
            """
            params = (embedding_str, Config.TOP_K_RESULTS)

        try:
            with self as db:
                db.cursor.execute(query, params)
                results = db.cursor.fetchall()

            df = pd.DataFrame(results, columns=["content", "embedding_value", "doc_name"])
            logger.info(f"Retrieved {len(df)} embeddings for query")
            return df
        except psycopg2.Error as e:
            logger.error(f"Failed to retrieve embeddings: {e}")
            raise

    def get_all_documents(self) -> List[str]:
        """
        Get list of all distinct document names in the database.

        Returns:
            List of document names sorted alphabetically
        """
        from src.config import Config

        query = f"""
            SELECT DISTINCT doc_name
            FROM {Config.DB_SCHEMA}.{Config.DB_TABLE}
            ORDER BY doc_name
        """

        try:
            with self as db:
                db.cursor.execute(query)
                results = db.cursor.fetchall()
            return [row[0] for row in results]
        except psycopg2.Error as e:
            logger.error(f"Failed to retrieve documents: {e}")
            raise

    def close_connection(self):
        """Deprecated: Use context manager instead. Kept for backward compatibility."""
        pass
