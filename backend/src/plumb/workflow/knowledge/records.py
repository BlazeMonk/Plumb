"""Knowledge-fact records (docs/04 §7 晋升闭环) — the note and the promoted fact.

Two immutable records, one direction of flow (docs/04 §7: "笔记不直接变事实"):

- a **KnowledgeNote** is an expert's claim — a *candidate*, carrying the evidence it rests on and
  the version it applies to. It is an input to the promotion loop, never persisted as a fact.
- a **KnowledgeFact** is a note that passed ``publish_check`` and was promoted. It is a small state
  machine: ``published → frozen`` (fixed version) or ``→ retracted`` (verifiable rollback). State
  changes return a new record (immutability); the ledger CAS-writes it at the revision it was read.

These live in ``plumb.workflow.knowledge`` — the fact ledger — NOT ``plumb.modules.knowledge`` (the
colleague expert-supply plane, which this package never touches). See docs/04 §1 (命名去污).
"""

from dataclasses import dataclass, replace

# Fact lifecycle states. A fact is "active" (visible to search / blocks a conflicting subject) only
# while PUBLISHED or FROZEN; RETRACTED is the rolled-back tombstone that stays for audit.
PUBLISHED = 'published'
FROZEN = 'frozen'
RETRACTED = 'retracted'
ACTIVE_STATES = (PUBLISHED, FROZEN)


@dataclass(frozen=True, slots=True)
class KnowledgeNote:
    """An expert's fact candidate (docs/04 §7). ``subject`` is the key a conflict is detected on."""

    note_id: str
    subject: str
    statement: str
    evidence_ids: tuple[str, ...]
    applicable_version: str
    product_id: str = ''
    task_id: str = ''
    source_deliveries: tuple[str, ...] = ()
    kind: str = 'observation'


@dataclass(frozen=True, slots=True)
class KnowledgeFact:
    """A promoted fact plus its lifecycle state. Cites the evidence the promotion rested on."""

    fact_id: str
    subject: str
    statement: str
    evidence_ids: tuple[str, ...]
    applicable_version: str
    status: str
    frozen_version: str | None = None
    retracted_reason: str | None = None
    product_id: str = ''
    task_id: str = ''
    source_deliveries: tuple[str, ...] = ()
    kind: str = 'observation'

    def with_status(
        self, status: str, *, frozen_version: str | None = None, retracted_reason: str | None = None
    ) -> 'KnowledgeFact':
        """Return a copy advanced to ``status``, carrying forward any field not set on this move."""
        return replace(
            self,
            status=status,
            frozen_version=frozen_version if frozen_version is not None else self.frozen_version,
            retracted_reason=(
                retracted_reason if retracted_reason is not None else self.retracted_reason
            ),
        )

    def as_dict(self) -> dict:
        return {
            'fact_id': self.fact_id,
            'subject': self.subject,
            'statement': self.statement,
            'evidence_ids': list(self.evidence_ids),
            'applicable_version': self.applicable_version,
            'status': self.status,
            'frozen_version': self.frozen_version,
            'retracted_reason': self.retracted_reason,
            'product_id': self.product_id,
            'task_id': self.task_id,
            'source_deliveries': list(self.source_deliveries),
            'kind': self.kind,
        }

    @staticmethod
    def from_dict(body: dict) -> 'KnowledgeFact':
        return KnowledgeFact(
            fact_id=body['fact_id'],
            subject=body['subject'],
            statement=body['statement'],
            evidence_ids=tuple(body['evidence_ids']),
            applicable_version=body['applicable_version'],
            status=body['status'],
            # These lifecycle annotations were added after the first ledger rows.  They are
            # optional persisted fields, so an older published fact still loads as a live fact.
            frozen_version=body.get('frozen_version'),
            retracted_reason=body.get('retracted_reason'),
            product_id=body.get('product_id', ''),
            task_id=body.get('task_id', ''),
            source_deliveries=tuple(body.get('source_deliveries', ())),
            kind=body.get('kind', 'observation'),
        )
