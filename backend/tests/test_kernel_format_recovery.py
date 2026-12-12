"""Format repair may add required empty inventories without claiming new research content."""

import json
import tempfile
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from plumb.contracts.delivery import DELIVERY_OUTPUT_SCHEMA
from plumb.kernel.delivery_validation import schema_problems
from plumb.kernel.format_recovery import repair_content_problem
from plumb.kernel.format_fields import diagnosed_wire_fields
from plumb.kernel.records import Session
from plumb.persistence.evidence_store import EvidenceStore


class FormatRecoveryPreservationTest(unittest.TestCase):
    def _session(self):
        return Session('repair-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=2, logical_delivery_id='author-1',
                        delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')

    def _result(self, output):
        return SimpleNamespace(output=output, output_error=None)

    def test_structural_repair_may_add_empty_evidence_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', b'{"status":"complete"}', kind='session_final_raw')
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result({'status': 'complete', 'evidence_produced': []}),
                allow_empty_artifacts=True))

    def test_missing_reason_value_is_not_corrupted_by_rfind_hack(self):
        original = json.dumps({
            'status': 'complete',
            'exit_gate_coverage': [
                {'gate_id': 'gate-vuln_crypto_misuse', 'item_id': 'g1',
                 'verdict': 'met', 'evidence_refs': ['host-observation-1'],
                 'artifact_paths': []},
            ],
        }, ensure_ascii=False)
        original = original.replace('"verdict": "met", "evidence_refs"',
                                    '"verdict": "met", "reason", "evidence_refs"', 1)
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_crypto_misuse', 'item_id': 'g1', 'verdict': 'met',
                'reason': '', 'evidence_refs': ['host-observation-1'], 'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_missing_reason_value_rejects_changed_substantive_repair(self):
        original = '{\n"status":"complete",\n"exit_gate_coverage":[{'
        original += '"gate_id":"gate-a","item_id":"g1","verdict":"met",'
        original += '"reason","evidence_refs":["host-observation-1"],'
        original += '"artifact_paths":[]}]\n}'
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-a', 'item_id': 'g1', 'verdict': 'met',
                'reason': 'invented audit conclusion',
                'evidence_refs': ['host-observation-1'], 'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_missing_key_value_colon_is_recovered_as_structural_delimiter(self):
        original = json.dumps({
            'status': 'complete',
            'exit_gate_coverage': [
                {'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3',
                 'verdict': 'met', 'reason': 'method-family matrix preserved',
                 'evidence_refs': ['sess-1-artifact-1'], 'artifact_paths': []},
            ],
        }, ensure_ascii=False)
        original = original.replace('"item_id": "g3", "verdict": "met"',
                                    '"item_id": "g3", "verdict","met"', 1)
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3', 'verdict': 'met',
                'reason': 'method-family matrix preserved',
                'evidence_refs': ['sess-1-artifact-1'], 'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_missing_key_value_colon_before_array_is_structural(self):
        original = json.dumps({
            'status': 'complete',
            'exit_gate_coverage': [
                {'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3',
                 'verdict': 'met', 'reason': 'array preserved',
                 'evidence_refs': ['host-observation-1'], 'artifact_paths': []},
            ],
        }, ensure_ascii=False)
        original = original.replace('"evidence_refs": ["host-observation-1"]',
                                    '"evidence_refs" ["host-observation-1"]', 1)
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3', 'verdict': 'met',
                'reason': 'array preserved',
                'evidence_refs': ['host-observation-1'], 'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_missing_key_value_colon_rejects_changed_verdict(self):
        original = json.dumps({
            'status': 'complete',
            'exit_gate_coverage': [
                {'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3',
                 'verdict': 'met', 'reason': 'method-family matrix preserved',
                 'evidence_refs': ['sess-1-artifact-1'], 'artifact_paths': []},
            ],
        }, ensure_ascii=False)
        original = original.replace('"item_id": "g3", "verdict": "met"',
                                    '"item_id": "g3", "verdict","met"', 1)
        changed = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_route_bypass', 'item_id': 'g3',
                'verdict': 'unmet', 'reason': 'method-family matrix preserved',
                'evidence_refs': ['sess-1-artifact-1'], 'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(changed)))

    def test_missing_object_key_open_quote_is_recovered_as_structural_delimiter(self):
        original = ('{"status":"complete","entries":'
                     '[{"key":"access-contract",name":"中文说明"}]}')
        corrected = {
            'status': 'complete',
            'entries': [{'key': 'access-contract', 'name': '中文说明'}],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_missing_object_key_open_quote_rejects_changed_substantive_value(self):
        original = ('{"status":"complete","entries":'
                     '[{"key":"access-contract",name":"中文说明"}]}')
        changed = {
            'status': 'complete',
            'entries': [{'key': 'access-contract', 'name': '改动后的说明'}],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', original.encode(),
                         kind='session_final_raw')
            problem = repair_content_problem(evidence, self._session(), self._result(changed))
            self.assertIn('cannot prove preservation', problem)

    def test_missing_object_key_open_quote_recovery_is_not_boolean_value_shorthand(self):
        original = '{"name:"x"}'
        from plumb.kernel.format_recovery import _missing_value_json
        with self.assertRaises(ValueError):
            _missing_value_json(original)


    def test_unknown_null_coverage_field_is_structural_noise(self):
        original = {
            'status': 'partial',
            'exit_gate_coverage': [{
                'gate_id': 'gate-a', 'item_id': 'g1', 'verdict': 'unmet',
                'reason': 'audit evidence preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [], 'verdeclared': None,
            }],
        }
        corrected = deepcopy({key: value for key, value in original['exit_gate_coverage'][0].items()
                              if key != 'verdeclared'})
        diagnostics = [{
            'path': '$.exit_gate_coverage[0].verdeclared',
            'code': 'unknown_field',
        }]
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            state = {'source_diagnostics': diagnostics,
                     'correction_source_ref': 'author-1-final'}
            with patch('plumb.kernel.format_recovery.format_state', return_value=state):
                self.assertIsNone(repair_content_problem(
                    evidence, self._session(),
                    self._result({'status': 'partial', 'exit_gate_coverage': [corrected]}),
                    store=object()))

    def test_non_null_unknown_coverage_field_is_not_removed(self):
        original = {
            'status': 'partial',
            'exit_gate_coverage': [{
                'gate_id': 'gate-a', 'item_id': 'g1', 'verdict': 'unmet',
                'reason': 'audit evidence preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [], 'verdeclared': 'unexpected claim',
            }],
        }
        diagnostics = [{
            'path': '$.exit_gate_coverage[0].verdeclared',
            'code': 'unknown_field',
        }]
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            candidate = deepcopy(original['exit_gate_coverage'][0])
            candidate.pop('verdeclared')
            state = {'source_diagnostics': diagnostics,
                     'correction_source_ref': 'author-1-final'}
            with patch('plumb.kernel.format_recovery.format_state', return_value=state):
                self.assertIsNotNone(repair_content_problem(
                    evidence, self._session(),
                    self._result({'status': 'partial', 'exit_gate_coverage': [candidate]}),
                    store=object()))

    def test_delivery_v3_host_control_wait_alias_is_structural(self):
        diagnostics = [{'path': '$.host_control_wait', 'code': 'unknown_field'}]
        self.assertEqual(diagnosed_wire_fields({'host_control_wait': []}, diagnostics),
                         {'host_control_waits': []})

    def test_colliding_top_level_field_aliases_are_rejected(self):
        diagnostics = [
            {'path': '$.host_control_wait', 'code': 'unknown_field'},
            {'path': '$.host_control_waitt', 'code': 'unknown_field'},
        ]
        with self.assertRaisesRegex(ValueError, 'Colliding diagnosed top-level field spellings'):
            diagnosed_wire_fields(
                {'host_control_wait': [], 'host_control_waitt': []}, diagnostics)
        original = {'status': 'complete', 'host_control_wait': []}
        corrected = {'status': 'complete', 'host_control_waits': []}
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            from unittest.mock import patch
            session = replace(self._session(), delivery_contract_version=3)
            state = {'source_diagnostics': diagnostics, 'correction_source_ref': 'author-1-final',
                      'mode': 'field_spelling'}
            with patch('plumb.kernel.format_recovery.format_state', return_value=state):
                self.assertIsNone(repair_content_problem(
                    evidence, session, self._result(corrected), store=object()))

    def test_top_level_space_typo_is_rejected_without_hack(self):
        original = {'status': 'complete', 'evidence _produced': []}
        corrected = {'status': 'complete', 'evidence_produced': []}
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_top_level_evidence_alias_rejects_invented_value(self):
        original = {'status': 'complete', 'evidence _produced': []}
        corrected = {'status': 'complete', 'evidence_produced': [
            {'evidence_id': 'new', 'kind': 'host', 'content': 'invented'}]}
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_exit_gate_item_id_key_alias_is_structural(self):
        original = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-code_restorer',
                'item-id': 'gz',
                'verdict': 'met',
                'reason': 'audit evidence preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [],
            }],
        }
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-code_restorer',
                'item_id': 'gz',
                'verdict': 'met',
                'reason': 'audit evidence preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))


    def test_exit_gate_eidence_refs_typo_is_rejected_without_hack(self):
        original = {
            'status': 'partial',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_object_injection',
                'item_id': 'g4',
                'verdict': 'met',
                'reason': 'verification design preserved',
                'eidence_refs': ['host-observation-40816'],
                'artifact_paths': [],
            }],
        }
        corrected = {
            'status': 'partial',
            'exit_gate_coverage': [{
                'gate_id': 'gate-vuln_object_injection',
                'item_id': 'g4',
                'verdict': 'met',
                'reason': 'verification design preserved',
                'evidence_refs': ['host-observation-40816'],
                'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_format_repair_rejects_removing_even_null_unknown_exit_gate_fields(self):
        original = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-dynamic_prober',
                'g1': None,
                'item_id': 'g4',
                'verdict': 'met',
                'reason': 'point verdict preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': ['verdict.md'],
            }],
        }
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-dynamic_prober',
                'item_id': 'g4',
                'verdict': 'met',
                'reason': 'point verdict preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': ['verdict.md'],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            problem = repair_content_problem(evidence, self._session(), self._result(corrected))
            self.assertIn('cannot prove preservation', problem)
            # Retaining an unknown field proves content preservation only; the original
            # schema gate still rejects it, so this is never an acceptance shortcut.
            self.assertIsNone(repair_content_problem(
                evidence, self._session(), self._result(original)))
            self.assertEqual(json.loads(evidence.read_bytes('task-1', 'author-1-final')), original)
            schema = DELIVERY_OUTPUT_SCHEMA['properties']['exit_gate_coverage']['items']
            self.assertIn({'path': '$.g1', 'code': 'unknown_field'},
                          schema_problems(original['exit_gate_coverage'][0], schema))

    def test_format_repair_rejects_null_removal_for_substantive_exit_gate_extra(self):
        original = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-dynamic_prober',
                'reaserp': 'stage-contract text',
                'item_id': 'g8',
                'verdict': 'met',
                'reason': 'stage check preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [],
            }],
        }
        corrected = {
            'status': 'complete',
            'exit_gate_coverage': [{
                'gate_id': 'gate-dynamic_prober',
                'item_id': 'g8',
                'verdict': 'met',
                'reason': 'stage check preserved',
                'evidence_refs': ['host-observation-1'],
                'artifact_paths': [],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', json.dumps(original).encode(),
                         kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(), self._result(corrected)))

    def test_format_repair_still_rejects_invented_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = EvidenceStore(Path(temp) / 'evidence')
            evidence.put('task-1', 'author-1-final', b'{"status":"complete"}', kind='session_final_raw')
            self.assertIsNotNone(repair_content_problem(
                evidence, self._session(),
                self._result({'status': 'complete',
                              'evidence_produced': [{'evidence_id': 'new', 'kind': 'host', 'content': 'x'}]}),
                allow_empty_artifacts=True))


if __name__ == '__main__':
    unittest.main()
