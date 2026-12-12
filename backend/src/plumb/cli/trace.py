"""Export recorded calls without booting an executor, scheduler or knowledge supply."""

from plumb.config import resolve_workspace
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.execution_trace import task_trace


def run_trace(args):
    workspace = resolve_workspace(args.workspace)
    evidence = EvidenceStore(workspace / 'evidence', create=False)
    with Repository.read_snapshot(workspace / 'plumb.db') as repository:
        return task_trace(KernelStore(repository), evidence, args.task_id)
