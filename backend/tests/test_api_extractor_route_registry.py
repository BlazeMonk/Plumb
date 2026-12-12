"""Regression checks for the language-agnostic api_extractor route registry."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'src/plumb/modules/knowledge/content/experts/api_extractor'
SCRIPT = ROOT/'scripts/route_registry_check.py'
INVENTORY_SCRIPT = ROOT/'scripts/route_source_inventory.py'

GOOD_CSV = '''interface_id,product_component,protocol,listen_or_entry_path,bind_scope,ingress_or_gateway,auth_boundary,evidence_ref,source_path,notes
demo-1,demo,http,/a,0.0.0.0:8181,direct,none,ev-1,src/routes.py,demo HTTP
demo-2,demo,ws,/ws,0.0.0.0:8181,direct,none,ev-2,src/ws.py,demo WebSocket
demo-3,demo,http,/local,127.0.0.1:9999,none,none,ev-3,src/local.py,local-only interface
'''

def _registry() -> dict:
    return {
        'schema': 'api-route-registry/v2',
        'runtimes': [{
            'runtime_id': 'runtime-demo',
            'framework_family': 'generic-web',
            'language': 'polyglot',
            'evidence_refs': ['ev-0'],
        }],
        'route_sources': [
            {'route_source_id': 'rs-http', 'runtime_id': 'runtime-demo',
             'source_ref': 'src/routes.py', 'route_kind': 'router', 'mechanism': 'decorator',
             'closure_status': 'expanded', 'parent_route_source_id': None,
             'emitted_interface_ids': ['demo-1']},
            {'route_source_id': 'rs-ws', 'runtime_id': 'runtime-demo',
             'source_ref': 'src/ws.py', 'route_kind': 'websocket', 'mechanism': 'dynamic_registration',
             'closure_status': 'expanded', 'parent_route_source_id': None,
             'emitted_interface_ids': ['demo-2']},
            {'route_source_id': 'rs-local', 'runtime_id': 'runtime-demo',
             'source_ref': 'src/local.py', 'route_kind': 'custom_dispatch', 'mechanism': 'local_only_listener',
             'closure_status': 'expanded', 'parent_route_source_id': 'rs-http',
             'emitted_interface_ids': ['demo-3']},
        ],
        'interfaces': [
            {'interface_id': 'demo-1', 'route_source_ids': ['rs-http'], 'transport': 'http',
             'application_protocol': 'http', 'bind_evidence_ref': 'ev-1'},
            {'interface_id': 'demo-2', 'route_source_ids': ['rs-ws'], 'transport': 'tcp',
             'application_protocol': 'ws', 'bind_evidence_ref': 'ev-2'},
            {'interface_id': 'demo-3', 'route_source_ids': ['rs-local'], 'transport': 'tcp',
             'application_protocol': 'http', 'bind_evidence_ref': 'ev-3'},
        ],
        'unresolved_nodes': [],
        'release': {
            'stage': 'interface_inventory_baseline',
            'delivery_state': 'complete',
            'coverage_state': 'complete',
            'allowed_uses': ['static_route_analysis'],
            'limitations': [],
            'gap_ids': [],
        },
        'summary': {
            'interface_count': 3,
            'protocol_counts': {'http': 2, 'ws': 1},
            'expanded_route_source_count': 3,
            'excluded_route_source_count': 0,
            'unresolved_route_source_count': 0,
            'duplicate_route_source_count': 0,
            'coverage_state': 'complete',
            'final_state': 'complete',
        },
    }


class RouteRegistryCheckTest(unittest.TestCase):
    def test_valid_multilanguage_route_registry_and_stats(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(_registry()), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\nAPI_EXTRACTOR_GAP_COUNT open=0\n',
                encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            payload = json.loads((base/'check.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['protocol_counts'], {'http': 2, 'ws': 1})
            self.assertEqual(payload['problems'], [])

    def test_protocol_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['interfaces'][1]['application_protocol'] = 'http'
            registry['summary']['protocol_counts'] = {'http': 3}
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=3 unresolved_route_count=0\nAPI_EXTRACTOR_GAP_COUNT open=0\n',
                encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('interface.protocol_mismatch', codes)
            self.assertIn('summary.protocol_counts', codes)

    def test_unresolved_route_prevents_complete(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            rows = GOOD_CSV.splitlines()
            (base/'network_interfaces.csv').write_text('\n'.join(rows[:2])+'\n', encoding='utf-8')
            registry = _registry()
            registry['route_sources'][1]['closure_status'] = 'unresolved'
            registry['route_sources'][1].pop('emitted_interface_ids')
            registry['route_sources'][1]['closure_reason'] = 'dynamic registration could not be expanded'
            registry['route_sources'][1]['unresolved_kind'] = 'unresolved_dispatch'
            registry['interfaces'].pop(1)
            registry['summary'] = {
                'interface_count': 1,
                'protocol_counts': {'http': 1},
                'expanded_route_source_count': 1,
                'excluded_route_source_count': 0,
                'unresolved_route_source_count': 1,
                'duplicate_route_source_count': 0,
                'coverage_state': 'partial',
                'final_state': 'complete',
            }
            registry['unresolved_nodes'] = [{
                'node_id': 'gap-ws',
                'route_source_id': 'rs-ws',
                'kind': 'unresolved_dispatch',
                'reason': 'dynamic registration could not be expanded',
                'impact': ['inventory_completeness'],
                'evidence_refs': ['ev-2'],
                'suggested_owner_capability': 'code_restoration',
                'requested_output': 'registration path and handler signature',
                'next_step': 'restore the referenced registration implementation',
                'status': 'open',
            }]
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=1 protocols=http=1 unresolved_route_count=1\nAPI_EXTRACTOR_GAP_COUNT open=1\n',
                encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('summary.complete_with_unresolved', codes)


    def _write_unresolved_case(self, base: Path, *, structured: bool=True) -> None:
        rows = GOOD_CSV.splitlines()
        (base/'network_interfaces.csv').write_text('\n'.join(rows[:2])+'\n', encoding='utf-8')
        registry = _registry()
        del registry['interfaces'][2]
        del registry['route_sources'][2]
        registry['route_sources'][1]['closure_status'] = 'unresolved'
        registry['route_sources'][1].pop('emitted_interface_ids')
        registry['route_sources'][1]['closure_reason'] = 'dynamic registration could not be expanded'
        registry['route_sources'][1]['unresolved_kind'] = 'unresolved_dispatch'
        registry['interfaces'].pop(1)
        registry['summary'] = {
            'interface_count': 1,
            'protocol_counts': {'http': 1},
            'expanded_route_source_count': 1,
            'excluded_route_source_count': 0,
            'unresolved_route_source_count': 1,
            'duplicate_route_source_count': 0,
            'coverage_state': 'partial',
            'final_state': 'partial',
        }
        node = {
            'node_id': 'gap-ws',
            'route_source_id': 'rs-ws',
            'kind': 'unresolved_dispatch',
            'reason': 'dynamic registration could not be expanded',
            'impact': ['inventory_completeness'],
            'evidence_refs': ['ev-2'],
            'suggested_owner_capability': 'code_restoration',
            'requested_output': 'registration path and handler signature',
            'next_step': 'restore the referenced registration implementation',
            'status': 'open',
        }
        registry['unresolved_nodes'] = [node]
        registry['release'] = {
            'stage': 'interface_inventory_baseline',
            'delivery_state': 'complete',
            'coverage_state': 'partial',
            'allowed_uses': ['static_route_analysis', 'surface_mapping'],
            'limitations': ['not_exhaustive', 'runtime_binding_incomplete'],
            'gap_ids': ['gap-ws'] if structured else [],
        }
        (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
        (base/'analysis_report.md').write_text(
            '# Demo\nAPI_EXTRACTOR_STATS interface_count=1 protocols=http=1 unresolved_route_count=1\nAPI_EXTRACTOR_GAP_COUNT open=1\n',
            encoding='utf-8')

    def test_structured_partial_coverage_can_be_stage_complete(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            self._write_unresolved_case(base)
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            payload = json.loads((base/'check.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['coverage_state'], 'partial')
            self.assertEqual(payload['unresolved_route_source_count'], 1)
            self.assertEqual(payload['problems'], [])

    def test_v1_legacy_registry_without_release_remains_checkable(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['schema'] = 'api-route-registry/v1'
            del registry['release']
            registry['summary'].pop('coverage_state', None)
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\n',
                encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload['problems'], [])


    def test_v1_registry_cannot_carry_the_v2_stage_release(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['schema'] = 'api-route-registry/v1'
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('registry.schema_mixing', codes)


    def _address_gap_registry(self):
        registry = _registry()
        registry['unresolved_nodes'] = [{
            'node_id': 'gap-address',
            'route_source_id': 'rs-http',
            'kind': 'address_unavailable',
            'reason': 'the runtime route is expanded but its published address is not present',
            'impact': ['dynamic_request_generation'],
            'evidence_refs': ['ev-1'],
            'suggested_owner_capability': 'surface_mapping',
            'requested_output': 'runtime address binding evidence',
            'next_step': 'map the known route onto the runtime address inventory',
            'status': 'open',
        }]
        registry['release']['gap_ids'] = ['gap-address']
        return registry


    def test_property_gap_can_remain_exhaustive_for_static_interface_coverage(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = self._address_gap_registry()
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\nAPI_EXTRACTOR_GAP_COUNT open=1\n',
                encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload['coverage_state'], 'complete')
            self.assertEqual(payload['problems'], [])


    def test_inventory_gap_cannot_be_hidden_on_an_expanded_route_source(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = self._address_gap_registry()
            registry['unresolved_nodes'][0]['impact'] = ['inventory_completeness']
            registry['unresolved_nodes'][0]['kind'] = 'unresolved_dispatch'
            registry['unresolved_nodes'][0]['requested_output'] = 'remaining handlers'
            registry['unresolved_nodes'][0]['next_step'] = 'restore the missing dispatcher'
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('unresolved_node.enumeration_repository', codes)


    def test_malformed_v2_gap_ids_report_an_error_not_a_crash(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['release']['gap_ids'] = [{}]
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('release.field', codes)


    def test_null_route_sources_is_a_reported_type_error(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['route_sources'] = None
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('registry.type', codes)


    def test_stage_baseline_cannot_hide_unstructured_gap(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            self._write_unresolved_case(base, structured=False)
            result = subprocess.run([
                sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'), str(base/'route_registry.json'),
                '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json'),
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('release.gaps', codes)
            self.assertIn('release.gap_reconciliation', codes)

    def test_invalid_v2_route_kind_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['route_sources'][0]['route_kind'] = 'http_listener'
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('route_source.kind', codes)

    def test_v2_requires_explicit_null_parent(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['route_sources'][0].pop('parent_route_source_id')
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('route_source.parent_explicit', codes)

    def test_v2_route_source_cannot_parent_itself(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['route_sources'][0]['parent_route_source_id'] = 'rs-http'
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('route_source.parent_self', codes)

    def test_v2_route_source_parent_cycle_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['route_sources'][0]['parent_route_source_id'] = 'rs-local'
            registry['route_sources'][2]['parent_route_source_id'] = 'rs-http'
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('route_source.parent_cycle', codes)

    def test_missing_gap_count_marker_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\n',
                encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--report', str(base/'analysis_report.md'),
                                     '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('report.gap_stats_missing', codes)

    def test_v1_report_without_gap_count_marker_stays_compatible(self):
        # The v1 regression above intentionally has no v2 marker and must pass
        # through the old stats checks unchanged.
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['schema'] = 'api-route-registry/v1'
            del registry['release']
            registry['summary'].pop('coverage_state', None)
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\n',
                encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--report', str(base/'analysis_report.md'),
                                     '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload['problems'], [])

    def test_missing_v2_report_is_a_structured_error(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--report', str(base/'missing-analysis.md'),
                                     '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('report.unreadable', codes)
            self.assertIn('report.gap_stats_missing', codes)

    def test_invalid_unresolved_nodes_type_is_reported_without_crashing(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            registry['unresolved_nodes'] = 1
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('registry.type', codes)

    def test_duplicate_gap_count_markers_are_invalid(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            registry = _registry()
            (base/'network_interfaces.csv').write_text(GOOD_CSV, encoding='utf-8')
            (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
            (base/'analysis_report.md').write_text(
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\n'
                'API_EXTRACTOR_GAP_COUNT open=0\nAPI_EXTRACTOR_GAP_COUNT open=0\n',
                encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
                                     str(base/'route_registry.json'), '--report', str(base/'analysis_report.md'),
                                     '--output', str(base/'check.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('report.gap_stats_missing', codes)

if __name__ == '__main__':
    unittest.main()


class RouteSourceInventoryTest(unittest.TestCase):
    @staticmethod
    def _scan(base: Path) -> dict:
        output = base/'route_source_candidates.json'
        result = subprocess.run(
            [sys.executable, str(INVENTORY_SCRIPT), str(base), '--output', str(output)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return json.loads(output.read_text(encoding='utf-8'))

    @staticmethod
    def _write_direct_material(base: Path, path: str = '/direct',
                              handler: str = 'demo.Handler') -> None:
        (base/'direct.xml').write_text(
            f'''<beans>
              <bean id="route" class="demo.RouteRegistration">
                <property name="pathSpec" value="{path}"/>
                <property name="handler"><bean class="{handler}"/></property>
              </bean>
            </beans>''', encoding='utf-8')

    def test_direct_xml_registration_is_preserved(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            self._write_direct_material(base)
            payload = self._scan(base)
            self.assertEqual(payload['schema'], 'api-route-source-inventory/v1')
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/direct')
            self.assertEqual(candidate['resolution_state'], 'resolved')
            self.assertEqual(candidate['handler_reference'], 'demo.Handler')
            self.assertEqual(candidate['registrar_symbol'], 'demo.RouteRegistration')
            self.assertTrue(candidate['source_ref'])

    def test_cross_file_bean_reference_is_resolved_without_dropping_it(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            (base/'handler.xml').write_text(
                '<beans><bean id="handler" class="demo.Handler"/></beans>', encoding='utf-8')
            (base/'route.xml').write_text(
                '''<beans>
                   <bean id="route" class="demo.RouteRegistration">
                     <property name="path" value="/x"/>
                     <property name="handler" ref="handler"/>
                   </bean>
                 </beans>''', encoding='utf-8')
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/x')
            self.assertEqual(candidate['handler_reference'], 'demo.Handler')
            self.assertEqual(candidate['handler_source_ref'], 'handler.xml')
            self.assertEqual(candidate['resolution_state'], 'resolved')

    def test_placeholder_path_expressions_are_preserved(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            self._write_direct_material(base, path='${route.prefix}/direct')
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '${route.prefix}/direct')
            self.assertEqual(candidate['resolution_state'], 'resolved')

    def test_nested_tar_archive_member_is_inventoried(self):
        import io
        import tarfile
        import zipfile
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            bundle = io.BytesIO()
            with zipfile.ZipFile(bundle, 'w') as archive:
                archive.writestr(
                    'routes.xml',
                    """<beans>
                      <bean id="route" class="demo.RouteRegistration">
                        <property name="pathSpec" value="/nested"/>
                        <property name="handler"><bean class="demo.Handler"/></property>
                      </bean>
                    </beans>""",
                )
            with tarfile.open(base/'product.tar.gz', 'w:gz') as archive:
                info = tarfile.TarInfo('bundle.jar')
                info.size = len(bundle.getvalue())
                archive.addfile(info, io.BytesIO(bundle.getvalue()))
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/nested')
            self.assertTrue('product.tar.gz#bundle.jar#routes.xml' in candidate['source_ref'])
            self.assertEqual(candidate['resolution_state'], 'resolved')

    def test_framework_neutral_route_element_is_inventoried(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            (base/'routes.xml').write_text(
                """<configuration>
                  <entry path="/demo-x" controller="framework.Handler"/>
                </configuration>""",
                encoding='utf-8',
            )
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/demo-x')
            self.assertEqual(candidate['discovery_rule_id'],
                             'xml.generic.route_element')
            self.assertEqual(candidate['handler_reference'], 'framework.Handler')
            self.assertEqual(candidate['resolution_state'], 'resolved')

    def test_unresolvable_handler_stays_an_explicit_candidate_not_a_silent_drop(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            (base/'unresolved.xml').write_text(
                '''<beans>
                   <bean id="route" class="demo.RouteRegistration">
                     <property name="path" value="/unresolved"/>
                     <property name="handler" ref="missing"/>
                   </bean>
                 </beans>''', encoding='utf-8')
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/unresolved')
            self.assertEqual(candidate['resolution_state'], 'unresolved_handler')
            self.assertEqual(candidate['handler_reference'], None)

    def test_archive_xml_member_is_inventoried(self):
        import zipfile
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            with zipfile.ZipFile(base/'bundle.jar', 'w') as archive:
                archive.writestr(
                    'META-INF/spring/routes.xml',
                    """<beans>
                      <bean id="route" class="demo.RouteRegistration">
                        <property name="pathSpec" value="/archive"/>
                        <property name="handler"><bean class="demo.Handler"/></property>
                      </bean>
                    </beans>""",
                )
            payload = self._scan(base)
            candidate = next(item for item in payload['candidates']
                             if item['path_expression'] == '/archive')
            self.assertEqual(candidate['resolution_state'], 'resolved')
            self.assertTrue(candidate['source_ref'].startswith('bundle.jar#META-INF/spring/routes.xml'))
            self.assertEqual(
                payload['input_snapshot_ref']['scanned_zip_archive_count'], 1,
            )

    def test_non_xml_material_creates_scanner_gap(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            self._write_direct_material(base)
            (base/'routes.py').write_text('@app.route("/x")\n', encoding='utf-8')
            payload = self._scan(base)
            gap = next(item for item in payload['scan_gaps']
                       if item['gap_id'] == 'adapter.xml_and_archive_only')
            self.assertEqual(gap['impact'], 'inventory_completeness')
            self.assertEqual(gap['affected_file_count'], 1)

    def test_actual_material_registration_pattern_is_detected(self):
        with tempfile.TemporaryDirectory() as raw:
            fixture = Path(raw)
            (fixture / 'routes.xml').write_text(
                '''<beans>
                  <bean id="scriptTestRoute" class="demo.RouteRegistration">
                    <property name="context" value="${pmcontext.path}"/>
                    <property name="pathSpec" value="/ext/scriptTestServ"/>
                    <property name="handler">
                      <bean class="com.soa.console.controller.script.ScriptTestServlet"/>
                    </property>
                  </bean>
                </beans>''',
                encoding='utf-8',
            )
            payload = self._scan(fixture)
            candidate = next(item for item in payload['candidates']
                             if item.get('path_expression') == '/ext/scriptTestServ')
            self.assertEqual(candidate['resolution_state'], 'resolved')
            self.assertEqual(candidate['handler_reference'], 'com.soa.console.controller.script.ScriptTestServlet')
            self.assertEqual(candidate['context_expression'], '${pmcontext.path}')


class CandidateDispositionGateTest(unittest.TestCase):
    def _candidate_material(self, base: Path) -> dict:
        base.mkdir(parents=True, exist_ok=True)
        (base/'direct.xml').write_text(
            '''<beans>
               <bean id="route" class="demo.RouteRegistration">
                 <property name="pathSpec" value="/direct"/>
                 <property name="handler"><bean class="demo.Handler"/></property>
               </bean>
             </beans>''', encoding='utf-8')
        output = base/'candidates.json'
        result = subprocess.run(
            [sys.executable, str(INVENTORY_SCRIPT), str(base), '--output', str(output)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(len(payload['candidates']), 1)
        return payload

    def _write_checker_inputs(self, base: Path, registry: dict, candidates: dict,
                              report: str | None = None, csv_text: str | None = None) -> None:
        (base/'network_interfaces.csv').write_text(csv_text or GOOD_CSV, encoding='utf-8')
        (base/'route_registry.json').write_text(json.dumps(registry), encoding='utf-8')
        (base/'candidates.json').write_text(json.dumps(candidates), encoding='utf-8')
        (base/'analysis_report.md').write_text(
            report or
            '# Demo\nAPI_EXTRACTOR_STATS interface_count=3 protocols=http=2,ws=1 unresolved_route_count=0\n'
            'API_EXTRACTOR_GAP_COUNT open=0\n', encoding='utf-8')

    def _run_checker(self, base: Path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(base/'network_interfaces.csv'),
             str(base/'route_registry.json'), '--candidates', str(base/'candidates.json'),
             '--report', str(base/'analysis_report.md'), '--output', str(base/'check.json')],
            capture_output=True, text=True,
        )

    def test_undispositioned_candidate_fails_the_gate(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            candidates = self._candidate_material(base)
            self._write_checker_inputs(base, _registry(), candidates)
            result = self._run_checker(base)
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            codes = {item['code'] for item in payload['problems']}
            self.assertIn('candidate_disposition.count', codes)

    def test_expanded_candidate_passes_when_it_binds_to_an_expanded_route_source(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            candidates = self._candidate_material(base)
            candidates['dispositions'] = [{
                'candidate_id': candidates['candidates'][0]['candidate_id'],
                'disposition': 'expanded',
                'route_source_ids': ['rs-http'],
                'evidence_refs': ['ev-candidate'],
                'reason': 'expanded into the emitted HTTP route source',
            }]
            self._write_checker_inputs(base, _registry(), candidates)
            result = self._run_checker(base)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads((base/'check.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['candidate_reconciliation']['expanded_candidate_count'], 1)
            self.assertEqual(payload['problems'], [])

    def test_excluded_candidate_needs_reason_and_evidence(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            candidates = self._candidate_material(base)
            candidates['dispositions'] = [{
                'candidate_id': candidates['candidates'][0]['candidate_id'],
                'disposition': 'excluded',
                'route_source_ids': [],
                'evidence_refs': ['ev-candidate-excluded'],
                'reason': 'configuration is not installed in this deployment material',
            }]
            self._write_checker_inputs(base, _registry(), candidates)
            result = self._run_checker(base)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unresolved_candidate_must_attach_to_registry_gap(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            candidates = self._candidate_material(base)
            registry = _registry()
            registry['route_sources'][1]['closure_status'] = 'unresolved'
            registry['route_sources'][1].pop('emitted_interface_ids')
            registry['route_sources'][1]['closure_reason'] = 'handler could not be expanded'
            registry['route_sources'][1]['unresolved_kind'] = 'unresolved_handler'
            registry['interfaces'].pop(1)
            registry['summary'] = {
                'interface_count': 2,
                'protocol_counts': {'http': 2},
                'expanded_route_source_count': 2,
                'excluded_route_source_count': 0,
                'unresolved_route_source_count': 1,
                'duplicate_route_source_count': 0,
                'coverage_state': 'partial',
                'final_state': 'partial',
            }
            registry['unresolved_nodes'] = [{
                'node_id': 'gap-candidate',
                'route_source_id': 'rs-ws',
                'kind': 'unresolved_handler',
                'reason': 'handler could not be expanded',
                'impact': ['inventory_completeness'],
                'evidence_refs': ['ev-ws'],
                'suggested_owner_capability': 'api_extraction',
                'requested_output': 'registration semantics or handler',
                'next_step': 'resolve the candidate handler',
                'status': 'open',
            }]
            registry['release'] = {
                'stage': 'interface_inventory_baseline',
                'delivery_state': 'complete',
                'coverage_state': 'partial',
                'allowed_uses': ['static_route_analysis'],
                'limitations': ['not_exhaustive'],
                'gap_ids': ['gap-candidate'],
            }
            candidates['dispositions'] = [{
                'candidate_id': candidates['candidates'][0]['candidate_id'],
                'disposition': 'unresolved',
                'route_source_ids': ['rs-ws'],
                'gap_ids': ['gap-candidate'],
                'evidence_refs': ['ev-candidate-unresolved'],
                'reason': 'handler semantics require expert inspection',
            }]
            csv_lines = GOOD_CSV.splitlines()
            csv_text = '\n'.join(csv_lines[:1] + [line for line in csv_lines[1:] if not line.startswith('demo-2,')]) + '\n'
            report = (
                '# Demo\nAPI_EXTRACTOR_STATS interface_count=2 protocols=http=2 unresolved_route_count=1\n'
                'API_EXTRACTOR_GAP_COUNT open=1\n'
            )
            self._write_checker_inputs(base, registry, candidates, report, csv_text)
            result = self._run_checker(base)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads((base/'check.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['candidate_reconciliation']['unresolved_candidate_count'], 1)
            self.assertEqual(payload['problems'], [])
