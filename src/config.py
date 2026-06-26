"""
Centralized configuration for the Contracts Chatbot application.
All magic numbers, model names, and configuration values should be defined here.
"""
import os
from typing import Optional, Dict, Any
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration values."""

    # OpenAI Configuration
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_LLM_MODEL: str = "gpt-4o-mini"

    # Database Configuration
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: str = os.getenv("DB_PORT", "5432")
    DB_NAME: str = os.getenv("DB_NAME", "pgvector")
    DB_USER: str = os.getenv("DB_USER", "postgres")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "postgres")
    DB_SCHEMA: str = "personal_apps"
    DB_TABLE: str = "contracts_clause_embeddings"

    # Document Processing Configuration
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50
    TOP_K_RESULTS: int = 5

    # Tesseract OCR Configuration
    TESSERACT_PATH: str = os.getenv("TESSERACT_PATH", "")
    # Default Tesseract paths by platform
    DEFAULT_TESSERACT_PATHS: Dict[str, str] = {
        "win32": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        "linux": "/usr/bin/tesseract",
        "darwin": "/usr/local/bin/tesseract"
    }

    # Directory Configuration
    UPLOAD_DIR: str = "src/uploads"
    CHROMA_PERSIST_DIR: str = "chroma_db"

    # Application Settings
    APP_TITLE: str = "Contracts Insights"
    APP_ICON: str = "📄"

    @classmethod
    def get_tesseract_path(cls) -> str:
        """
        Get Tesseract path from environment or platform default.

        Returns:
            Tesseract executable path
        """
        if cls.TESSERACT_PATH:
            return cls.TESSERACT_PATH
        import sys
        platform = sys.platform
        return cls.DEFAULT_TESSERACT_PATHS.get(platform, cls.DEFAULT_TESSERACT_PATHS["linux"])

    @classmethod
    def get_db_connection_params(cls) -> Dict[str, Any]:
        """
        Get database connection parameters as a dictionary.

        Returns:
            Dictionary with connection parameters
        """
        return {
            "host": cls.DB_HOST,
            "port": cls.DB_PORT,
            "database": cls.DB_NAME,
            "user": cls.DB_USER,
            "password": cls.DB_PASSWORD
        }

    @classmethod
    def validate(cls) -> bool:
        """
        Validate required configuration is present.

        Returns:
            True if validation passes

        Raises:
            ValueError: If required configuration is missing
        """
        if not cls.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is required. Set it in .env file.")
        return True
