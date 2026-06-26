"""
Pytest configuration and fixtures for the Contracts Chatbot tests.
"""
import os
import sys
import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


@pytest.fixture
def mock_env_vars():
    """Mock environment variables."""
    with patch.dict(os.environ, {
        'OPENAI_API_KEY': 'test-api-key',
        'DB_HOST': 'localhost',
        'DB_PORT': '5432',
        'DB_NAME': 'test_db',
        'DB_USER': 'test_user',
        'DB_PASSWORD': 'test_pass'
    }):
        yield


@pytest.fixture
def sample_pdf_content():
    """Sample PDF content for testing."""
    return "This is a sample contract document with payment terms and conditions."


@pytest.fixture
def sample_embeddings():
    """Sample embeddings for testing."""
    return [[0.1, 0.2, 0.3] * 512]  # 1536 dimensions


@pytest.fixture
def sample_embedding_df():
    """Sample embedding DataFrame for testing."""
    return pd.DataFrame({
        'content': ['Clause 1 text', 'Clause 2 text', 'Clause 3 text'],
        'embedding_value': [[0.1] * 1536, [0.2] * 1536, [0.3] * 1536],
        'doc_name': ['test.pdf', 'test.pdf', 'test.pdf']
    })


@pytest.fixture
def mock_openai_response():
    """Mock OpenAI API response."""
    mock_response = Mock()
    mock_response.content = "This is a test answer."
    return mock_response


@pytest.fixture
def isolated_cache(tmp_path, monkeypatch):
    """
    Redirect the on-disk cache to a temporary directory.

    The cache classes persist to the relative paths ``cache/queries`` and
    ``cache/embeddings`` via module-level singletons. This fixture changes the
    working directory to ``tmp_path`` and resets those singletons so a fresh
    cache is created under the temp dir (and not leaked to other tests),
    keeping tests from writing into the real ``cache/`` directory.
    """
    import src.cache as cache_module

    monkeypatch.chdir(tmp_path)
    cache_module._query_cache = None
    cache_module._embedding_cache = None
    yield tmp_path
    cache_module._query_cache = None
    cache_module._embedding_cache = None


@pytest.fixture
def mock_db_connection():
    """Mock database connection."""
    mock_conn = Mock()
    mock_cursor = Mock()
    mock_conn.cursor.return_value = mock_cursor
    mock_cursor.fetchall.return_value = [
        ('Clause 1 text', [0.1] * 1536, 'test.pdf'),
        ('Clause 2 text', [0.2] * 1536, 'test.pdf'),
    ]
    return mock_conn, mock_cursor
