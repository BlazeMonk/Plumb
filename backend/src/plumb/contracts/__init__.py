"""Plumb data contracts — the seam objects that cross planes (docs/01 §3).

Contracts are immutable (frozen dataclasses): once a seam object is constructed it is a
fact that other planes read, never a mutable buffer. See docs/06 §7.1 (coding discipline).
"""

from plumb.contracts.artifact import (
    ANALYZED,
    ARTIFACT_TYPES,
    BLOCKED,
    DispatchResult,
    Finding,
)
from plumb.contracts.authorization import SIMULATION_ONLY, Authorization
from plumb.contracts.budget import Budget
from plumb.contracts.delivery import (
    COVERAGE_VERDICTS,
    MET,
    UNMET,
    UNRESOLVED,
    CoverageItem,
    Delivery,
    ProducedEvidence,
)
from plumb.contracts.evidence import Evidence
from plumb.contracts.executor import (
    CapabilityRequest,
    FeatureSet,
    SessionRequest,
    SessionResult,
    UsageRecord,
)
from plumb.contracts.plan import PLAN_SCHEMA, Plan, ProposedWorkOrder
from plumb.contracts.subagent import SubagentHandle, SubagentSpec
from plumb.contracts.taskpack import Capability, InputDescriptor, TaskPack

__all__ = [
    'ANALYZED',
    'ARTIFACT_TYPES',
    'Authorization',
    'BLOCKED',
    'Budget',
    'Capability',
    'CapabilityRequest',
    'InputDescriptor',
    'DispatchResult',
    'Finding',
    'FeatureSet',
    'CoverageItem',
    'COVERAGE_VERDICTS',
    'Delivery',
    'Evidence',
    'MET',
    'PLAN_SCHEMA',
    'Plan',
    'ProducedEvidence',
    'ProposedWorkOrder',
    'SIMULATION_ONLY',
    'SessionRequest',
    'SessionResult',
    'SubagentHandle',
    'SubagentSpec',
    'TaskPack',
    'UNMET',
    'UNRESOLVED',
    'UsageRecord',
]
