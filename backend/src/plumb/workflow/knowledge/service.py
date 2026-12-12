"""KnowledgeService — the G-stage promotion loop (docs/04 §7, docs/PROJECT_STATUS §G).

"专家笔记不直接变事实": an expert's note becomes a fact only through a ``publish_check``, then is
``freeze``-d to a fixed version, and can be ``retract``-ed with a verifiable rollback. This is the
fact ledger in ``plumb.workflow.knowledge`` — not the colleague expert-supply plane
``plumb.modules.knowledge`` (docs/04 §1 命名去污), which this package never imports.

The loop, in order (docs/04 §7 "证据/适用版本/检索/冲突/撤销与验证"):

1. ``publish_check(note)`` — gate a candidate: cited **evidence** must exist, an **applicable
   version** must be stated, and no active fact may already **conflict** on the same subject. First
   failing step decides (same discipline as the Delivery gate, docs/02 §5).
2. ``promote(note)`` — run the check; on pass, write a PUBLISHED fact citing that evidence.
3. ``freeze(fact_id, version)`` — pin a published fact to a fixed capability version.
4. ``retract(fact_id, reason)`` — roll a fact back; it leaves search and frees its subject, but the
   record stays (a tombstone) so the rollback is verifiable (docs/PROJECT_STATUS §G 可验证回滚).
5. ``search(query)`` — retrieve active facts through the transactional SQLite FTS5 index.
"""

from dataclasses import dataclass

from plumb.kernel.store import Stored
from plumb.workflow.knowledge.records import (
    FROZEN,
    PUBLISHED,
    RETRACTED,
    KnowledgeFact,
    KnowledgeNote,
)
from plumb.workflow.knowledge.store import KnowledgeStore


class PromotionError(RuntimeError):
    """A note failed ``publish_check``, or a lifecycle move was applied to the wrong state."""


@dataclass(frozen=True, slots=True)
class PublishCheck:
    """The verdict on one note. ``ok`` with no reason, or not-ok with the first failing reason."""

    ok: bool
    reason: str = ''


class KnowledgeService:
    """The promotion loop over a ``KnowledgeStore`` and the shared ``EvidenceStore``."""

    def __init__(self, *, store: KnowledgeStore, evidence_store, evidence_task_id: str):
        # Notes cite evidence under one task's namespace; the service checks existence there.
        self._store = store
        self._evidence = evidence_store
        self._evidence_task_id = evidence_task_id

    # ---- step 1: the gate --------------------------------------------------
    def publish_check(self, note: KnowledgeNote) -> PublishCheck:
        """Gate a candidate note. Fixed order: evidence → applicable version → conflict."""
        if not note.evidence_ids:
            return PublishCheck(False, 'note cites no evidence')
        for evidence_id in note.evidence_ids:
            if not self._evidence.exists(self._evidence_task_id, evidence_id):
                return PublishCheck(False, f'cited evidence {evidence_id!r} does not exist')
        if not note.applicable_version:
            return PublishCheck(False, 'note states no applicable version')
        conflict = self._store.active_for_subject(note.subject, note.product_id, note.applicable_version)
        if conflict is not None:
            return PublishCheck(
                False, f'subject {note.subject!r} already has active fact {conflict.fact_id!r}'
            )
        return PublishCheck(True)

    # ---- step 2: promote ---------------------------------------------------
    def promote(self, note: KnowledgeNote) -> KnowledgeFact:
        """Run ``publish_check``; on pass, persist a PUBLISHED fact. Raises on a failed check."""
        with self._store.transaction() as store:
            service = KnowledgeService(store=store, evidence_store=self._evidence,
                                       evidence_task_id=self._evidence_task_id)
            return service._promote(note)

    def _promote(self, note):
        verdict = self.publish_check(note)
        if not verdict.ok:
            raise PromotionError(f'cannot promote note {note.note_id!r}: {verdict.reason}')
        fact = KnowledgeFact(
            fact_id=note.note_id,
            subject=note.subject,
            statement=note.statement,
            evidence_ids=note.evidence_ids,
            applicable_version=note.applicable_version,
            status=PUBLISHED,
            product_id=note.product_id, task_id=note.task_id,
            source_deliveries=note.source_deliveries, kind=note.kind,
        )
        self._store.create_fact(fact)
        self._store.audit('promote', fact)
        return fact

    # ---- step 3: freeze ----------------------------------------------------
    def freeze(self, fact_id: str, frozen_version: str) -> KnowledgeFact:
        """Pin a PUBLISHED fact to a fixed version. Only a published fact can be frozen."""
        if not frozen_version.strip():
            raise PromotionError('A frozen version is required.')
        return self._transition(fact_id, 'freeze', frozen_version)

    def _transition(self, fact_id, action, value):
        with self._store.transaction() as store:
            service = KnowledgeService(store=store, evidence_store=self._evidence,
                                       evidence_task_id=self._evidence_task_id)
            fact = service._freeze(fact_id, value) if action == 'freeze' else service._retract(fact_id, value)
            store.audit(action, fact)
            return fact

    def _freeze(self, fact_id, frozen_version):
        stored = self._require(fact_id)
        if stored.record.status != PUBLISHED:
            raise PromotionError(f'fact {fact_id!r} is {stored.record.status}, cannot freeze')
        advanced = stored.record.with_status(FROZEN, frozen_version=frozen_version)
        return self._store.save_fact(Stored(advanced, stored.revision)).record

    # ---- step 4: retract (verifiable rollback) -----------------------------
    def retract(self, fact_id: str, reason: str) -> KnowledgeFact:
        """Roll a fact back. Leaves search, frees its subject; the record stays for audit."""
        if not reason.strip():
            raise PromotionError('A retraction reason is required.')
        return self._transition(fact_id, 'retract', reason)

    def _retract(self, fact_id, reason):
        stored = self._require(fact_id)
        if stored.record.status == RETRACTED:
            raise PromotionError(f'fact {fact_id!r} is already retracted')
        advanced = stored.record.with_status(RETRACTED, retracted_reason=reason)
        return self._store.save_fact(Stored(advanced, stored.revision)).record

    # ---- step 5: retrieval -------------------------------------------------
    def search(self, query: str) -> list[KnowledgeFact]:
        return self._store.search(query)

    def _require(self, fact_id: str) -> Stored[KnowledgeFact]:
        stored = self._store.load_fact(fact_id)
        if stored is None:
            raise PromotionError(f'no such fact {fact_id!r}')
        return stored
