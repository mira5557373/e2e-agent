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


class ServiceError(E2eAgentError):
    """Raised when the web service encounters a request-scoped error."""

    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code


class SandboxLifecycleError(E2eAgentError):
    """Raised when a sandbox lifecycle step fails."""

    def __init__(self, message: str, step: str, sandbox_id: str):
        super().__init__(message)
        self.step = step
        self.sandbox_id = sandbox_id
