"""
Embedder module for generating document embeddings.
Note: This module is kept for compatibility but most functionality
uses OpenAIEmbeddings directly in other modules.
"""
from langchain_openai import OpenAIEmbeddings
from src.config import Config


class Embedder:
    """Wrapper for OpenAI embeddings using configuration."""

    def __init__(self):
        """Initialize embeddings with configured model."""
        Config.validate()
        self.embeddings = OpenAIEmbeddings(model=Config.OPENAI_EMBEDDING_MODEL)

    def embed_documents(self, documents: list) -> list:
        """
        Generate embeddings for a list of documents.

        Args:
            documents: List of text strings

        Returns:
            List of embedding vectors
        """
        return self.embeddings.embed_documents(documents)

    def embed_query(self, query: str) -> list:
        """
        Generate embedding for a single query.

        Args:
            query: Query text string

        Returns:
            Embedding vector
        """
        return self.embeddings.embed_query(query)
