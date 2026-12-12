"""Knowledge-fact ledger (docs/04 §7) — the G-stage promotion loop, public surface.

This is ``plumb.workflow.knowledge``: expert notes become frozen, retractable facts. It is a
different thing from ``plumb.modules.knowledge`` (the colleague expert-supply plane), kept apart on
purpose (docs/04 §1 命名去污) — nothing here imports that package. Callers take the surface from here.
"""

from plumb.workflow.knowledge.records import (
    ACTIVE_STATES,
    FROZEN,
    PUBLISHED,
    RETRACTED,
    KnowledgeFact,
    KnowledgeNote,
)
from plumb.workflow.knowledge.service import KnowledgeService, PromotionError, PublishCheck
from plumb.workflow.knowledge.store import KnowledgeStore

__all__ = [
    'ACTIVE_STATES',
    'FROZEN',
    'PUBLISHED',
    'RETRACTED',
    'KnowledgeFact',
    'KnowledgeNote',
    'KnowledgeService',
    'KnowledgeStore',
    'PromotionError',
    'PublishCheck',
]
