"""Target-free artifact roundtrips through real staging and isolated persistence."""

import json
from pathlib import Path

from plumb.kernel.artifact_staging import stage_artifact, staged_submissions
from plumb.kernel.ids import IdSequencer
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.tool_arguments import validate_arguments

JSON_PROBE = {'quote': '中文 "line"\nnext', 'literal': 'null', 'nothing': None,
              'enabled': True, 'items': [1, '\\path']}


def artifact_probe_inputs():
    return ({'relative_path': 'probe.json', 'media_type': 'application/json',
             'content': json.dumps(JSON_PROBE, ensure_ascii=False), 'evidence_refs': []},
            {'relative_path': 'literal.txt', 'media_type': 'text/plain',
             'content': 'null', 'evidence_refs': []})


class ArtifactProbe:
    def __init__(self, directory, checks, spec):
        root = Path(directory) / 'host-state'
        root.mkdir()
        self.store = KernelStore(Repository(root / 'probe.db'))
        self.evidence, self.ids = EvidenceStore(root / 'evidence'), IdSequencer()
        self.checks, self.spec = checks, spec
        self.store.create_task(Task('probe', 'probe', 'Executor self-check',
                                   'Isolated self-check only', 'simulation_only', status='running'))
        self.store.create_work_order(WorkOrder('probe-work', 'probe', 'Self-check', (),
                                              'arch_analyst', status='running'))
        self.session = Session('probe-session', 'probe-work', 'probe', 'expert',
                               delivery_contract_version=2, logical_delivery_id='probe-delivery')
        self.store.create_session(self.session)

    def submit(self, args, call_id):
        validate_arguments(self.spec['inputSchema'], args)
        samples = {row['relative_path']: row for row in artifact_probe_inputs()}
        sample = samples.get(args['relative_path'])
        if sample is None:
            return {'status': 'blocked', 'reason': 'Only the assigned self-check artifacts may be staged.'}
        result = stage_artifact(self.store, self.evidence, self.ids, self.session, args, call_id)
        row, = staged_submissions(self.store, self.evidence, self.session, [result['artifact_ref']])
        is_json = sample['media_type'] == 'application/json'
        value = json.loads(row['content']) if is_json else row['content']
        expected = JSON_PROBE if is_json else sample['content']
        passed = (row['content'] == args['content'] and row['media_type'] == sample['media_type']
                  and row['evidence_refs'] == [] and value == expected)
        self.checks.append({'check': 'artifact_json_roundtrip' if is_json else 'artifact_text_roundtrip',
                            'status': 'succeeded' if passed else 'failed'})
        return result
