"""Exercise frozen author selection through persisted repair, composition and collection."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.kernel.author_patch import compose_author_patch, patch_schema
from plumb.kernel.delivery_correction import artifact_diagnostics, correction_outcome
from plumb.kernel.delivery_identity import schema_for_session, session_contract
from plumb.kernel.delivery_submission import collect_candidate, prepare_submission, protocol_outcome
from plumb.kernel.delivery_validation import schema_problems
from plumb.kernel.format_recovery import archive_final, claim_format_session, format_state, repair_content_problem
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore, Stored
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.persistence.session_runtime import SessionRuntime


class LocalArtifactCorrectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = KernelStore(Repository(self.root / 'test.db'))
        self.addCleanup(self.store._repo.close)
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.store.create_task(Task('task-1', 'product', 'Original goal', 'local fixture',
                                   'simulation_only', status='running'))
        self.work = WorkOrder('wo-1', 'task-1', 'Assess originals', ('Original criterion',), 'reader',
                             inputs=('ev-1', 'ev-2', 'ev-3'))
        self.store.create_work_order(self.work)
        self.source = Session('sess-1', 'wo-1', 'task-1', 'expert', status='blocked',
                              logical_delivery_id='sess-1', delivery_round=1, **session_contract(self.work))
        self.store.create_session(self.source)
        for ref in self.work.inputs:
            self.evidence.put('task-1', ref, b'Original observation', kind='observation')
        for ref, path in (('staged-1', 'fixed.md'), ('staged-2', 'report.md'),
                          ('staged-3', 'report.md'), ('staged-4', 'extra.md')):
            self.stage(ref, path)

    def stage(self, ref, path):
        self.evidence.put('task-1', ref, ref.encode(), kind='expert_artifact')
        self.store._repo.save('artifact_staging', ref, {
            'task_id': 'task-1', 'work_order_id': 'wo-1', 'session_id': 'sess-1',
            'logical_delivery_id': 'sess-1', 'artifact_ref': ref, 'status': 'staged',
            'submission': {'relative_path': path, 'content': ref,
                           'media_type': 'text/markdown', 'evidence_refs': ['ev-1']}}, 0)

    def output(self, refs, *, paths=(), citations=('ev-1',)):
        return {'work_order_id': 'wo-1', 'status': 'partial',
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'unresolved',
                              'evidence_ref': ['ev-1'], 'reason': 'Original unresolved assessment'}],
            'exit_gate_coverage': [{'gate_id': 'gate-reader', 'item_id': 'g1', 'verdict': 'unresolved',
                'reason': 'Original coverage gap', 'evidence_refs': list(citations), 'artifact_paths': list(paths)}],
            'findings': [], 'evidence_produced': [], 'artifacts': [], 'artifact_refs': refs,
            'open_items': ['Original gap'], 'material_dependencies': [], 'prerequisite_requests': [],
            'external_input_requests': [], 'runtime_prerequisite_gaps': [], 'host_control_waits': []}

    def start_repair(self, output, *, artifact_problem=None, artifacts=()):
        result = SessionResult('task-1', output, UsageRecord())
        archive_final(self.evidence, self.source, result)
        outcome = correction_outcome(self.store, self.evidence, self.work, self.source, result,
                                     artifacts=artifacts, artifact_problem=artifact_problem)
        self.assertEqual(outcome.format_state, 'pending')
        contract = claim_format_session(self.store, self.work, 'sess-2', evidence=self.evidence)
        self.repair = Session('sess-2', 'wo-1', 'task-1', 'expert', **contract)
        self.store.create_session(self.repair)
        return format_state(self.store, self.repair)

    def compose(self, corrections):
        result = SessionResult('task-1', {'corrections': corrections}, UsageRecord())
        archive_final(self.evidence, self.repair, result)
        composed = compose_author_patch(self.store, self.evidence, self.repair, result)
        self.assertIsNone(composed.output_error)
        self.assertIsNone(repair_content_problem(self.evidence, self.repair, composed, store=self.store))
        return composed


    def reject_and_retry(self, corrections):
        result = SessionResult('task-1', {'corrections': corrections}, UsageRecord())
        archive_final(self.evidence, self.repair, result)
        rejected = compose_author_patch(self.store, self.evidence, self.repair, result)
        self.assertIn('exactly one', rejected.output_error)
        prepared, diagnostics, problem = prepare_submission(
            self.evidence, self.work, self.repair, rejected, store=self.store)
        outcome = protocol_outcome(self.store, self.evidence, self.repair, prepared, diagnostics, problem)
        self.assertEqual(outcome.format_state, 'pending')
        stored = self.store.load_session(self.repair.session_id)
        self.store.save_session(Stored(stored.record.with_status('blocked'), stored.revision))
        runtime = SessionRuntime(self.evidence, 'task-1', self.repair.session_id)
        runtime.append({'phase': 'registered', 'protocol': 'fixture/v1'})
        runtime.append({'phase': 'result', 'cleanup_confirmed': True})
        contract = claim_format_session(self.store, self.work, 'sess-3', evidence=self.evidence)
        self.assertEqual(contract['logical_delivery_id'], 'sess-1')
        self.repair = Session('sess-3', 'wo-1', 'task-1', 'expert', **contract)
        self.store.create_session(self.repair)

    def test_local_versions_and_unknown_receipt_keep_valid_refs_and_fix_paths_in_one_turn(self):
        original = self.output(['staged-1', 'staged-2', 'staged-3', 'unknown-id'],
                               paths=('fixed.md', 'missing.md'))
        state = self.start_repair(original, artifact_problem='Delivery artifact paths must be unique.')
        fields = state['correction_fields']
        self.assertEqual(set(fields), {'$.artifact_refs', '$.exit_gate_coverage[0].artifact_paths'})
        choices = {'path:report.md': 'staged-3', 'unknown:unknown-id': 'staged-4'}
        patch = {'$.artifact_refs': choices, '$.exit_gate_coverage[0].artifact_paths': ['fixed.md', 'extra.md']}
        self.stage('staged-5', 'report.md')
        schema = patch_schema(state, schema_for_session(self.work, self.repair))
        self.assertTrue(schema_problems({'corrections': {**patch, '$.artifact_refs':
            {**choices, 'path:report.md': 'staged-5'}}}, schema))
        self.reject_and_retry({**patch, '$.artifact_refs': {**choices, 'unknown:unknown-id': 'staged-2'}})
        self.assertEqual(format_state(self.store, self.repair)['artifact_selection'], state['artifact_selection'])
        result = self.compose(patch)
        self.assertEqual(result.output['artifact_refs'], ['staged-1', 'staged-3', 'staged-4'])
        self.assertEqual(result.output['goal_coverage'], original['goal_coverage'])
        artifacts, problem = collect_candidate(self.store, self.evidence, self.root,
                                                self.work, self.repair, result)
        self.assertIsNone(problem)
        self.assertFalse(artifact_diagnostics(self.store, self.repair, result.output, artifacts, None, self.work))
        for refs in (['staged-3', 'staged-4'], ['staged-1', 'staged-2', 'staged-3', 'staged-4']):
            bad = replace(result, output={**result.output, 'artifact_refs': refs})
            self.assertIsNotNone(repair_content_problem(self.evidence, self.repair, bad, store=self.store))
        legacy = {key: value for key, value in state.items() if key not in ('artifact_selection', 'local_citation_selection')}
        self.assertEqual(patch_schema(legacy, schema_for_session(self.work, self.repair))
                         ['properties']['corrections']['properties']['$.artifact_refs']['type'], 'array')
        unavailable = self.output(['unknown-id'])
        unavailable['artifacts'] = [{'relative_path': name, 'content': 'Frozen inline bytes',
            'media_type': 'text/markdown', 'evidence_refs': ['ev-1']} for name in ('fixed.md', 'report.md', 'extra.md')]
        self.assertFalse(artifact_diagnostics(self.store, self.source, unavailable, (),
            'Artifact unknown-id is not staged for this author and logical delivery.', self.work))

    def test_citation_slots_cannot_replace_missing_ids_with_existing_or_sibling_choices(self):
        original = self.output(['staged-1'], citations=('ev-1', 'missing-a', 'missing-b'))
        state = self.start_repair(original, artifacts=({'relative_path': 'fixed.md', 'evidence_refs': ['ev-1']},))
        first, second = '$.exit_gate_coverage[0].evidence_refs[1]', '$.exit_gate_coverage[0].evidence_refs[2]'
        self.assertNotIn('ev-1', state['citation_choices'][first])
        result = self.compose({first: 'ev-2', second: 'ev-3'})
        self.assertEqual(result.output['artifact_refs'], original['artifact_refs'])
        self.assertEqual(result.output['goal_coverage'], original['goal_coverage'])
        bad = deepcopy(result.output)
        bad['exit_gate_coverage'][0]['evidence_refs'][2] = 'ev-2'
        self.assertIn('duplicate', repair_content_problem(
            self.evidence, self.repair, replace(result, output=bad), store=self.store))
