"""
Caching module for embeddings and query results.
Reduces API costs and improves response times.
"""
import hashlib
import json
import logging
import pickle
from typing import Optional, Any, Dict
from datetime import datetime, timedelta
from pathlib import Path

from src.config import Config

logger = logging.getLogger(__name__)


class CacheEntry:
    """A single cache entry with expiration."""

    def __init__(self, key: str, value: Any, ttl_seconds: int = 3600):
        self.key = key
        self.value = value
        self.created_at = datetime.now()
        self.ttl_seconds = ttl_seconds

    def is_expired(self) -> bool:
        """Check if this cache entry has expired."""
        return (datetime.now() - self.created_at).total_seconds() > self.ttl_seconds


class SimpleCache:
    """
    Simple in-memory cache with optional disk persistence.
    """

    def __init__(self, cache_dir: str = "cache", persist_to_disk: bool = True):
        """
        Initialize the cache.

        Args:
            cache_dir: Directory for persistent cache storage
            persist_to_disk: Whether to persist cache to disk
        """
        self.cache_dir = Path(cache_dir)
        self.persist_to_disk = persist_to_disk
        self._memory_cache: Dict[str, CacheEntry] = {}

        if self.persist_to_disk:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self._load_from_disk()

    def _get_cache_path(self) -> Path:
        """Get path to cache file."""
        return self.cache_dir / "query_cache.pkl"

    def _load_from_disk(self):
        """Load cache from disk if available."""
        cache_path = self._get_cache_path()
        if cache_path.exists():
            try:
                with open(cache_path, 'rb') as f:
                    data = pickle.load(f)
                    # Convert loaded data back to CacheEntry objects
                    for key, entry in data.items():
                        if not entry.is_expired():
                            self._memory_cache[key] = entry
                logger.info(f"Loaded {len(self._memory_cache)} entries from disk cache")
            except Exception as e:
                logger.warning(f"Failed to load cache from disk: {e}")

    def _save_to_disk(self):
        """Save cache to disk."""
        if not self.persist_to_disk:
            return

        try:
            cache_path = self._get_cache_path()
            with open(cache_path, 'wb') as f:
                pickle.dump(self._memory_cache, f)
        except Exception as e:
            logger.warning(f"Failed to save cache to disk: {e}")

    def _generate_key(self, *args, **kwargs) -> str:
        """Generate a cache key from arguments."""
        key_data = {
            "args": args,
            "kwargs": sorted(kwargs.items())
        }
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.sha256(key_str.encode()).hexdigest()

    def get(self, *args, **kwargs) -> Optional[Any]:
        """
        Get value from cache.

        Returns:
            Cached value or None if not found/expired
        """
        key = self._generate_key(*args, **kwargs)

        if key in self._memory_cache:
            entry = self._memory_cache[key]
            if entry.is_expired():
                del self._memory_cache[key]
                logger.debug(f"Cache entry expired: {key[:16]}...")
                return None
            logger.debug(f"Cache hit: {key[:16]}...")
            return entry.value

        logger.debug(f"Cache miss: {key[:16]}...")
        return None

    def set(self, value: Any, ttl_seconds: int = 3600, *args, **kwargs):
        """
        Set value in cache.

        Args:
            value: Value to cache
            ttl_seconds: Time-to-live in seconds (default: 1 hour)
            *args, **kwargs: Arguments to generate cache key
        """
        key = self._generate_key(*args, **kwargs)
        self._memory_cache[key] = CacheEntry(key, value, ttl_seconds)

        # Periodically save to disk
        if len(self._memory_cache) % 10 == 0:
            self._save_to_disk()

    def clear(self):
        """Clear all cache entries."""
        self._memory_cache.clear()
        if self.persist_to_disk:
            cache_path = self._get_cache_path()
            if cache_path.exists():
                cache_path.unlink()
        logger.info("Cache cleared")

    def cleanup_expired(self):
        """Remove all expired entries from cache."""
        expired_keys = [
            key for key, entry in self._memory_cache.items()
            if entry.is_expired()
        ]
        for key in expired_keys:
            del self._memory_cache[key]

        if expired_keys:
            logger.info(f"Cleaned up {len(expired_keys)} expired cache entries")
            self._save_to_disk()

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "total_entries": len(self._memory_cache),
            "expired_entries": sum(1 for e in self._memory_cache.values() if e.is_expired()),
            "persist_to_disk": self.persist_to_disk,
            "cache_dir": str(self.cache_dir)
        }


class EmbeddingCache(SimpleCache):
    """
    Specialized cache for text embeddings.
    """

    def __init__(self):
        """Initialize embedding cache with 24-hour TTL."""
        super().__init__(cache_dir="cache/embeddings", persist_to_disk=True)
        self.default_ttl = 24 * 3600  # 24 hours

    def get_embedding(self, text: str, model: str) -> Optional[list]:
        """
        Get cached embedding for text.

        Args:
            text: Input text
            model: Model name

        Returns:
            Cached embedding or None
        """
        return self.get(text, model)

    def set_embedding(self, text: str, model: str, embedding: list):
        """
        Cache embedding for text.

        Args:
            text: Input text
            model: Model name
            embedding: Embedding vector
        """
        self.set(embedding, ttl_seconds=self.default_ttl, text=text, model=model)


class QueryCache(SimpleCache):
    """
    Specialized cache for query results.
    """

    def __init__(self):
        """Initialize query cache with 1-hour TTL."""
        super().__init__(cache_dir="cache/queries", persist_to_disk=True)
        self.default_ttl = 3600  # 1 hour

    def get_query_result(self, query: str, doc_name: str = None) -> Optional[Dict]:
        """
        Get cached query result.

        Args:
            query: Query text
            doc_name: Optional document filter

        Returns:
            Cached result or None
        """
        return self.get(query, doc_name or "all")

    def set_query_result(self, query: str, result: Any, doc_name: str = None):
        """
        Cache query result.

        Args:
            query: Query text
            result: Query result to cache
            doc_name: Optional document filter
        """
        self.set(result, ttl_seconds=self.default_ttl, query=query, doc_name=doc_name or "all")


# Global cache instances
_embedding_cache: Optional[EmbeddingCache] = None
_query_cache: Optional[QueryCache] = None


def get_embedding_cache() -> EmbeddingCache:
    """Get global embedding cache instance."""
    global _embedding_cache
    if _embedding_cache is None:
        _embedding_cache = EmbeddingCache()
    return _embedding_cache


def get_query_cache() -> QueryCache:
    """Get global query cache instance."""
    global _query_cache
    if _query_cache is None:
        _query_cache = QueryCache()
    return _query_cache
