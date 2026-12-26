"""Package wrapper for convenient `import ragshield` usage."""

from models import (
    ActionType,
    DocumentChunk,
    DomainType,
    RAGShieldReward,
    RAGAnswer,
    RAGShieldAction,
    RAGShieldObservation,
    RAGShieldState,
    ResetResult,
    StepResult,
    TaskID,
)
from client import RAGShieldEnv, SyncRAGShieldEnv

Action = RAGShieldAction
Observation = RAGShieldObservation
Reward = RAGShieldReward
Env = RAGShieldEnv

__all__ = [
    "ActionType",
    "DocumentChunk",
    "DomainType",
    "Action",
    "Observation",
    "Reward",
    "Env",
    "RAGAnswer",
    "RAGShieldReward",
    "RAGShieldAction",
    "RAGShieldObservation",
    "RAGShieldState",
    "ResetResult",
    "StepResult",
    "TaskID",
    "RAGShieldEnv",
    "SyncRAGShieldEnv",
]