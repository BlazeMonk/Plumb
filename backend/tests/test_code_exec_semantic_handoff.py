"""Machine checks for vuln_code_exec dynamic-verification handoff contracts."""

from __future__ import annotations

import importlib.util
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from unittest.mock import patch
import unittest


CHECKER = (
    Path(__file__).resolve().parents[1]
    / 'src/plumb/modules/knowledge/content/experts/vuln_code_exec/scripts/static_audit_check.py'
)
SPEC = importlib.util.spec_from_file_location('code_exec_semantic_checker', CHECKER)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def row(**overrides):
    value = {
        'coverage_id': 'c1', 'class_state': 'expression_eval', 'result': 'candidate',
        'point_ids': ['p1'],
    }
    value.update(overrides)
    return value


def point(**overrides):
    value = {
        'point_id': 'p1', 'expert_class_state': 'expression_eval', 'coverage_ids': ['c1'],
        'trigger_style': 'request', 'coverage_status': 'candidate', 'state': 'included',
        'burp_request_file': ['request.burp'],
        'controlled_inputs': [
            {'name': 'xquery', 'request_part': 'query', 'required': True,
             'request_locator': 'xquery', 'evidence_refs': ['e1']},
        ],
        'execution_identity': {
            'name': 'Generic XPath Engine', 'version': 'generic-1.0',
            'dialect': 'Generic XPath dialect',
            'interceptor_or_normalizer': {
                'kind': 'none', 'location': 'src/Engine.java:20',
                'state': 'not_enforced', 'evidence_refs': ['e2'],
            },
            'attribution': {
                'engine_identity': 'src/Engine.java:20',
                'engine_version': 'lib/engine-manifest.txt:10',
                'dialect_or_call_form': 'src/Evaluator.java:35',
            },
            'evidence_refs': ['e3'],
        },
    }
    value.update(overrides)
    return value


def trigger(text=None):
    if text is not None:
        return text
    return '''trigger_style: request
trigger_preconditions: direct request reaches the evaluator
request_sequence:
1. send the displayed request and two controls
2. keep the ordinary request and the marker-controlled request apart
environment_requirements: restored target service is available
authorization_requirements: runtime session classification is recorded but not judged
side_effect_requirements: benign expression and marker expression must differ
state_setup: no business state required
'''


def request(text=None):
    if text is not None:
        return text
    return '''GET /evaluator?xquery=<encoded-query>&language=generic HTTP/1.1
Host: target
Accept: */*
Connection: close

'''


def snapshot(point_document=None, trigger_text=None, request_text=None):
    return {
        'rows': [row()],
        'points': {'p1': point_document or point()},
        'documents': {
            'points/p1/trigger.md': trigger(trigger_text),
            'points/p1/request.burp': request(request_text),
        },
    }


def snapshot_files(point_document, files, trigger_text=None):
    documents = {
        'points/p1/trigger.md': trigger(trigger_text),
        **{f'points/p1/{name}': content for name, content in files.items()},
    }
    return {'rows': [row()], 'points': {'p1': point_document}, 'documents': documents}


class CodeExecSemanticHandoffTest(unittest.TestCase):
    def test_complete_generic_candidate_passes(self):
        self.assertEqual(MODULE.check(snapshot()), [])

    def test_missing_machine_handoff_fields_is_rejected(self):
        problems = MODULE.check(snapshot(point_document=point(
            controlled_inputs=None,
            execution_identity=None,
        )))
        codes = [problem['code'] for problem in problems]
        self.assertIn('expert.controlled_inputs_missing', codes)
        self.assertIn('expert.execution_identity_missing', codes)

    def test_engine_identity_requires_three_attribution_evidence(self):
        document = point()
        document['execution_identity'].pop('attribution')
        problems = MODULE.check(snapshot(point_document=document))
        self.assertIn(
            'expert.execution_identity_attribution',
            [value['code'] for value in problems])

    def test_generic_engine_attribution_is_rejected(self):
        document = point()
        document['execution_identity']['attribution'] = {
            'engine_identity': 'name is sourced from restored code',
            'engine_version': 'version is sourced from restored artifact',
            'dialect_or_call_form': 'sink call form is sourced from code',
        }
        codes = [problem['code'] for problem in MODULE.check(
            snapshot(point_document=document))]
        self.assertIn('expert.execution_identity_attribution_engine_identity', codes)
        self.assertIn('expert.execution_identity_attribution_engine_version', codes)
        self.assertIn('expert.execution_identity_attribution_dialect_or_call_form', codes)

    def test_scoped_not_found_attribution_is_accepted(self):
        document = point()
        document['execution_identity']['attribution'] = {
            'engine_identity': 'not_found:main package script engines and registered factories',
            'engine_version': 'not_found:manifests, lockfiles, and dependency directories',
            'dialect_or_call_form': 'src/Evaluator.java:35',
        }
        self.assertEqual(MODULE.check(snapshot(point_document=document)), [])

    def test_unresolved_trigger_language_is_rejected(self):
        problems = MODULE.check(snapshot(trigger_text=(
            'trigger_style: request\n'
            'trigger_preconditions: None\n'
            'request_sequence: 1. Send request\n'
            'environment_requirements: lab\n'
            'authorization_requirements: not judged\n'
            'side_effect_requirements: \n'
            'state_setup: errorMessage placeholder remains because the output is truncated\n'
        )))
        codes = [problem['code'] for problem in problems]
        self.assertIn('expert.trigger_placeholder', codes)
        self.assertIn('expert.trigger_empty_field', codes)

    def test_empty_request_without_controlled_input_is_rejected(self):
        problems = MODULE.check(snapshot(
            point_document=point(),
            trigger_text=trigger(),
            request_text='GET /evaluator HTTP/1.1\nHost: target\r\n\r\n',
        ))
        self.assertIn('expert.request_input_missing', [value['code'] for value in problems])

    def test_not_request_marker_cannot_back_a_request_trigger(self):
        problems = MODULE.check(snapshot(request_text='not_request_triggerable\n'))
        self.assertIn('expert.request_style_contradiction', [value['code'] for value in problems])


    def test_valid_multipart_request_passes(self):
        multipart = (
            'POST /upload HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: multipart/form-data; boundary=boundary\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '--boundary\n'
            'Content-Disposition: form-data; name="sample_input"\n'
            '\n'
            '<controlled-value>\n'
            '--boundary--\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'sample_input', 'request_part': 'multipart',
                 'required': True, 'request_locator': 'sample_input',
                 'evidence_refs': ['e1']},
            ]
        )
        self.assertEqual(
            MODULE.check(snapshot_files(point_document, {'request.burp': multipart})), [])

    def test_truncated_multipart_request_is_rejected(self):
        multipart = (
            'POST /upload HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: multipart/form-data; boundary=boundary\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '--boundary\n'
            'Content-Disposition: form-data; name="library-id"\n'
            '\n'
            '<runtime-id>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'sample_input', 'request_part': 'multipart',
                 'required': True, 'request_locator': 'sample_input',
                 'evidence_refs': ['e1']},
            ]
        )
        problems = MODULE.check(snapshot_files(point_document, {'request.burp': multipart}))
        codes = [value['code'] for value in problems]
        self.assertIn('expert.multipart_body_incomplete', codes)
        self.assertIn('expert.request_input_missing', codes)

    def test_valid_soap_request_passes(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">\n'
            '<soap:Body><runCommand commandName="COMMAND_PLACEHOLDER"/></soap:Body>\n'
            '</soap:Envelope>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'soap',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ]
        )
        with patch.object(ElementTree, 'fromstring', return_value=object()):
            self.assertEqual(
                MODULE.check(snapshot_files(point_document, {'request.burp': soap})), [])

    def test_placeholder_soap_element_is_rejected(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:runCommand commandName="COMMAND_PLACEHOLDER"/>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'soap',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ]
        )
        with patch.object(
            ElementTree, 'fromstring',
            side_effect=ElementTree.ParseError('placeholder XML is malformed')):
            codes = [value['code'] for value in MODULE.check(
                snapshot_files(point_document, {'request.burp': soap}))]
        self.assertIn('expert.xml_body_invalid', codes)

    def test_missing_xml_parser_is_reported_without_crashing(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">\n'
            '<soap:Body><runCommand commandName="COMMAND_PLACEHOLDER"/></soap:Body>\n'
            '</soap:Envelope>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'soap',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ]
        )
        with patch.dict(sys.modules, {'xml.etree.ElementTree': None}):
            problems = MODULE.check(snapshot_files(
                point_document, {'request.burp': soap}))
        self.assertIn('expert.xml_checker_unavailable', [value['code'] for value in problems])
        self.assertEqual('runtime', problems[0]['repair_kind'])
        self.assertNotIn('expert.request_input_missing', {value['code'] for value in problems})

    def test_xml_parser_creation_failure_is_reported_as_runtime(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">\n'
            '<soap:Body><runCommand commandName="COMMAND_PLACEHOLDER"/></soap:Body>\n'
            '</soap:Envelope>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'soap',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ]
        )
        with patch.object(ElementTree, 'fromstring',
                          side_effect=ImportError('No module named expat')):
            problems = MODULE.check(snapshot_files(
                point_document, {'request.burp': soap}))
        self.assertIn('expert.xml_checker_unavailable', [value['code'] for value in problems])
        self.assertEqual('runtime', problems[0]['repair_kind'])

    def test_xml_runtime_problem_does_not_mask_json_validation(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">\n'
            '<soap:Body><runCommand commandName="COMMAND_PLACEHOLDER"/></soap:Body>\n'
            '</soap:Envelope>\n'
        )
        malformed_json = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: application/json\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '{"commandName":"COMMAND_PLACEHOLDER"\n'
        )
        point_document = point(
            trigger_style='stateful',
            burp_request_file=['request_01.burp', 'request_02.burp'],
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'json',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ],
        )
        with patch.dict(sys.modules, {'xml.etree.ElementTree': None}):
            problems = MODULE.check(snapshot_files(point_document, {
                'request_01.burp': soap,
                'request_02.burp': malformed_json,
            }, trigger_text=trigger()))
        codes = {value['code'] for value in problems}
        self.assertIn('expert.xml_checker_unavailable', codes)
        self.assertIn('expert.json_body_invalid', codes)

    def test_unexpected_xml_checker_exception_is_not_disguised_as_unavailable(self):
        soap = (
            'POST /service HTTP/1.1\n'
            'Host: target\n'
            'Content-Type: text/xml; charset=UTF-8\n'
            'Content-Length: <calculated-content-length>\n'
            'Connection: close\n'
            '\n'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">\n'
            '<soap:Body><runCommand commandName="COMMAND_PLACEHOLDER"/></soap:Body>\n'
            '</soap:Envelope>\n'
        )
        point_document = point(
            controlled_inputs=[
                {'name': 'commandName', 'request_part': 'soap',
                 'required': True, 'request_locator': 'commandName',
                 'evidence_refs': ['e1']},
            ]
        )
        with patch.object(ElementTree, 'fromstring', side_effect=TypeError('unexpected checker fault')):
            with self.assertRaises(TypeError):
                MODULE.check(snapshot_files(point_document, {'request.burp': soap}))

    def test_stateful_candidate_needs_setup_and_trigger_requests(self):
        first = 'POST /setup?sample_input=<controlled-value> HTTP/1.1\nHost: target\n\n'
        second = 'POST /trigger?sample_input=<controlled-value> HTTP/1.1\nHost: target\n\n'
        point_document = point(
            trigger_style='stateful',
            controlled_inputs=[
                {'name': 'sample_input', 'request_part': 'query', 'required': True,
                 'request_locator': 'sample_input', 'evidence_refs': ['e1']},
            ])
        single = MODULE.check(snapshot_files(
            point_document, {'request_01.burp': first}, trigger_text=trigger() ))
        self.assertIn('expert.stateful_request_sequence_missing',
                      [value['code'] for value in single])
        point_document['burp_request_file'] = ['request_01.burp', 'request_02.burp']
        handled_by_two = MODULE.check(snapshot_files(
            point_document, {'request_01.burp': first, 'request_02.burp': second}))
        self.assertEqual(handled_by_two, [])

    def test_non_http_candidate_may_use_the_not_request_marker(self):
        problems = MODULE.check(snapshot(
            point_document=point(trigger_style='native'),
            request_text=(
                'not_request_triggerable\n'
                'callee=generic_native_entry\n'
                'required_input=xquery\n'
                'calling_convention=explicit machine call evidence\n'
            ),
        ))
        self.assertEqual(problems, [])


class CanonicalEntryBindingTest(unittest.TestCase):
    def baseline_snapshot(self, binding, trace=None):
        source_path = '/accepted/config/route-registry.xml'
        resolved = 'app.web.GoodController'
        row_value = row(
            baseline_key='interface_inventory', baseline_identifier='i1',
            group_id='grp-i1', result='refuted', trace_ref='trace-i1',
            class_state='other',
            class_reason='the concrete operation does not reach an evaluator')
        row_value['coverage_id'] = 'cov-i1'
        group = {
            'group_id': 'grp-i1',
            'member_coverage_ids': ['cov-i1'],
            'trace_ref': 'trace-i1',
            'equivalence_conditions': ['same canonical handler'],
            'member_bindings': {'cov-i1': binding},
        }
        trace = trace if trace is not None else {
            'trace_id': 'trace-i1', 'kind': 'applicability_trace',
            'stop_state': 'not_applicable',
            'hops': [
                {'location': source_path, 'action': 'accepted baseline registration'},
                {'location': resolved, 'action': 'concrete implementation has no evaluator call'},
            ],
        }
        return {
            'rows': [row_value],
            'groups': [group],
            'traces': [trace],
            'baseline': {
                'interface_inventory|i1': {
                    'key': 'interface_inventory', 'identifier': 'i1',
                    'type': 'interface_inventory',
                    'row': {
                        'source_path': source_path,
                        'notes': f'servlet={resolved}',
                    },
                },
            },
        }

    def test_identity_only_binding_rejects_closed_result(self):
        # This is the task-136 regression shape: the group only names the interface and the trace
        # only repeats the coverage reason. It cannot prove which same-name implementation was read.
        source_path = '/accepted/config/route-registry.xml'
        row_value = row(
            baseline_key='interface_inventory', baseline_identifier='i1',
            group_id='grp-i1', result='refuted', trace_ref='trace-i1',
            class_state='other', class_reason='no source-to-sink edge',
        )
        row_value['coverage_id'] = 'cov-i1'
        group = {
            'group_id': 'grp-i1', 'member_coverage_ids': ['cov-i1'],
            'trace_ref': 'trace-i1', 'member_bindings': {'cov-i1': 'i1'},
        }
        trace = {
            'trace_id': 'trace-i1', 'kind': 'applicability_trace',
            'stop_state': 'not_applicable',
            'hops': [{'location': 'i1', 'action': 'preserved row result'}],
        }
        snapshot = {
            'rows': [row_value], 'groups': [group], 'traces': [trace],
            'baseline': {
                'interface_inventory|i1': {
                    'key': 'interface_inventory', 'identifier': 'i1',
                    'type': 'interface_inventory',
                    'row': {'source_path': source_path,
                            'notes': 'servlet=app.web.GoodController'},
                },
            },
        }
        codes = [problem['code'] for problem in MODULE.check(snapshot)]
        self.assertIn('expert.entry_binding_missing', codes)

    def test_canonical_binding_with_two_hops_passes(self):
        binding = {
            'source_anchor': '/accepted/config/route-registry.xml',
            'resolved_entry': 'app.web.GoodController',
            'resolution_evidence_refs': ['observation-1'],
            'candidate_match_count': 1,
        }
        self.assertEqual(MODULE.check(self.baseline_snapshot(binding)), [])

    def test_multiple_matches_need_disambiguation(self):
        binding = {
            'source_anchor': '/accepted/config/route-registry.xml',
            'resolved_entry': 'app.web.GoodController',
            'resolution_evidence_refs': ['observation-1'],
            'candidate_match_count': 3,
        }
        codes = [problem['code'] for problem in MODULE.check(self.baseline_snapshot(binding))]
        self.assertIn('expert.entry_binding_ambiguous_match', codes)

    def test_trace_must_retain_source_and_canonical_handler(self):
        binding = {
            'source_anchor': '/accepted/config/route-registry.xml',
            'resolved_entry': 'app.web.GoodController',
            'resolution_evidence_refs': ['observation-1'],
            'candidate_match_count': 1,
        }
        trace = {
            'trace_id': 'trace-i1', 'kind': 'applicability_trace',
            'stop_state': 'not_applicable',
            'hops': [{'location': 'ic1', 'action': 'preserved row result'}],
        }
        snapshot = self.baseline_snapshot(binding, trace=trace)
        codes = [problem['code'] for problem in MODULE.check(snapshot)]
        self.assertIn('expert.entry_trace_source_anchor', codes)
        self.assertIn('expert.entry_trace_resolved_entry', codes)
        self.assertIn('expert.entry_trace_shallow', codes)



if __name__ == '__main__':
    unittest.main()
