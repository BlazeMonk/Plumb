"""Partial analysis must not invent reading evidence or force false equivalence."""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from plumb.kernel.static_audit_validation import _ParsedState, _expert_problems

_GATE_TEST_PATH = Path(__file__).with_name('test_static_audit_gate.py')
_GATE_TEST_SPEC = importlib.util.spec_from_file_location('_static_audit_gate_fixture', _GATE_TEST_PATH)
fixtures = importlib.util.module_from_spec(_GATE_TEST_SPEC)
sys.modules[_GATE_TEST_SPEC.name] = fixtures
_GATE_TEST_SPEC.loader.exec_module(fixtures)


ROOT = Path(__file__).resolve().parents[1] / 'src/plumb/modules/knowledge/content/experts'


def checker(expert):
    path = ROOT / expert / 'scripts/static_audit_check.py'
    spec = importlib.util.spec_from_file_location(expert, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check


class PartialSemanticsTest(unittest.TestCase):
    def test_bound_checker_survives_installed_file_replacement(self):
        fixture = fixtures.StaticAuditGateTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        work = fixture.work()
        config = work.artifact_contract['static_audit']
        changed = fixture.root / 'changed_checker.py'
        changed.write_text('raise RuntimeError("must not execute replacement")\n')
        with patch('pathlib.Path.read_bytes', side_effect=AssertionError('installed source must not be read')):
            self.assertEqual(_expert_problems(work, config, _ParsedState()), [])
            missing = {**config, 'local_checker_source': None}
            self.assertEqual(_expert_problems(work, missing, _ParsedState())[0]['code'],
                             'checker.source')

    def test_expert_checker_receives_point_and_request_documents(self):
        fixture = fixtures.StaticAuditGateTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        work = fixture.work(expert='vuln_code_exec')
        bound_config = work.artifact_contract['static_audit']
        changed = fixture.root / 'document-passing-checker.py'
        source = ('def check(snapshot):\n'
                  '    expected = {\'request.burp\': \'GET / HTTP/1.1\'}\n'
                  '    if snapshot.get(\'documents\') != expected:\n'
                  '        return [{\'code\': \'expert.documents_missing\',\n'
                  '                 \'artifact\': \'request.burp\',\n'
                  '                 \'message\': \'request documents were not passed\'}]\n'
                  '    return []\n')
        changed.write_text(source)
        config = {**bound_config, 'local_checker_source': source}
        with patch('pathlib.Path.read_bytes', side_effect=AssertionError('installed source must not be read')):
            state = _ParsedState()
            self.assertEqual(_expert_problems(
                work, config, state, {'request.burp': 'GET / HTTP/1.1'}), [])
            problems = _expert_problems(work, config, state)
            self.assertEqual(problems[0]['code'], 'expert.documents_missing')

    def test_unread_handler_is_backlog_not_a_fabricated_static_stop(self):
        row = {'class_state': 'other', 'result': 'unresolved',
               'analysis_state': 'not_analyzed',
               'class_reason': 'Handler A ownership analysis remains outstanding',
               'unresolved_reason': 'not analyzed yet',
               'next_step': 'Read A.handle and resolve the resource key consumer'}
        check = checker('vuln_authz_horizontal')
        self.assertEqual(check({'rows': [row]}), [])
        row['analysis_state'] = 'static_unknown'
        self.assertIn('expert.generic_unresolved_reason',
                      [p['code'] for p in check({'rows': [row]})])

    def test_same_file_different_methods_need_not_claim_equivalence(self):
        rows, groups = [], []
        for method in ('encrypt', 'verify'):
            rows.append({'coverage_id': method, 'group_id': method,
                         'class_state': 'other', 'result': 'unresolved',
                         'analysis_state': 'not_analyzed',
                         'class_reason': f'Consumer in A.{method} remains to be inspected',
                         'row_locator': f'{method} | src/A.java'})
            groups.append({'group_id': method, 'member_coverage_ids': [method]})
        self.assertEqual(checker('vuln_crypto_misuse')({'rows': rows, 'groups': groups}), [])

    def test_generic_crypto_negative_still_fails(self):
        row = {'class_state': 'other', 'analysis_state': 'analyzed',
               'result': 'not_applicable', 'class_reason': 'no crypto sink'}
        problems = checker('vuln_crypto_misuse')({'rows': [row]})
        self.assertIn('expert.generic_negative_reason', [p['code'] for p in problems])

    def test_generic_refuted_authz_gate_is_rejected(self):
        row = {'coverage_id': 'c1', 'class_state': 'same_role_cross_object',
               'analysis_state': 'analyzed', 'result': 'refuted',
               'trace_ref': 't1', 'point_ids': ['p1']}
        trace = {'trace_id': 't1', 'kind': 'reverse_trace', 'stop_state': 'blocked',
                 'hops': [{'location': 'src/Gate.java:20',
                           'action': 'identity gate rejects mismatched subject'}]}
        point = {'point_id': 'p1', 'expert_class_state': 'same_role_cross_object',
                 'sink': {'location': 'src/Sink.java:10'}}
        problems = checker('vuln_authz_horizontal')({
            'rows': [row], 'traces': [trace], 'points': {'p1': point}})
        self.assertIn('expert.authz_trace_sink_anchor', [p['code'] for p in problems])
        self.assertIn('expert.authz_refuted_trace_depth', [p['code'] for p in problems])

    def test_sink_anchored_authz_trace_passes(self):
        row = {'coverage_id': 'c1', 'class_state': 'same_role_cross_object',
               'analysis_state': 'analyzed', 'result': 'refuted',
               'trace_ref': 't1', 'point_ids': ['p1']}
        trace = {'trace_id': 't1', 'kind': 'reverse_trace', 'stop_state': 'blocked',
                 'hops': [
                     {'location': 'managed/x/y/Sink.java:10',
                      'action': 'consume the request-selected object id'},
                     {'location': 'src/Gate.java:20',
                      'action': 'compare the consumed object key with the session subject and reject on mismatch'},
                 ]}
        point = {'point_id': 'p1', 'expert_class_state': 'same_role_cross_object',
                 'sink': {'location': 'Sink.java:10'}}
        self.assertEqual(checker('vuln_authz_horizontal')({
            'rows': [row], 'traces': [trace], 'points': {'p1': point}}), [])

    def test_composed_authz_sink_allows_the_declared_sink_within_prefix_hops(self):
        row = {'coverage_id': 'c1', 'class_state': 'same_role_cross_object',
               'analysis_state': 'analyzed', 'result': 'candidate',
               'trace_ref': 't1', 'point_ids': ['p1']}
        trace = {'trace_id': 't1', 'kind': 'reverse_trace', 'stop_state': 'entry',
                 'hops': [
                     {'location': 'src/PreSink.java:30',
                      'action': 'read identity properties used by the sink'},
                     {'location': 'src/Sink.java:20', 'action': 'consume target object'},
                     {'location': 'src/Entry.java:10', 'action': 'accepted entry'},
                 ]}
        point = {'point_id': 'p1', 'expert_class_state': 'same_role_cross_object',
                 'sink': {'location': 'src/Sink.java:20; src/Sink.java:42'}}
        self.assertEqual(checker('vuln_authz_horizontal')({
            'rows': [row], 'traces': [trace], 'points': {'p1': point}}), [])


class RouteBypassMethodSemanticsTest(unittest.TestCase):
    def catalog(self, **overrides):
        value = {
            'status': 'complete',
            'method_family_count': 12,
            'candidate_method_count': 1,
            'refuted_method_count': 10,
            'not_applicable_method_count': 1,
            'unresolved_method_count': 0,
            'representative_witness_count': 1,
            'candidate_method_ids': ['path-view-relative-segment-mismatch'],
            'missing_evidence_gap_ids': [],
            'evidence_source_check': {
                'status': 'complete',
                'source_types': ['restored_or_extracted_material', 'configuration',
                                 'runtime_read_only_observation'],
                'source_inventory': [
                    {'plane': 'access', 'source_ref': 'host-access-filter',
                     'source_type': 'restored_or_extracted_material', 'scope': 'access matcher semantics'},
                    {'plane': 'dispatch', 'source_ref': 'host-router-config',
                     'source_type': 'configuration', 'scope': 'dispatch mapping semantics'},
                    {'plane': 'both', 'source_ref': 'host-runtime-route-state',
                     'source_type': 'runtime_read_only_observation',
                     'scope': 'effective access and route state'},
                ],
                'source_union_complete': True,
                'runtime_read_only_collection_attempted': True,
                'unresolved_gap_reopened': True,
            },
            'gate_applicability_exclusions': [
                {'gate_id': 'g6', 'state': 'not_applicable',
                 'evidence_refs': ['host-no-apache-layer'], 'gap_id': None},
                {'gate_id': 'g7', 'state': 'not_applicable',
                 'evidence_refs': ['host-no-nested-dispatch'], 'gap_id': None},
            ],
            'self_check': {
                'no_request_sent': True,
                'confirmed_claim_present': False,
                'cross_class_verdict_present': False,
                'candidate_support_complete': True,
                'gate_exclusions_registered': True,
                'interface_denominator_used': False,
                'trace_paths_verified': True,
            },
        }
        value.update(overrides)
        return value

    def method_point(self):
        return {
            'method_id': 'path-view-relative-segment-mismatch',
            'method_family': 'view-difference',
            'access_plane_semantics': 'allow a public prefix using the raw request path',
            'access_plane_evidence_refs': ['host-access-matcher'],
            'dispatch_plane_semantics': 'resolve the canonical request path after relative-segment normalization',
            'dispatch_plane_evidence_refs': ['host-dispatch-normalizer'],
            'request_transformation': 'relative segments are normalized after access-scope membership is decided',
            'transformation_evidence_refs': ['host-normalize-before-dispatch'],
            'crossed_scope': 'a request admitted to the public prefix resolves to a protected route class',
            'scope_crossing': {
                'access_plane_scope': '/admin/* raw auth exception',
                'protected_dispatch_scope': '/ext/scriptTestServ',
                'candidate_request_shape': '/admin/%2e%2e/ext/scriptTestServ',
                'candidate_access_result_without_credentials': 'raw path is treated as an auth exception',
                'direct_control_request_shape': '/ext/scriptTestServ',
                'direct_control_access_result_without_credentials': 'direct protected path redirects without a session',
                'dispatch_target': 'ScriptTestServlet',
                'scope_delta': 'raw request starts in the auth-exempt admin scope and canonical dispatch enters the protected ext route',
            },
            'derivation_rule': 'compose the allowed prefix with relative segments and any target route class understood by the resolver',
            'representative_witness': 'source/config lines demonstrate raw-path matching followed by canonical routing',
            'representative_witness_refs': ['host-route-witness'],
            'negative_control': 'the same public prefix without relative segments resolves to a public route class',
            'negative_control_evidence_refs': ['host-negative-control'],
            'downstream_controls': ['csrf-guard'],
        }

    def test_complete_method_catalog_and_candidate_pass(self):
        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'baseline_key': 'route_method_surface',
               'baseline_identifier': 'route-access-dispatch-methods',
               'class_state': 'path_normalization', 'result': 'candidate',
               'trace_ref': 'trace-mf09',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization', 'trace_ref': 'trace-mf09',
                 'baselines': [{'key': 'route_method_surface',
                                'identifier': 'route-access-dispatch-methods'}],
                 'route_bypass_method': self.method_point()}
        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog()}
        self.assertEqual(checker('vuln_route_bypass')({
            'rows': [row], 'points': {'path-view-relative-segment-mismatch': point},
            'report': report}), [])

    def test_same_scope_normalization_witness_is_not_a_route_bypass_candidate(self):
        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'baseline_key': 'route_method_surface',
               'baseline_identifier': 'route-access-dispatch-methods',
               'class_state': 'path_normalization', 'result': 'candidate',
               'trace_ref': 'trace-mf09',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization', 'trace_ref': 'trace-mf09',
                 'baselines': [{'key': 'route_method_surface',
                                'identifier': 'route-access-dispatch-methods'}],
                 'route_bypass_method': self.method_point()}
        point['route_bypass_method']['scope_crossing'].update({
            'access_plane_scope': '/ext/*',
            'protected_dispatch_scope': '/ext/*',
            'candidate_request_shape': '/ext/foo/%2e%2e/scriptTestServ',
            'candidate_access_result_without_credentials': 'raw path remains in the protected ext scope',
            'direct_control_request_shape': '/ext/scriptTestServ',
            'direct_control_access_result_without_credentials': 'raw path remains in the protected ext scope',
        })
        report = {'full_analysis_status': 'partial',
                  'route_bypass_method_catalog': self.catalog(
                      status='partial', missing_evidence_gap_ids=['gap1'])}
        problems = checker('vuln_route_bypass')({
            'rows': [row], 'points': {point['point_id']: point},
            'report': report, 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_candidate_same_scope_witness',
                      [p['code'] for p in problems])
        self.assertIn('expert.route_candidate_identical_access_result',
                      [p['code'] for p in problems])

    def test_candidate_must_record_no_credential_direct_control(self):
        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'baseline_key': 'route_method_surface',
               'baseline_identifier': 'route-access-dispatch-methods',
               'class_state': 'path_normalization', 'result': 'candidate',
               'trace_ref': 'trace-mf09',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization', 'trace_ref': 'trace-mf09',
                 'baselines': [{'key': 'route_method_surface',
                                'identifier': 'route-access-dispatch-methods'}],
                 'route_bypass_method': self.method_point()}
        del point['route_bypass_method']['scope_crossing']['direct_control_request_shape']
        report = {'full_analysis_status': 'partial',
                  'route_bypass_method_catalog': self.catalog(
                      status='partial', missing_evidence_gap_ids=['gap1'])}
        problems = checker('vuln_route_bypass')({
            'rows': [row], 'points': {point['point_id']: point},
            'report': report, 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_candidate_scope_crossing_field',
                      [p['code'] for p in problems])

    def test_complete_catalog_requires_runtime_and_plane_source_union(self):
        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog()}
        source = report['route_bypass_method_catalog']['evidence_source_check']
        source['source_types'] = source['source_types'][:2]
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.source_type_union',
                      [problem['code'] for problem in problems])

        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog()}
        source = report['route_bypass_method_catalog']['evidence_source_check']
        source['source_inventory'] = source['source_inventory'][:1]
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.source_plane_union',
                      [problem['code'] for problem in problems])

    def test_complete_catalog_requires_concrete_runtime_source(self):
        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog()}
        source = report['route_bypass_method_catalog']['evidence_source_check']
        source['source_inventory'] = [
            entry for entry in source['source_inventory']
            if entry['source_type'] != 'runtime_read_only_observation'
        ]
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.runtime_source_inventory',
                      [problem['code'] for problem in problems])

        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog()}
        source = report['route_bypass_method_catalog']['evidence_source_check']
        source['source_types'] = source['source_types'] + ['bad_source_type']
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.evidence_source_type_value',
                      [problem['code'] for problem in problems])

    def test_retained_gap_must_record_reopened_source_search(self):
        report = {'full_analysis_status': 'partial',
                  'route_bypass_method_catalog': self.catalog(
                      status='partial', candidate_method_count=0,
                      candidate_method_ids=[], unresolved_method_count=1,
                      missing_evidence_gap_ids=['gap-mf01'])}
        source = report['route_bypass_method_catalog']['evidence_source_check']
        source['status'] = 'partial'
        source['source_union_complete'] = False
        source['unresolved_gap_reopened'] = False
        source['runtime_read_only_collection_attempted'] = False
        problems = checker('vuln_route_bypass')({
            'rows': [], 'report': report, 'gaps': [{'gap_id': 'gap-mf01'}]})
        self.assertIn('expert.route_method.gap_not_reopened',
                      [problem['code'] for problem in problems])
        self.assertIn('expert.route_method.gap_runtime_not_attempted',
                      [problem['code'] for problem in problems])

    def test_interface_inventory_without_method_catalog_is_rejected(self):
        report = {'full_analysis_status': 'complete'}
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.missing', [problem['code'] for problem in problems])

    def test_complete_claim_requires_method_catalog(self):
        report = {'full_analysis_status': 'complete',
                  'route_bypass_method_catalog': self.catalog(
                      status='partial', missing_evidence_gap_ids=['gap1'])}
        problems = checker('vuln_route_bypass')({
            'rows': [], 'report': report, 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_method.complete_claim_mismatch',
                      [problem['code'] for problem in problems])

    def test_partial_method_catalog_must_name_real_gap(self):
        report = {'full_analysis_status': 'partial',
                  'route_bypass_method_catalog': self.catalog(status='partial')}
        problems = checker('vuln_route_bypass')({
            'rows': [], 'report': report, 'gaps': []})
        self.assertIn('expert.route_method.incomplete_without_gap',
                      [problem['code'] for problem in problems])
        report['route_bypass_method_catalog']['missing_evidence_gap_ids'] = ['gap1']
        report['route_bypass_method_catalog']['candidate_method_count'] = 0
        report['route_bypass_method_catalog']['candidate_method_ids'] = []
        self.assertEqual([p['code'] for p in checker('vuln_route_bypass')({
            'rows': [], 'report': report, 'gaps': [{'gap_id': 'gap1'}]})], [])

    def test_complete_catalog_must_close_twelve_baseline_families(self):
        report = {'route_bypass_method_catalog': self.catalog(method_family_count=1)}
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report})
        self.assertIn('expert.route_method.baseline_families',
                      [problem['code'] for problem in problems])

    def test_candidate_must_bind_reusable_method_not_only_endpoint(self):
        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'class_state': 'path_normalization', 'result': 'candidate',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization'}
        report = {'full_analysis_status': 'partial',
                  'route_bypass_method_catalog': self.catalog(
                      status='partial', missing_evidence_gap_ids=['gap1'])}
        problems = checker('vuln_route_bypass')({
            'rows': [row], 'points': {'path-view-relative-segment-mismatch': point},
            'report': report, 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_candidate_method_missing',
                      [problem['code'] for problem in problems])


    def test_unresolved_method_family_is_structured_partial_not_silent_failure(self):
        rows = [{
            'coverage_id': 'cov-mf01', 'group_id': 'group-cov-mf01',
            'class_state': 'path_normalization', 'analysis_state': 'static_unknown',
            'result': 'unresolved', 'trace_ref': 'trace-mf01',
            'class_reason': 'missing the resolver implementation that proves segment normalization',
            'gap_ids': ['gap-mf01'], 'unresolved_reason': 'dispatch normalizer implementation not supplied',
            'next_step': 'provide the current resolver semantics',
        }]
        groups = [{
            'group_id': 'group-cov-mf01', 'member_coverage_ids': ['cov-mf01'],
            'member_bindings': {'cov-mf01': 'cov-mf01'}, 'trace_ref': 'trace-mf01',
            'equivalence_conditions': ['one method family, one independent trace'],
        }]
        report = {
            'full_analysis_status': 'partial',
            'route_bypass_method_catalog': self.catalog(
                status='partial', method_family_count=1, candidate_method_count=0,
                refuted_method_count=0, not_applicable_method_count=0,
                unresolved_method_count=1, representative_witness_count=0,
                candidate_method_ids=[],
                missing_evidence_gap_ids=['gap-mf01']),
        }
        problems = checker('vuln_route_bypass')({
            'rows': rows, 'groups': groups, 'gaps': [{'gap_id': 'gap-mf01'}],
            'report': report})
        self.assertEqual([problem['code'] for problem in problems], [])

    def test_generic_route_group_with_mixed_traces_is_rejected(self):
        rows = [
            {'coverage_id': 'cov-mf01', 'group_id': 'routes', 'trace_ref': 't1'},
            {'coverage_id': 'cov-mf02', 'group_id': 'routes', 'trace_ref': 't2'},
        ]
        groups = [{
            'group_id': 'routes', 'member_coverage_ids': ['cov-mf01', 'cov-mf02'],
            'member_bindings': {'mf01': 'cov-mf01', 'mf02': 'cov-mf02'},
            'trace_ref': 't1',
        }]
        problems = checker('vuln_route_bypass')({'rows': rows, 'groups': groups})
        codes = {problem['code'] for problem in problems}
        self.assertIn('expert.route_method.generic_group', codes)
        self.assertIn('expert.route_method.group_trace', codes)
        self.assertIn('expert.route_method.group_binding', codes)

    def test_candidate_catalog_must_match_candidate_rows(self):
        row = {'coverage_id': 'cov-mf02', 'class_state': 'path_normalization',
               'result': 'candidate', 'trace_ref': 't1',
               'point_ids': ['relative-segment-scope-confusion']}
        point = {'point_id': 'relative-segment-scope-confusion',
                 'expert_class_state': 'path_normalization',
                 'route_bypass_method': self.method_point()}
        report = {'route_bypass_method_catalog': self.catalog(
            status='partial', method_family_count=1, candidate_method_count=0,
            unresolved_method_count=1,
            candidate_method_ids=['relative-segment-scope-confusion'],
            missing_evidence_gap_ids=['gap-mf01'])}
        problems = checker('vuln_route_bypass')({
            'rows': [row], 'points': {point['point_id']: point},
            'report': report, 'gaps': [{'gap_id': 'gap-mf01'}]})
        self.assertIn('expert.route_method.candidate_row_count',
                      [problem['code'] for problem in problems])

        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'baseline_key': 'route_method_surface',
               'baseline_identifier': 'route-access-dispatch-methods',
               'class_state': 'path_normalization', 'result': 'candidate',
               'trace_ref': 'trace-mf09',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization', 'trace_ref': 'trace-mf09',
                 'baselines': {'baseline_key': 'route_method_surface',
                               'identifier': 'route-access-dispatch-methods'},
                 'route_bypass_method': self.method_point()}
        report = {'route_bypass_method_catalog': self.catalog(status='partial',
                                                              missing_evidence_gap_ids=['gap1'])}
        snapshot = {'rows': [row], 'points': {point['point_id']: point},
                    'report': report, 'gaps': [{'gap_id': 'gap1'}]}
        problems = checker('vuln_route_bypass')(snapshot)
        self.assertIn('expert.route_candidate_baseline_type',
                      [problem['code'] for problem in problems])
        point['baselines'] = [{'baseline_key': 'route_method_surface',
                               'identifier': 'route-access-dispatch-methods'}]
        problems = checker('vuln_route_bypass')(snapshot)
        self.assertIn('expert.route_candidate_baseline_field',
                      [problem['code'] for problem in problems])
        point['baselines'] = [{'key': 'akana_8_4_29_attack_surface_inventory',
                               'identifier': 'route-access-dispatch-methods'}]
        problems = checker('vuln_route_bypass')(snapshot)
        self.assertIn('expert.route_candidate_baseline_mismatch',
                      [problem['code'] for problem in problems])

    def test_candidate_without_dispatch_evidence_is_rejected(self):
        row = {'coverage_id': 'path-view-relative-segment-mismatch',
               'baseline_key': 'route_method_surface',
               'baseline_identifier': 'route-access-dispatch-methods',
               'class_state': 'path_normalization', 'result': 'candidate',
               'trace_ref': 'trace-mf09',
               'point_ids': ['path-view-relative-segment-mismatch']}
        point = {'point_id': 'path-view-relative-segment-mismatch',
                 'expert_class_state': 'path_normalization', 'trace_ref': 'trace-mf09',
                 'baselines': [{'key': 'route_method_surface',
                                'identifier': 'route-access-dispatch-methods'}],
                 'route_bypass_method': self.method_point()}
        del point['route_bypass_method']['dispatch_plane_evidence_refs']
        report = {'route_bypass_method_catalog': self.catalog(status='partial',
                                                              missing_evidence_gap_ids=['gap1'])}
        problems = checker('vuln_route_bypass')({
            'rows': [row], 'points': {'path-view-relative-segment-mismatch': point},
            'report': report, 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_candidate_method_evidence',
                      [problem['code'] for problem in problems])

    def test_gate_exclusions_and_boundary_self_check_are_required(self):
        report = {'route_bypass_method_catalog': self.catalog(
            gate_applicability_exclusions=[], self_check={})}
        problems = checker('vuln_route_bypass')({'rows': [], 'report': report,
                                                 'gaps': [{'gap_id': 'gap1'}]})
        self.assertIn('expert.route_method.gate_exclusions', [problem['code'] for problem in problems])
        self.assertIn('expert.route_method.self_check_field', [problem['code'] for problem in problems])
