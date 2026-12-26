"""
RAGShield — Package Exports
"""

from .models import (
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
from .client import RAGShieldEnv, SyncRAGShieldEnv

Action = RAGShieldAction
Observation = RAGShieldObservation
Reward = RAGShieldReward
Env = RAGShieldEnv

__version__ = "1.0.0"

__all__ = [
    # Enums
    "ActionType",
    "DomainType",
    "TaskID",
    # OpenEnv aliases
    "Action",
    "Observation",
    "Reward",
    "Env",
    # Models
    "DocumentChunk",
    "RAGShieldReward",
    "RAGAnswer",
    "RAGShieldAction",
    "RAGShieldObservation",
    "RAGShieldState",
    "ResetResult",
    "StepResult",
    # Clients
    "RAGShieldEnv",
    "SyncRAGShieldEnv",
]
