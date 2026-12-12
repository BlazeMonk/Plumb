"""Delivery/v2 identity normalization must not reject harmless reference whitespace."""

import unittest

from plumb.kernel.delivery_identity import normalize_delivery_output, coverage_set_diagnostics
from plumb.kernel.records import Session, WorkOrder
from plumb.kernel.assigned_inputs import check_assessments


class DeliveryIdentityTest(unittest.TestCase):
    def _session(self, identifiers=('c1', 'c2', 'c3')):
        return Session('sess-set', 'wo-set', 'task-set', 'expert',
                       delivery_contract_version=2,
                       acceptance_items=tuple({'id': identifier, 'text': identifier}
                                              for identifier in identifiers))

    def _rows(self, *identifiers, verdicts=('met', 'met', 'met', 'met')):
        return [{'criterion_id': identifier, 'verdict': verdict,
                 'evidence_ref': ['host-observation-1'], 'reason': 'Original assessment.'}
                for identifier, verdict in zip(identifiers, verdicts)]

    def test_coverage_extra_row_is_diagnosed_as_an_unrepairable_complete_set(self):
        diagnostic, = coverage_set_diagnostics(
            {'goal_coverage': self._rows('c1', 'c2', 'c3', 'extra')},
            self._session(), 'Coverage set mismatch.')

        self.assertEqual(diagnostic['path'], '$.goal_coverage')
        self.assertEqual(diagnostic['code'], 'coverage_set_mismatch')
        self.assertEqual(diagnostic['expected_count'], 3)
        self.assertEqual(diagnostic['actual_count'], 4)
        self.assertEqual(diagnostic['expected_ids'], ['c1', 'c2', 'c3'])
        self.assertEqual(diagnostic['unknown_ids'], ['extra'])
        self.assertEqual(diagnostic['missing_ids'], [])
        self.assertEqual(diagnostic['duplicate_ids'], [])
        self.assertFalse(diagnostic['repairable'])

    def test_coverage_missing_and_duplicate_are_diagnosed_together(self):
        diagnostic, = coverage_set_diagnostics(
            {'goal_coverage': self._rows('c1', 'c2', 'c2')},
            self._session(), 'Coverage set mismatch.')

        self.assertEqual(diagnostic['actual_count'], 3)
        self.assertEqual(diagnostic['missing_ids'], ['c3'])
        self.assertEqual(diagnostic['duplicate_ids'], ['c2'])
        self.assertTrue(diagnostic['repairable'])

    def test_duplicate_coverage_rows_with_different_verdicts_are_reported(self):
        diagnostic, = coverage_set_diagnostics(
            {'goal_coverage': self._rows('c1', 'c2', 'c2',
                                         verdicts=('met', 'unmet', 'unresolved'))},
            self._session(), 'Coverage set mismatch.')

        self.assertEqual(dagnostic_conflict := diagnostic['conflicting_verdicts'][0],
                         {'criterion_id': 'c2', 'row_indices': [1, 2],
                          'verdicts': ['unmet', 'unresolved']})

    def test_exact_frozen_set_needs_no_set_diagnostic(self):
        self.assertEqual(coverage_set_diagnostics(
            {'goal_coverage': self._rows('c1', 'c2', 'c3')},
            self._session(), 'Coverage set mismatch.'), ())

    def test_evidence_reference_boundary_whitespace_is_trimmed_before_audit_gates(self):
        work = WorkOrder(
            'wo-audit', 'task-1', 'independent audit', ('criterion',), 'vuln_mem_primitive',
            operation='read', inputs=('host-observation-1', 'art-1'),
            exit_review_for='wo-author', exit_review_attempt=1,
            expert_exit_gate={'id': 'gate-a', 'items': [{'id': 'g1'}]},
            exit_review_artifact_refs=('art-1',),
        )
        session = Session('sess-1', 'wo-audit', 'task-1', 'expert',
                         delivery_contract_version=2,
                         acceptance_items=({'id': 'c1', 'text': 'criterion'},))
        output = {
            'work_order_id': 'wo-audit',
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met',
                               'evidence_ref': [' host-observation-1 '], 'reason': 'checked'}],
            'exit_gate_coverage': [{'gate_id': 'gate-a', 'item_id': 'g1', 'verdict': 'met',
                                    'reason': 'checked', 'evidence_refs': ['art-1',
                                     'host-observation-1 '], 'artifact_paths': []}],
            'artifact_refs': [' art-1 '],
            'evidence_produced': [{'evidence_id': ' inline-1 ', 'kind': 'text', 'content': 'x'}],
        }

        normalized = normalize_delivery_output(output, work, session)

        self.assertEqual(normalized['goal_coverage'][0]['evidence_ref'], ['host-observation-1'])
        self.assertEqual(normalized['exit_gate_coverage'][0]['evidence_refs'],
                         ['art-1', 'host-observation-1'])
        self.assertEqual(normalized['artifact_refs'], ['art-1'])
        self.assertEqual(normalized['evidence_produced'][0]['evidence_id'], 'inline-1')
        self.assertIsNone(check_assessments(normalized, work, object()))
        self.assertEqual(output['goal_coverage'][0]['evidence_ref'],
                         [' host-observation-1 '])


if __name__ == '__main__':
    unittest.main()
