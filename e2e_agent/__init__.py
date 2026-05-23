"""e2e_agent — end-to-end test authoring agent."""

from e2e_agent.audit.types import AuditSummary
from e2e_agent.config import (
    ProjectConfig,
    all_dims_budget_defaults,
    default_config_dict,
    load_config,
)
from e2e_agent.enums import (
    EntryKind,
    ErrorKind,
    FailureKind,
    SelectorStrategy,
    SubagentRole,
    ToolGroup,
)
from e2e_agent.events import Event, EventBus
from e2e_agent.exceptions import (
    ConfigError,
    CoordinatorError,
    E2eAgentError,
    IndexerError,
    KnowledgeStoreError,
    OptimisticLockError,
    PathPolicyViolation,
    RecipeError,
    RedactionError,
    ServiceError,
)
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor
from e2e_agent.recipes.types import Recipe, RecipeConcern
from e2e_agent.types import (
    SCHEMA_VERSION,
    AuthRole,
    BudgetConfig,
    BudgetUsage,
    ClassifiedFailure,
    DraftSpec,
    FailureSummary,
    FlowSpec,
    JobSpec,
    KnowledgeEntry,
    RunArtifacts,
    RunnerConfig,
    RunReport,
    ToolResult,
    Viewport,
)

__version__ = "0.1.0.dev0"

__all__ = [
    "__version__",
    "AuditSummary",
    "AuthRole",
    "BudgetConfig",
    "BudgetUsage",
    "ClassifiedFailure",
    "ConfigError",
    "CoordinatorError",
    "DraftSpec",
    "E2eAgentError",
    "EntryKind",
    "ErrorKind",
    "Event",
    "EventBus",
    "FailureKind",
    "FailureSummary",
    "FlowSpec",
    "IndexerError",
    "JobSpec",
    "KnowledgeEntry",
    "KnowledgeStoreError",
    "NetworkPolicy",
    "OptimisticLockError",
    "PathPolicy",
    "PathPolicyViolation",
    "ProjectConfig",
    "Recipe",
    "RecipeConcern",
    "RecipeError",
    "RedactionError",
    "RedactionPolicy",
    "Redactor",
    "RunArtifacts",
    "RunReport",
    "RunnerConfig",
    "SCHEMA_VERSION",
    "SelectorStrategy",
    "ServiceError",
    "SubagentRole",
    "ToolGroup",
    "ToolResult",
    "Viewport",
    "all_dims_budget_defaults",
    "default_config_dict",
    "load_config",
]
