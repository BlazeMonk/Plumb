"""Artifact dispatch contracts (docs/06 §4 P2) — routed by artifact_type, no 5-worker identity.

The old code carried five artifact-dispatch *identities* (python-source / jdk-jar / llvm-elf /
jdk-jar-v2 / fernflower-jar) baked into the schema as ``method_version`` routing keys (docs/04 §8).
The rewrite deletes that axis entirely: the only routing key is ``artifact_type`` (source / jar /
elf), and *which tool* does the parsing/decompiling lives on a separate tool axis
(``plumb.adapters.tools``), orthogonal to the 59 methodology experts (docs/04 §8 必答).

A dispatch over one artifact ends in exactly one of two honest states: ``ANALYZED`` (a real tool
ran and produced findings anchored in evidence) or ``BLOCKED`` (the required tool is not available
here — reported, never faked; docs/06 §6 不以假充真).
"""

from dataclasses import dataclass

# The single routing axis. No method_version, no worker identity.
SOURCE = 'source'
JAR = 'jar'
ELF = 'elf'
ARTIFACT_TYPES = frozenset({SOURCE, JAR, ELF})

# Dispatch outcomes.
ANALYZED = 'analyzed'
BLOCKED = 'blocked'


@dataclass(frozen=True, slots=True)
class Finding:
    """One syntax-level fact a static analysis surfaced — a candidate, not a runtime truth.

    ``kind`` is the finding category (import / function / class / route / config / entrypoint);
    ``line`` anchors it in the source; ``detail`` carries kind-specific context (e.g. a route's
    declared path). Findings are evidence-anchored by the dispatch that produced them.
    """

    kind: str
    name: str
    line: int
    detail: str = ''

    def as_dict(self) -> dict:
        return {'kind': self.kind, 'name': self.name, 'line': self.line, 'detail': self.detail}


@dataclass(frozen=True, slots=True)
class DispatchResult:
    """The outcome of dispatching one artifact (docs/06 §4 P2 seam, feeds Delivery goal_coverage).

    On ``ANALYZED`` the ``findings`` are backed by ``evidence_ids`` (append-only, citeable by a
    Delivery). On ``BLOCKED`` the ``blocked_reason`` states which tool was missing and why — the
    honest BLOCKED the plan requires (ELF decompilation stays BLOCKED without IDA, docs/00 §4).
    """

    artifact_type: str
    status: str
    findings: tuple[Finding, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    blocked_reason: str | None = None

    def as_dict(self) -> dict:
        return {
            'artifact_type': self.artifact_type,
            'status': self.status,
            'findings': [finding.as_dict() for finding in self.findings],
            'evidence_ids': list(self.evidence_ids),
            'limitations': list(self.limitations),
            'blocked_reason': self.blocked_reason,
        }
