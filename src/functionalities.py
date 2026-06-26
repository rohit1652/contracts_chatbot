import logging
from typing import Optional, List, Dict, Any

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.prompts import PromptTemplate
from langchain_core.documents import Document as LangchainDocument
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)
import pandas as pd
import httpx

from src.config import Config
from src.db.utils import PostgresDBUtils
from src.cache import get_embedding_cache, get_query_cache
from src.rate_limiter import get_rate_limiter, with_rate_limit

logger = logging.getLogger(__name__)


# OpenAI rate limit error
class RateLimitError(Exception):
    """Raised when API rate limit is exceeded."""
    pass


class Functionalities:
    """
    Handles core functionality for querying documents and generating answers.
    Uses RAG (Retrieval Augmented Generation) pattern with caching and rate limiting.
    """

    def __init__(self, enable_cache: bool = True, enable_rate_limit: bool = True):
        """
        Initialize with LLM and validate configuration.

        Args:
            enable_cache: Whether to enable query/result caching
            enable_rate_limit: Whether to enable rate limiting
        """
        try:
            Config.validate()
            self.llm = ChatOpenAI(
                model=Config.OPENAI_LLM_MODEL,
                temperature=0,
                max_retries=3
            )
            self.embedding_model = OpenAIEmbeddings(
                model=Config.OPENAI_EMBEDDING_MODEL
            )
            self.enable_cache = enable_cache
            self.enable_rate_limit = enable_rate_limit

            # Get rate limiter for this model
            if enable_rate_limit:
                self.rate_limiter = get_rate_limiter(Config.OPENAI_LLM_MODEL)
                self.embedding_rate_limiter = get_rate_limiter(Config.OPENAI_EMBEDDING_MODEL)

            # Get caches
            if enable_cache:
                self.query_cache = get_query_cache()
                self.embedding_cache = get_embedding_cache()

            logger.info(f"Initialized Functionalities with model: {Config.OPENAI_LLM_MODEL}")

        except Exception as e:
            logger.error(f"Failed to initialize Functionalities: {e}")
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((RateLimitError, httpx.HTTPStatusError))
    )
    def _call_llm_with_retry(self, chain, inputs: Dict[str, Any]) -> Any:
        """
        Call LLM with automatic retry on rate limits.

        Args:
            chain: LangChain chain
            inputs: Input dictionary

        Returns:
            LLM response
        """
        if self.enable_rate_limit:
            self.rate_limiter.wait_if_needed()

        try:
            return chain.invoke(inputs)
        except Exception as e:
            error_str = str(e).lower()
            if "rate_limit" in error_str or "429" in error_str or "too many requests" in error_str:
                logger.warning(f"Rate limit hit, will retry: {e}")
                raise RateLimitError(f"API rate limit: {e}")
            raise

    def summarize_contract(self, contract_document: str) -> str:
        """
        Generate a summary of the contract document.

        Args:
            contract_document: Name of the document file

        Returns:
            Summary text

        Raises:
            FileNotFoundError: If document doesn't exist
            Exception: For API or processing errors
        """
        # Check cache first
        cache_key = f"summary_{contract_document}"
        if self.enable_cache:
            cached = self.query_cache.get("summarize", contract_document)
            if cached is not None:
                logger.info(f"Using cached summary for {contract_document}")
                return cached

        try:
            file_path = f"{Config.UPLOAD_DIR}/{contract_document}"
            with open(file_path, "r", encoding='utf-8') as f:
                contract_content = f.read()

            prompt = PromptTemplate(
                template="Summarize the following contract document: {contract_content}",
                input_variables=["contract_content"]
            )
            chain = prompt | self.llm
            summary = self._call_llm_with_retry(chain, {"contract_content": contract_content}).content

            # Cache the result
            if self.enable_cache:
                self.query_cache.set(summary, query="summarize", doc_name=contract_document)

            logger.info(f"Generated summary for {contract_document}")
            return summary

        except FileNotFoundError:
            logger.error(f"Document not found: {contract_document}")
            raise FileNotFoundError(f"Document '{contract_document}' not found in uploads directory")
        except Exception as e:
            logger.error(f"Failed to summarize contract {contract_document}: {e}")
            raise Exception(f"Failed to generate summary: {str(e)}")

    def query_documents(self, query: str, doc_name: Optional[str] = None) -> pd.DataFrame:
        """
        Query the database for relevant document chunks using embedding similarity.

        Args:
            query: User's question/query
            doc_name: Optional document name to filter results

        Returns:
            DataFrame with columns [content, embedding_value, doc_name]

        Raises:
            Exception: For database or embedding errors
        """
        # Check cache first
        if self.enable_cache:
            cached_result = self.query_cache.get_query_result(query, doc_name)
            if cached_result is not None:
                logger.info(f"Using cached query result for: '{query[:50]}...'")
                return cached_result

        try:
            # Get query embedding (with caching)
            query_embedding = self._get_embedding(query)

            db = PostgresDBUtils()
            embedding_df = db.get_embeddings(query_embedding, doc_name)

            # Cache the result
            if self.enable_cache:
                self.query_cache.set_query_result(query, embedding_df, doc_name)

            logger.info(f"Retrieved {len(embedding_df)} results for query: '{query[:50]}...'")
            return embedding_df

        except Exception as e:
            logger.error(f"Failed to query documents: {e}")
            raise Exception(f"Failed to retrieve relevant documents: {str(e)}")

    def _get_embedding(self, text: str) -> List[float]:
        """
        Get embedding for text with caching and rate limiting.

        Args:
            text: Text to embed

        Returns:
            Embedding vector
        """
        # Check cache first
        if self.enable_cache:
            cached_embedding = self.embedding_cache.get_embedding(
                text,
                Config.OPENAI_EMBEDDING_MODEL
            )
            if cached_embedding is not None:
                return cached_embedding

        # Rate limit if enabled
        if self.enable_rate_limit:
            self.embedding_rate_limiter.wait_if_needed()

        # Generate embedding
        embedding = self.embedding_model.embed_query(text)

        # Cache the result
        if self.enable_cache:
            self.embedding_cache.set_embedding(
                text,
                Config.OPENAI_EMBEDDING_MODEL,
                embedding
            )

        return embedding

    def get_available_documents(self) -> List[str]:
        """
        Get list of all documents available in the database.

        Returns:
            List of document names

        Raises:
            Exception: For database errors
        """
        try:
            db = PostgresDBUtils()
            docs = db.get_all_documents()
            logger.info(f"Found {len(docs)} documents in database")
            return docs
        except Exception as e:
            logger.error(f"Failed to retrieve document list: {e}")
            raise Exception(f"Failed to retrieve document list: {str(e)}")

    @staticmethod
    def build_llm_context(similar_chunks: List[LangchainDocument]) -> str:
        """
        Build LLM context from a list of similar chunks.

        Args:
            similar_chunks: List of LangchainDocument objects

        Returns:
            Concatenated text context
        """
        llm_context = "\n\n".join([chunk.page_content for chunk in similar_chunks])
        return llm_context

    @staticmethod
    def build_llm_context_from_embedding_df(embedding_df: pd.DataFrame) -> str:
        """
        Build LLM context from embedding DataFrame results.

        Args:
            embedding_df: DataFrame with content column

        Returns:
            Concatenated text context
        """
        if embedding_df.empty:
            return ""
        llm_context = "\n\n".join([row.content for _, row in embedding_df.iterrows()])
        return llm_context

    def answer_question(self, query: str, llm_context: str) -> str:
        """
        Answer a question using the provided context via LLM.

        Args:
            query: User's question
            llm_context: Retrieved context from documents

        Returns:
            Answer text

        Raises:
            Exception: For API errors
        """
        try:
            if not llm_context or llm_context.strip() == "":
                return "I couldn't find any relevant information in the indexed documents to answer your question."

            # Check cache for answer
            if self.enable_cache:
                cache_key = f"answer_{hash(query + llm_context[:100])}"
                cached_answer = self.query_cache.get(cache_key)
                if cached_answer is not None:
                    logger.info(f"Using cached answer for query: '{query[:50]}...'")
                    return cached_answer

            prompt = PromptTemplate(
                template="""Answer the following question: {query}

Based on the following context from contract documents:
{llm_context}

Important guidelines:
- Only answer based on the provided context
- Don't hallucinate or make up information
- If the context doesn't contain relevant information, say "No information found related to your question in the documents."
- Be concise and direct""",
                input_variables=["query", "llm_context"]
            )
            chain = prompt | self.llm
            answer = self._call_llm_with_retry(
                chain,
                {"query": query, "llm_context": llm_context}
            ).content

            # Cache the answer (shorter TTL since answers are query-specific)
            if self.enable_cache:
                cache_key = f"answer_{hash(query + llm_context[:100])}"
                self.query_cache.set(answer, ttl_seconds=1800, key=cache_key)  # 30 min TTL

            logger.info(f"Generated answer for query: '{query[:50]}...'")
            return answer

        except Exception as e:
            logger.error(f"Failed to generate answer: {e}")
            # Provide a user-friendly error message
            return f"I encountered an error while generating the answer: {str(e)}. Please try again or rephrase your question."

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        if not self.enable_cache:
            return {"cache_enabled": False}
        return {
            "cache_enabled": True,
            "query_cache": self.query_cache.get_stats(),
            "embedding_cache": self.embedding_cache.get_stats()
        }

    def get_rate_limiter_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics."""
        if not self.enable_rate_limit:
            return {"rate_limiting_enabled": False}
        return {
            "rate_limiting_enabled": True,
            "llm_limiter": self.rate_limiter.get_stats(),
            "embedding_limiter": self.embedding_rate_limiter.get_stats()
        }
