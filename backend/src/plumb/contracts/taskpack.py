"""TaskPack — the work order the kernel writes to disk and the executor reads (docs/06 §4 P1).

The kernel *owns* ``taskpack.json``; mount never writes it (docs/04 §3). The kernel selects an
expert, calls ``mount(product_id)``, lifts that expert's ``must_read`` out of the mount report,
and assembles this record. Deliberately **no hash fields** (docs/06 §7.3, 全砂): mount's
``manifest_hash`` / ``profile_hash`` are opaque ids we neither recompute nor transcribe here.
"""

import json
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from plumb.contracts.budget import Budget


@dataclass(frozen=True, slots=True)
class Capability:
    """Which expert runs this work order and what it must read first.

    ``must_read`` comes verbatim from the mount report's expert entry (base rules + that expert's
    must-read docs); the executor surfaces it to the session. No hashes ride along.
    """

    expert_id: str
    must_read: tuple[str, ...]
    documents: tuple[dict, ...] = ()


@dataclass(frozen=True, slots=True)
class InputDescriptor:
    """Typed metadata for one assigned file or accepted upstream artifact.

    The reference remains opaque; media/type metadata is descriptive and never grants a new
    path or evidence permission. ``role=dependency`` marks an accepted upstream submission.
    """

    reference: str
    media_type: str
    input_type: str
    role: str = 'assigned'
    source: str = 'evidence'

    def as_dict(self) -> dict:
        return {'reference': self.reference, 'media_type': self.media_type,
                'input_type': self.input_type, 'role': self.role, 'source': self.source}


@dataclass(frozen=True, slots=True)
class TaskPack:
    """One work order, kernel → executor. Serialized to ``taskpack.json`` in the session dir.

    ``inputs`` are prior evidence/artifact references the work builds on; ``acceptance`` is the
    expert's exit-gate criteria (goal judgability inputs for the Delivery gate, docs/02 §5).
    """

    task_id: str
    work_order_id: str
    goal: str
    inputs: tuple[str, ...]
    capability: Capability
    budget: Budget
    acceptance: tuple[str, ...]
    input_descriptors: tuple[InputDescriptor, ...] = ()
    scope: str = ''
    mode: str = 'simulation_only'
    targets: tuple[str, ...] = ()
    operation: str = 'read'
    exit_gate: dict = field(default_factory=dict)
    artifact_contract: dict = field(default_factory=dict)
    audit: dict = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    dependency_inputs: tuple[str, ...] = ()
    material_dependencies: tuple[dict, ...] = ()
    material_dependency_candidates: tuple[dict, ...] = ()
    delivery_contract_version: int = 1
    acceptance_items: tuple[dict, ...] = ()
    session_resources: dict = field(default_factory=dict)
    material_requirements: tuple[dict, ...] = ()
    production_kind: str = ''
    prerequisite_request_ids: tuple[str, ...] = ()
    network_access: bool = False
    lab_observation: dict | None = None

    def as_dict(self) -> dict:
        return {
            'task_id': self.task_id,
            'work_order_id': self.work_order_id,
            'goal': self.goal,
            'inputs': list(self.inputs),
            **self._input_metadata(),
            'capability': {
                'expert_id': self.capability.expert_id,
                'must_read': list(self.capability.must_read),
                'documents': list(self.capability.documents),
            },
            'budget': self.budget.as_dict(),
            'budget_control': self.budget.control(),
            'acceptance': list(self.acceptance),
            'delivery_contract_version': self.delivery_contract_version,
            'acceptance_items': list(self.acceptance_items),
            'session_resources': self.session_resources,
            'material_requirements': list(self.material_requirements),
            'production_kind': self.production_kind,
            'prerequisite_request_ids': list(self.prerequisite_request_ids),
            'exit_gate': self.exit_gate,
            'artifact_contract': self.artifact_contract,
            'audit': self.audit,
            'depends_on': list(self.depends_on),
            'dependency_inputs': list(self.dependency_inputs),
            'material_dependencies': list(self.material_dependencies),
            'material_dependency_candidates': list(self.material_dependency_candidates),
            'authorization': {
                'scope': self.scope, 'mode': self.mode,
                'targets': list(self.targets), 'operation': self.operation,
                'network': 'enabled' if self.network_access else 'disabled',
                'network_scope': 'local_command_sandbox',
                'host_network': 'task_capabilities',
                **({'lab_observation': deepcopy(self.lab_observation)}
                   if self.lab_observation is not None else {}),
            },
        }

    def _input_metadata(self):
        # Prepared Sessions expose all typed metadata once, in the frozen input index.
        # Direct/legacy callers without that file retain their value-free descriptors.
        if self.session_resources.get('input_index', {}).get('available'):
            return {}
        return {'input_descriptors': [item.as_dict() for item in self.input_descriptors]}

    def write(self, session_dir: Path) -> Path:
        # The executor reads this file from the mount session dir (docs/03 §1). One canonical name.
        path = Path(session_dir) / 'taskpack.json'
        path.write_text(json.dumps(self.as_dict(), indent=2, sort_keys=True, ensure_ascii=False), encoding='utf-8')
        return path
