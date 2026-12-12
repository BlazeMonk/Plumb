"""Selected packet identity must survive plan admission, durable claim and mounting."""

import json
from pathlib import Path
import tempfile
import unittest

from plumb.contracts.io_registry import PortType
from plumb.contracts.plan import Plan, ProposedWorkOrder
from plumb.kernel.ids import IdSequencer
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.port_bus import publish_packet, resolve_inputs_for_expert
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.product_material_admission import bind_product_material_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.workflow.conductor.gate import gate_dependencies, gate_plan


class Task13PortSelectionTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = KernelStore(Repository(self.root / 'plumb.db'))
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.ids = IdSequencer()
        self.store.create_task(Task('task-1', 'product', 'Research', 'product',
                                   'simulation_only', status='running'))
        publish_packet(self.store, task_id='task-1', port_type=PortType.RUNTIME_ENV_STATE,
                       producer_expert_id='deployment_engineer', work_order_id='environment',
                       capabilities=('http_reachable',))

    def _candidate(self, packet_id, producer, point_id, *, state='STATIC_CANDIDATE', coverage='candidate'):
        reference = f'{packet_id}-point'
        document = json.dumps({'point_id': point_id, 'coverage_status': coverage}).encode()
        self.evidence.put('task-1', reference, document, kind='artifact')
        publish_packet(self.store, task_id='task-1', port_type=PortType.STATIC_CANDIDATE_BUNDLE,
                       producer_expert_id=producer, work_order_id=packet_id + '-author',
                       packet_id=packet_id, summary_meta={'point_ids': [point_id], 'candidate_count': 1},
                       artifacts=({'relative_path': f'points/{point_id}/point.json',
                                   'artifact_ref': reference, 'bytes': len(document)},))
        key = f'{producer}:{point_id}'
        if not self.store._repo.load('vuln_ledger', key):
            self.store._repo.save('vuln_ledger', key, {'task_id': 'task-1', 'vuln_key': key,
                'source_expert_id': producer, 'point_id': point_id, 'state': state}, 0)

    def _proposal(self, bindings, *, depends_on=()):
        proposal = ProposedWorkOrder('Verify the selected input', 'dynamic_prober', 1,
            acceptance=('Preserve the observed result.',), operation='research',
            purpose='dynamic', port_bindings=bindings, depends_on=depends_on)
        verdicts = gate_plan(Plan(next_work_orders=(proposal,)), roster=frozenset({'dynamic_prober'}),
                             ledger=BudgetLedger.from_budget(None))
        return gate_dependencies(self.store, 'task-1', verdicts)[0]

    def _work(self, bindings, *, identifier='work-1'):
        self.store.create_work_order(WorkOrder(identifier, 'task-1', 'Verify the selected input',
            ('Preserve the observed result.',), 'dynamic_prober', status='pending',
            operation='research', inputs=('an-existing-direct-input',), port_bindings=bindings))
        return self.store.load_work_order(identifier)

    def test_explicit_wrong_slot_or_selector_never_uses_default_packets(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'one')
        cases = ({'RuntimeEnvState': 'pkt-1'}, {'': 'pkt-1'},
                 {'static_candidates': ''}, {'static_candidates': []},
                 {'static_candidates': ['pkt-2', 'not-a-packet']},
                 {'static_candidates': 'producer:unknown'})
        for bindings in cases:
            with self.subTest(bindings=bindings):
                self.assertEqual(self._proposal(bindings).disposition, 'rejected')
                _bound, problems = resolve_inputs_for_expert(
                    self.store, 'task-1', 'dynamic_prober', bindings)
                self.assertTrue(problems)

    def test_unrelated_candidate_does_not_reopen_selected_settled_packet(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'settled', state='NOT_REPRODUCED')
        self._candidate('pkt-3', 'vuln_file_access', 'new')
        bindings = {'static_candidates': ['pkt-2']}
        self.assertIn('Zero-candidate', self._proposal(bindings).reason)
        _bound, problems = resolve_inputs_for_expert(self.store, 'task-1', 'dynamic_prober', bindings)
        self.assertTrue(any('0 verifiable' in problem for problem in problems))

    def test_explicit_candidate_keys_are_not_a_gate_bypass(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'one')
        self._candidate('pkt-3', 'vuln_file_access', 'two')
        for key in ('vuln_file_access:two', 'invented:point'):
            bindings = {'static_candidates': ['pkt-2'], 'unverified_vuln_keys': [key]}
            self.assertEqual(self._proposal(bindings).disposition, 'rejected')
        bindings = {'static_candidates': ['pkt-2'], 'batch_keys_digest': 'invented'}
        self.assertIn('host-created', self._proposal(bindings).reason)

    def test_claim_rechecks_explicit_bindings_even_with_direct_inputs(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'one')
        stored = self._work({'static_candidates': ['missing-packet']})
        self.assertIsNone(bind_product_material_inputs(self.store, self.evidence, self.ids, stored))
        work = self.store.load_work_order('work-1').record
        self.assertEqual(work.status, 'blocked')
        self.assertIn('missing-packet', work.wait_reason)
        self.assertEqual(work.attempts, 0)

    def test_host_batch_keeps_exact_selected_candidate_through_mount(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'one')
        self._candidate('pkt-3', 'vuln_code_exec', 'one')
        selection = {'static_candidates': ['pkt-2', 'pkt-3'],
                     'unverified_vuln_keys': ['vuln_code_exec:pkt-2:one']}
        self.assertEqual(self._proposal(selection).disposition, 'accepted')
        bindings = {**selection, 'batch_keys_digest': 'existing-host-batch',
                    'independent_reason': 'auto_delta_batch:existing-host-batch'}
        stored = self._work(bindings)
        self.assertIsNotNone(bind_product_material_inputs(self.store, self.evidence, self.ids, stored))
        self.store.create_session(Session('sess-1', 'work-1', 'task-1', 'author'))
        directory = self.root / 'sess-1'
        mount_port_inputs(self.store, self.evidence, 'task-1', 'dynamic_prober', directory)
        delta = json.loads((directory / 'inputs/static_candidates/_unverified_delta_points.json').read_text())
        self.assertEqual([(row['packet_id'], row['point_id']) for row in delta], [('pkt-2', 'one')])

    def test_real_session_cannot_run_with_empty_mounted_candidate_delta(self):
        self._candidate('pkt-2', 'vuln_code_exec', 'one', coverage='refuted')
        self._work({'static_candidates': ['pkt-2']})
        self.store.create_session(Session('sess-1', 'work-1', 'task-1', 'author'))
        with self.assertRaisesRegex(ValueError, '0 verifiable candidate points'):
            mount_port_inputs(self.store, self.evidence, 'task-1', 'dynamic_prober', self.root / 'sess-1')

    def test_absent_future_ports_do_not_reject_an_unbound_new_proposal(self):
        self.store.create_work_order(WorkOrder('future-static', 'task-1', 'Find candidate inputs',
            ('Record the candidate result.',), 'vuln_code_exec', status='pending', operation='research'))
        verdict = self._proposal({}, depends_on=('future-static',))
        self.assertEqual(verdict.disposition, 'accepted', verdict.reason)
        _bound, problems = resolve_inputs_for_expert(self.store, 'task-1', 'dynamic_prober')
        self.assertTrue(any('static_candidates' in problem for problem in problems))
