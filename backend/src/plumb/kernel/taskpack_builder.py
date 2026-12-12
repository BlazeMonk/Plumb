"""Assemble a TaskPack from a mount report + a work order (docs/02 §3 P1-0, docs/04 §9).

The kernel owns ``taskpack.json``; mount never writes it (docs/04 §3). After the dispatcher picks
an expert, the kernel: calls ``mount(product_id)``, finds that expert's entry in the report, lifts
its ``must_read`` out of the expert's on-disk ``MANIFEST.json``, and builds the ``TaskPack``.

The report entry only carries ``must_read_count`` (a number), not the list — the actual
``must_read`` (``[{doc_id, title, why}]``) lives in each expert's ``MANIFEST.json`` at the entry's
``path`` (docs/04 §3, docstring field set §5.1). We read ``doc_id`` values from there. Per the
no-hash rule (docs/06 §7.3, 全砂) the manifest's ``manifest_hash`` / ``profile_hash`` are opaque
ids we neither recompute nor transcribe into the pack.
"""

import json
from pathlib import Path

from plumb.contracts.budget import Budget
from plumb.contracts.taskpack import Capability, TaskPack
from plumb.kernel.records import WorkOrder
from plumb.kernel.work_dependencies import material_dependency_candidates
from plumb.kernel.input_files import describe_inputs


class ExpertNotInReport(KeyError):
    """The dispatcher chose an expert id that the mount report does not contain."""


def find_expert_entry(report: dict, expert_id: str) -> dict:
    # The report is trusted mount output (a sibling module boundary), but the dispatcher's pick
    # must actually be in it — a miss is a kernel bug worth naming, not a silent skip.
    for entry in report['experts']:
        if entry['expert_id'] == expert_id:
            return entry
    raise ExpertNotInReport(expert_id)


def work_profile_entry(report, work):
    from plumb.kernel.goal_review import is_goal_review, profile

    return profile(work) if is_goal_review(work) else find_expert_entry(report, work.expert_id)


def read_must_read(expert_entry: dict) -> tuple[str, ...]:
    """Return the ``doc_id`` list from the expert's on-disk ``MANIFEST.json`` (docs/04 §3).

    The report entry has only ``must_read_count``; the kernel copies the real list from the
    manifest into the taskpack. We take ``doc_id`` only — the title/why are for the session's eyes,
    the pack carries the doc ids the executor surfaces.
    """
    manifest_path = Path(expert_entry['path']) / 'MANIFEST.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    return tuple(item['doc_id'] for item in manifest['must_read'])


def work_must_read(expert_entry, work_order):
    if expert_entry.get('host_protocol'):
        return ()
    must_read = read_must_read(expert_entry)
    contract_doc = work_order.artifact_contract.get('static_audit', {}).get('contract_doc')
    if contract_doc and contract_doc not in must_read:
        must_read += (contract_doc,)
    return must_read


def build_taskpack(report: dict, *, work_order: WorkOrder, budget: Budget,
                   scope: str = '', mode: str = 'simulation_only', audit=None, store=None,
                   session=None, resources=None, expert_entry=None, evidence=None,
                   lab_observation=None, input_descriptors=None) -> TaskPack:
    """Build the TaskPack for a dispatched work order from the mount report.

    ``inputs`` names raw evidence copied into this session, never another expert's reasoning.
    """
    entry = expert_entry or work_profile_entry(report, work_order)
    grant = store._repo.load('task_capabilities', work_order.task_id) if store else None
    capability = Capability(
        expert_id=work_order.expert_id,
        must_read=work_must_read(entry, work_order),
        documents=tuple((resources or {}).get('documents', ())),
    )
    if input_descriptors is None:
        input_descriptors = describe_inputs(work_order, evidence) if evidence is not None else ()
    return TaskPack(
        task_id=work_order.task_id,
        work_order_id=work_order.work_order_id,
        goal=work_order.goal,
        inputs=work_order.inputs,
        input_descriptors=input_descriptors,
        capability=capability,
        budget=budget,
        acceptance=work_order.acceptance,
        scope=scope, mode=mode, targets=work_order.targets, operation=work_order.operation,
        exit_gate=work_order.expert_exit_gate, artifact_contract=work_order.artifact_contract,
        audit=audit or {},
        depends_on=work_order.depends_on, dependency_inputs=work_order.dependency_inputs,
        material_dependencies=work_order.material_dependencies,
        material_dependency_candidates=material_dependency_candidates(store, work_order) if store else (),
        delivery_contract_version=session.delivery_contract_version if session else 1,
        acceptance_items=session.acceptance_items if session else (),
        session_resources=resources or {},
        material_requirements=work_order.material_requirements,
        production_kind=work_order.production_kind,
        prerequisite_request_ids=work_order.prerequisite_request_ids,
        network_access=bool(not entry.get('host_protocol') and grant and grant[0].get('network_access')),
        lab_observation=lab_observation,
    )
