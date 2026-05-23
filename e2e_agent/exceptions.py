"""Custom exception hierarchy for e2e_agent."""


class E2eAgentError(Exception):
    """Base for all package-specific exceptions."""


class PathPolicyViolation(E2eAgentError):
    """Raised when a file operation tries to escape the path policy scope."""


class ConfigError(E2eAgentError):
    """Raised when loading or validating ProjectConfig fails."""


class RedactionError(E2eAgentError):
    """Raised when a redaction pattern is malformed."""


class KnowledgeStoreError(E2eAgentError):
    """Base for knowledge-store failures."""


class OptimisticLockError(KnowledgeStoreError):
    """Raised when a write conflicts with a concurrent update."""


class IndexerError(E2eAgentError):
    """Raised when the indexer encounters an unrecoverable failure."""


class CoordinatorError(E2eAgentError):
    """Raised when the Coordinator encounters an unrecoverable failure."""


class RecipeError(E2eAgentError):
    """Raised when loading or matching a recipe fails."""
