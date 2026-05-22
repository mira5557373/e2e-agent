"""KnowledgeStore: SHA-keyed, per-project cache with schema migration (spec section 4.5)."""

from e2e_agent.knowledge.schemas import CURRENT_SCHEMA_VERSION, migrate_entry
from e2e_agent.knowledge.store import KnowledgeStore, StoreBackend

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "KnowledgeStore",
    "StoreBackend",
    "migrate_entry",
]
