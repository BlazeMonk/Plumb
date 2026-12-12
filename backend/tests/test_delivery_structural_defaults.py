"""Generic one-shot wire hardening for live delivery implementations."""

from dataclasses import replace
import tempfile
from pathlib import Path
import unittest

from plumb.contracts.budget import Budget
from plumb.contracts.delivery import Delivery
from plumb.contracts.executor import SessionResult, UsageRecord
from plumb.kernel.author_patch import patch_schema
from plumb.kernel.gates import ACCEPTED, BLOCKED, gate_delivery
from plumb.kernel.ledger import BudgetLedger
from plumb.kernel.delivery_correction import correction_content_problem
from plumb.kernel.delivery_submission import prepare_submission, protocol_outcome
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def _v2_session():
    return Session(
        'author-1', 'wo-1', 'task-1', 'expert', delivery_contract_version=2,
        logical_delivery_id='author-1', delivery_round=1,
        acceptance_items=({'id': 'c1', 'text': 'Deliver one file.'},),
    )


def _tail_delivery(*, artifact_refs=('staged-artifact-1',)):
    return {
        'work_order_id': 'wo-1',
        'status': 'complete',
        'findings': [],
        'goal_coverage': [{
            'criterion_id': 'c1', 'verdict': 'met',
            'evidence_ref': ['host-observation-1'], 'reason': 'Submitted',
        }],
        'open_items': [],
        'material_dependencies': [],
        'exit_gate_coverage': [],
        'artifact_refs': list(artifact_refs),
        'external_input_requests': [],
    }


class StructuralInventoryTest(unittest.TestCase):
    def test_v2_submission_default_harmless_missing_inventories(self):
        output = _tail_delivery()
        self.assertNotIn('evidence_produced', output)
        self.assertNotIn('artifacts', output)
        work = WorkOrder(
            'wo-1', 'task-1', 'Static audit', ('Deliver one file.',),
            'vuln_crypto_misuse', attempts=1, operation='research',
            research_stage='lab:static',
        )
        session = _v2_session()
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            prepared, diagnostics, content_problem = prepare_submission(
                evidence, work, session, result)

        self.assertEqual(diagnostics, ())
        self.assertIsNone(content_problem)
        self.assertEqual(prepared.output['evidence_produced'], [])
        self.assertEqual(prepared.output['artifacts'], [])
        # The caller keeps the original model object for immutable delivery provenance.
        self.assertNotIn('evidence_produced', result.output)

    def _three_contract(self, *, contract_version=2):
        work = WorkOrder(
            'wo-1', 'task-1', 'Complete three findings',
            ('Produce one file.', 'Produce another file.', 'Produce a third file.'),
            'fixture', operation='research', research_stage='lab:static',
        )
        session = Session(
            'sess-coverage', 'wo-1', 'task-1', 'expert',
            delivery_contract_version=contract_version, logical_delivery_id='sess-coverage',
            delivery_round=1,
            acceptance_items=tuple(
                {'id': f'c{index}', 'text': text}
                for index, text in enumerate(work.acceptance, 1)
            ),
        )
        return work, session

    def _three_coverage(self, *identifiers):
        return [dict(criterion_id=identifier, verdict='met',
                     evidence_ref=['host-observation-1'], reason='Original assessment.')
                for identifier in identifiers]

    def _three_delivery(self, *identifiers):
        return {
            'work_order_id': 'wo-1', 'status': 'complete', 'findings': [], 'open_items': [],
            'material_dependencies': [], 'exit_gate_coverage': [], 'artifacts': [],
            'artifact_refs': [], 'external_input_requests': [], 'evidence_produced': [],
            'goal_coverage': self._three_coverage(*identifiers),
        }

    def test_prepare_submission_reports_the_complete_coverage_set_before_repair(self):
        work, session = self._three_contract()
        result = SessionResult('task-1', self._three_delivery('c1', 'c2', 'c2', 'c3'),
                               UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temporary:
            evidence = EvidenceStore(Path(temporary) / 'evidence')
            prepared, diagnostics, problem = prepare_submission(evidence, work, session, result)

        self.assertIsNone(problem)
        self.assertEqual(diagnostics[-1]['code'], 'coverage_set_mismatch')
        self.assertEqual(diagnostics[-1]['actual_count'], 4)
        self.assertEqual(diagnostics[-1]['duplicate_ids'], ['c2'])
        self.assertEqual(diagnostics[-1]['missing_ids'], [])
        self.assertFalse(diagnostics[-1]['repairable'])

    def test_identity_repair_must_preserve_verdict_evidence_and_row_count(self):
        original = self._three_delivery('c1', 'c2', 'c2')
        repaired = self._three_delivery('c1', 'c2', 'c3')
        self.assertIsNone(correction_content_problem(
            original, repaired, ['$.goal_coverage']))

        deleted = {**repaired, 'goal_coverage': repaired['goal_coverage'][:2]}
        self.assertTrue(correction_content_problem(original, deleted, ['$.goal_coverage']))

        upgraded = self._three_delivery('c1', 'c2', 'c3')
        upgraded['goal_coverage'][2]['verdict'] = 'unmet'
        self.assertTrue(correction_content_problem(original, upgraded, ['$.goal_coverage']))

        invented = self._three_delivery('c1', 'c2', 'c3')
        invented['goal_coverage'][2]['evidence_ref'] = ['invented-evidence']
        self.assertTrue(correction_content_problem(original, invented, ['$.goal_coverage']))

    def test_repairable_coverage_set_requests_the_whole_array_as_one_correction(self):
        work, session = self._three_contract()
        output = self._three_delivery('c1', 'c2', 'c2')
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            evidence = EvidenceStore(root / 'evidence')
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task-1', 'product', 'authorized research', 'authorized',
                                   'simulation_only', budget=Budget.unbounded(), status='running'))
            store.create_work_order(work)
            result, diagnostics, problem = prepare_submission(evidence, work, session, result)
            outcome = protocol_outcome(store, evidence, session, result, diagnostics, problem)

            self.assertEqual(outcome.disposition, BLOCKED)
            state, _ = store._repo.load('delivery_formats', 'sess-coverage')
            self.assertEqual(state['mode'], 'author_correction')
            self.assertEqual(state['correction_fields'], ['$.goal_coverage'])
            self.assertEqual(state['state'], 'pending')

    def test_valid_identity_repair_still_passes_the_real_delivery_gate(self):
        work, session = self._three_contract()
        output = self._three_delivery('c1', 'c2', 'c3')
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temporary:
            evidence = EvidenceStore(Path(temporary) / 'evidence')
            evidence.put('task-1', 'host-observation-1', b'raw observation', kind='text')
            prepared, diagnostics, problem = prepare_submission(evidence, work, session, result)
            self.assertEqual(diagnostics, ())
            self.assertIsNone(problem)
            delivery = Delivery.from_dict(prepared.output)
            outcome = gate_delivery(
                delivery, work.acceptance, evidence, 'task-1', BudgetLedger(),
                expected_work_order_id='wo-1', work_order=work,
                artifacts=(), static_checks=())
            self.assertEqual(outcome.disposition, ACCEPTED)

    def test_unrepairable_coverage_set_does_not_become_a_pointer_retry(self):
        work, session = self._three_contract()
        output = self._three_delivery('c1', 'c2', 'c3')
        output['goal_coverage'] = self._three_coverage('c1', 'c2', 'c3', 'extra')
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            evidence = EvidenceStore(root / 'evidence')
            store = KernelStore(Repository(root / 'store.db'))
            store.create_task(Task('task-1', 'product', 'authorized research', 'authorized',
                                   'simulation_only', budget=Budget.unbounded(), status='running'))
            store.create_work_order(work)
            result, diagnostics, problem = prepare_submission(evidence, work, session, result)
            outcome = protocol_outcome(store, evidence, session, result, diagnostics, problem)

            self.assertEqual(outcome.disposition, BLOCKED)
            self.assertTrue(outcome.protocol_rejected)
            self.assertEqual(outcome.format_state, '')
            self.assertIn('protocol_contract_mismatch', outcome.reason)
            self.assertEqual(store._repo.list_collection('delivery_formats'), [])

    def test_staged_inline_boundary_is_frozen_by_contract_version(self):
        from plumb.kernel.delivery_identity import schema_for_session

        work = WorkOrder(
            'wo-1', 'task-1', 'Static audit', ('Deliver one file.',),
            'fixture', operation='research', research_stage='lab:static',
        )
        for version in (1, 2, 3, 4):
            session = replace(_v2_session(), session_id=f'sess-v{version}',
                              logical_delivery_id=f'sess-v{version}',
                              delivery_contract_version=version)
            schema = schema_for_session(work, session)
            if version < 3:
                self.assertNotIn('maxItems', schema['properties']['artifacts'])
            else:
                self.assertEqual(schema['properties']['artifacts']['maxItems'], 0)

    def test_v3_staged_contract_rejects_inline_artifact_content(self):
        output = _tail_delivery()
        output['evidence_produced'] = []
        output['artifacts'] = [{
            'relative_path': 'analysis_report.md', 'media_type': 'text/markdown',
            'content': '# final report\n' * 1000, 'evidence_refs': ['obs-1'],
        }]
        work = WorkOrder(
            'wo-1', 'task-1', 'Static audit', ('Deliver one file.',),
            'fixture', operation='research', research_stage='lab:static',
        )
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        for version in (3, 4):
            with self.subTest(version=version):
                session = replace(_v2_session(), session_id=f'sess-v{version}',
                                  logical_delivery_id=f'sess-v{version}',
                                  delivery_contract_version=version)
                with tempfile.TemporaryDirectory() as temp:
                    evidence = EvidenceStore(Path(temp) / 'evidence')
                    prepared, diagnostics, problem = prepare_submission(
                        evidence, work, session, result)

                self.assertIn('$.artifacts', [row['path'] for row in diagnostics])
                self.assertEqual(diagnostics[0]['code'], 'maxItems')
                self.assertIsNone(problem)
                self.assertEqual(prepared.output['artifacts'], output['artifacts'])

    def test_explicit_inventory_is_never_reset(self):
        output = _tail_delivery(artifact_refs=[])
        output['evidence_produced'] = [{
            'evidence_id': 'obs-1', 'kind': 'text', 'content': 'raw observation',
        }]
        output['artifacts'] = [{
            'relative_path': 'a.md', 'media_type': 'text/markdown',
            'content': 'not empty', 'evidence_refs': ['obs-1'],
        }]
        work = WorkOrder(
            'wo-1', 'task-1', 'Static audit', ('Deliver one file.',),
            'vuln_crypto_misuse', attempts=1, operation='research',
            research_stage='lab:static',
        )
        session = _v2_session()
        result = SessionResult('task-1', output, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temp:
            prepared, diagnostics, _ = prepare_submission(
                EvidenceStore(Path(temp) / 'evidence'), work, session, result)

        self.assertEqual(diagnostics, ())
        self.assertEqual(prepared.output['evidence_produced'], output['evidence_produced'])
        self.assertEqual(prepared.output['artifacts'], output['artifacts'])

    def test_wire_boundary_noise_preserves_explanations_and_trims_verdicts(self):
        original = _tail_delivery(artifact_refs=[])
        original['open_items'] = [{
            'gap_id': 'gap-1', 'reason': 'missing source', 'next_action': 'recover A.java',
        }]
        original['exit_gate_coverage'] = [{
            'gate_id': 'gate-code_restorer', 'item_id': 'g1', 'verdict': 'met ',
            'reason': 'submitted', 'evidence_refs': ['host-observation-1'],
            'artifact_paths': [],
        }]
        work = WorkOrder(
            'wo-1', 'task-1', 'Static audit', ('Deliver one file.',),
            'vuln_crypto_misuse', attempts=1, operation='research',
            research_stage='lab:static',
        )
        session = _v2_session()
        result = SessionResult('task-1', original, UsageRecord(complete=True))
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'host-observation-1', b'raw', kind='text')
            prepared, diagnostics, _ = prepare_submission(
                evidence, work, session, result)

        self.assertEqual(diagnostics, ())
        self.assertEqual(
            prepared.output['open_items'],
            ['{"gap_id":"gap-1","next_action":"recover A.java","reason":"missing source"}'],
        )
        self.assertEqual(
            prepared.output['exit_gate_coverage'][0]['verdict'], 'met')
        self.assertIsNot(original['open_items'][0], prepared.output['open_items'][0])

    def test_delivery_boundary_treats_absent_pre_c2_evidence_as_empty(self):
        delivery = Delivery.from_dict({
            'work_order_id': 'wo-1', 'status': 'partial', 'findings': [],
            'goal_coverage': [], 'open_items': [], 'exit_gate_coverage': [],
            'artifacts': [], 'material_dependencies': [], 'artifact_refs': []
        })
        self.assertEqual(delivery.evidence_produced, ())

    def test_author_receipt_correction_rejects_invented_contiguous_ids(self):
        original = _tail_delivery(artifact_refs=['staged-artifact-999'])
        candidate = _tail_delivery(artifact_refs=['staged-artifact-989'])
        choices = {'$.artifact_refs': ['staged-artifact-1']}
        self.assertTrue(correction_content_problem(
            original, candidate, ['$.artifact_refs'], artifact_reference_choices=choices))
        candidate = _tail_delivery(artifact_refs=['staged-artifact-1'])
        self.assertIsNone(correction_content_problem(
            original, candidate, ['$.artifact_refs'], artifact_reference_choices=choices))

    def test_non_receipt_correction_leaves_existing_refs_untouched(self):
        delivery = _tail_delivery(artifact_refs=['staged-artifact-existing'])
        self.assertIsNone(correction_content_problem(
            delivery, {**delivery, 'open_items': ['unchanged']}, ['$.open_items']))

    def test_author_patch_scheme_has_a_frozen_receipt_choice_set(self):
        state = {'correction_fields': ['$.artifact_refs'],
                 'artifact_reference_choices': {'$.artifact_refs': ['staged-artifact-1', 'staged-artifact-9']}}
        schema = patch_schema(state, {
            'type': 'object', 'properties': {
                'artifact_refs': {'type': 'array', 'items': {'type': 'string'}}
            }
        })
        field = schema['properties']['corrections']['properties']['$.artifact_refs']
        self.assertTrue(field['uniqueItems'])
        self.assertEqual(field['items']['enum'], ['staged-artifact-1', 'staged-artifact-9'])


if __name__ == '__main__':
    unittest.main()
