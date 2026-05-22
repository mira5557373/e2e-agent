"""Explorer subagent: maps app structure to prioritized FlowSpec candidates (spec section 5.1)."""

from e2e_agent.explorer.convert import candidate_to_flowspec
from e2e_agent.explorer.dedup import dedup_flows, intent_hash
from e2e_agent.explorer.priority import classify_priority
from e2e_agent.explorer.scan import is_api_route, quick_scan
from e2e_agent.explorer.session import ExplorerSession
from e2e_agent.explorer.stopping import check_stopping
from e2e_agent.explorer.types import CandidateFlow, ExplorerConfig, StoppingResult

__all__ = [
    "CandidateFlow",
    "ExplorerConfig",
    "ExplorerSession",
    "StoppingResult",
    "candidate_to_flowspec",
    "check_stopping",
    "classify_priority",
    "dedup_flows",
    "intent_hash",
    "is_api_route",
    "quick_scan",
]
