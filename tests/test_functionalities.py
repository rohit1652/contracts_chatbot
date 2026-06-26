"""
Tests for the functionalities module.
"""
import os
import sys
import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.functionalities import Functionalities


class TestFunctionalities:
    """Test cases for Functionalities class."""

    @patch('src.functionalities.ChatOpenAI')
    @patch('src.functionalities.OpenAIEmbeddings')
    @patch('src.functionalities.Config')
    def test_init(
        self, mock_config, mock_embeddings, mock_chatopenai, mock_env_vars, isolated_cache
    ):
        """Test initialization of Functionalities."""
        mock_config.validate.return_value = True
        mock_config.OPENAI_LLM_MODEL = "gpt-4o-mini"
        mock_config.OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"

        func = Functionalities()

        assert func.llm is not None
        assert func.embedding_model is not None

    @patch('src.functionalities.PostgresDBUtils')
    def test_get_available_documents(self, mock_db_utils, mock_env_vars):
        """Test retrieving available documents."""
        mock_db = Mock()
        mock_db.get_all_documents.return_value = ["doc1.pdf", "doc2.pdf"]
        mock_db_utils.return_value = mock_db

        func = Functionalities(enable_cache=False, enable_rate_limit=False)
        docs = func.get_available_documents()

        assert len(docs) == 2
        assert "doc1.pdf" in docs

    def test_build_llm_context_from_empty_df(self, mock_env_vars):
        """Test building context from empty DataFrame."""
        func = Functionalities(enable_cache=False, enable_rate_limit=False)
        empty_df = pd.DataFrame()

        context = func.build_llm_context_from_embedding_df(empty_df)

        assert context == ""

    def test_build_llm_context_from_df(self, sample_embedding_df, mock_env_vars):
        """Test building context from DataFrame."""
        func = Functionalities(enable_cache=False, enable_rate_limit=False)
        context = func.build_llm_context_from_embedding_df(sample_embedding_df)

        assert "Clause 1 text" in context
        assert "Clause 2 text" in context
        assert "Clause 3 text" in context

    @patch('src.functionalities.PostgresDBUtils')
    @patch.object(Functionalities, '_get_embedding')
    def test_query_documents_with_cache_hit(
        self, mock_get_embedding, mock_db_utils, sample_embedding_df, mock_env_vars,
        isolated_cache
    ):
        """Test query with cache hit."""
        mock_get_embedding.return_value = [0.1] * 1536
        mock_db = Mock()
        mock_db.get_embeddings.return_value = sample_embedding_df
        mock_db_utils.return_value = mock_db

        func = Functionalities(enable_cache=True, enable_rate_limit=False)

        # First call should cache
        result1 = func.query_documents("test query", "doc.pdf")
        # Second call should use cache
        result2 = func.query_documents("test query", "doc.pdf")

        assert len(result1) == 3
        assert len(result2) == 3

    def test_answer_question_with_empty_context(self, mock_env_vars):
        """Test answering question with no context."""
        func = Functionalities(enable_cache=False, enable_rate_limit=False)
        answer = func.answer_question("What is the meaning?", "")

        assert "couldn't find any relevant information" in answer.lower()

    @patch('src.functionalities.PostgresDBUtils')
    @patch.object(Functionalities, '_get_embedding')
    def test_query_documents_error_handling(
        self, mock_get_embedding, mock_db_utils, mock_env_vars
    ):
        """Test error handling in query_documents."""
        mock_get_embedding.side_effect = Exception("Embedding failed")

        func = Functionalities(enable_cache=False, enable_rate_limit=False)

        with pytest.raises(Exception) as exc_info:
            func.query_documents("test query")

        assert "Failed to retrieve" in str(exc_info.value)


@pytest.mark.asyncio
class TestAsyncFunctionalities:
    """Async test cases for Functionalities class."""

    async def test_async_query_flow(self, mock_env_vars, sample_embedding_df):
        """Test async query flow (placeholder for future async implementation)."""
        # This test will be used when async operations are implemented
        pass
