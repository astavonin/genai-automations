"""agent-flow error types."""


class AgentFlowError(Exception):
    """Base error for agent-flow."""


class ValidationError(AgentFlowError):
    """Raised when a request document fails validation."""


class WorkflowViolationError(AgentFlowError):
    """Raised when runtime safety or protocol rules are violated."""
