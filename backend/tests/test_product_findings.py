import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from plumb.kernel import statuses
from plumb.contracts.io_registry import PortType
from plumb.kernel.port_bus import publish_packet
from plumb.kernel.product_findings import publish_product_findings
from plumb.kernel.product_final_output import _finding_id, publish_final_product_outputs
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def _csv(columns, rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


class ProductFindingsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / 'workspace'
        self.evidence = EvidenceStore(self.root / 'evidence')
        self.store = KernelStore(Repository(self.root / 'plumb.db'))
        task = Task('task-1', 'product-a', 'find unauth RCE', 'authorized',
                    'simulation', read_roots=(), status=statuses.COMPLETED)
        self.store.create_task(task)
        self.store.append_event('evt-version', {
            'task_id': 'task-1', 'kind': 'artifact_import', 'simulation': True,
            'artifacts': ({'version': '2025.1.2'},),
        })
        self.fixture_delivery('wo-chain', 'chain_analyst', self.chain_artifacts(), 'del-11')
        chain_inputs = tuple(
            reference for chain in ('chain-a', 'chain-b') for reference in
            (f'{chain}-artifact-0', f'{chain}-artifact-1'))
        self.fixture_delivery(
            'wo-poc', 'poc_author', self.poc_artifacts(), 'del-12',
            depends_on=('wo-chain',), inputs=chain_inputs)
        self.fixture_delivery(
            'wo-report', 'report_writer', self.report_artifacts(), 'del-13',
            depends_on=('wo-poc',), inputs=tuple(
                reference for index in range(1, 4) for reference in
                (f'poc-script-{index}', f'poc-repro-{index}', f'poc-evidence-{index}',
                 'report-json')))

    def fixture_delivery(self, work_order_id, expert_id, artifacts, delivery_id, depends_on=(), inputs=()):
        self.store.create_work_order(WorkOrder(
            work_order_id, 'task-1', 'accepted work', ('complete',), expert_id,
            operation='research', status=statuses.COMPLETED,
            inputs=inputs, depends_on=depends_on, material_dependencies=(
                {'work_order_id': identifier, 'artifact_paths': ()} for identifier in depends_on),
        ))
        self.store.append_delivery(delivery_id, {
            'delivery_id': delivery_id, 'work_order_id': work_order_id, 'task_id': 'task-1',
            'session_id': 'sess-' + delivery_id, 'attempt': 0, 'disposition': 'accepted',
            'reason': 'accepted', 'output': {'open_items': []}, 'artifacts': artifacts,
        })

    def chain_artifacts(self, chains=(('chain-a', 'poc-a'), ('chain-b', 'poc-b'))):
        columns = ('chain_id', 'family_id', 'auth_mode', 'chain_status',
                  'entry_point', 'final_effect')
        rows = []
        artifacts = [
            {'relative_path': 'chain_index.csv', 'artifact_ref': 'chain-index'},
            {'relative_path': 'attack_chain_report.md', 'artifact_ref': 'chain-report'},
        ]
        # The report map enables the public PoC row to have a matching report even for auth PoCs.
        for chain_id, poc_id in chains:
            rows.append({
                'chain_id': chain_id, 'family_id': 'rce', 'auth_mode': 'unauth_rce',
                'chain_status': 'complete', 'entry_point': f'/{chain_id}',
                'final_effect': 'remote_code_execution',
            })
            paths = [f'families/rce/{chain_id}/chain.md', f'families/rce/{chain_id}/chain.json']
            for index, relative in enumerate(paths):
                reference = f'{chain_id}-artifact-{index}'
                artifacts.append({'relative_path': relative, 'artifact_ref': reference})
                if relative.endswith('.md'):
                    body = f'# Chain {chain_id}\n'.encode()
                else:
                    body = json.dumps({'chain_id': chain_id}).encode()
                self.evidence.put('task-1', reference, body, kind='staged_artifact')
        self.evidence.put('task-1', 'chain-report', b'# Chains\n', kind='staged_artifact')
        self.evidence.put('task-1', 'chain-index', _csv(columns, rows), kind='staged_artifact')
        return artifacts

    def poc_artifacts(self, public=('poc-a', 'poc-b')):
        columns = ('poc_id', 'auth_mode', 'chain_id', 'status', 'stability_result',
                   'script_path', 'script_sha256')
        rows = []
        artifacts = [
            {'relative_path': 'poc_index.csv', 'artifact_ref': 'poc-index'},
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'poc-report'},
        ]
        all_pocs = [('poc-a', 'chain-a', 'unauth_rce'),
                    ('poc-b', 'chain-b', 'unauth_rce'),
                    ('poc-auth', 'chain-auth', 'auth_rce')]
        for index, (poc_id, chain_id, auth_mode) in enumerate(all_pocs, 1):
            relative = f'poc/{auth_mode}/{chain_id}/poc.py'
            script_ref = f'poc-script-{index}'
            evidence_ref = f'poc-evidence-{index}'
            script = f'print({chain_id!r})\n'.encode()
            digest = hashlib.sha256(script).hexdigest()
            rows.append({
                'poc_id': poc_id, 'auth_mode': auth_mode, 'chain_id': chain_id,
                'status': 'stable_artifact' if poc_id in public else 'candidate',
                'stability_result': '3_of_3' if poc_id in public else '0_of_3',
                'script_path': relative, 'script_sha256': digest,
            })
            replays = []
            for run in range(1, 4):
                run_id = f'{poc_id}-run-{run}'
                receipt_ref = f'{poc_id}-receipt-{run}'
                replays.append({
                    'run_id': run_id, 'chain_id': chain_id, 'poc_sha256': digest,
                    'success': True, 'environment_fingerprint': f'lab-{index}',
                    'server_evidence_ref': receipt_ref,
                })
                self.evidence.put('task-1', receipt_ref, json.dumps({
                    'run_id': run_id, 'chain_id': chain_id, 'poc_sha256': digest,
                    'success': True, 'environment_fingerprint': f'lab-{index}',
                    'command_output': f'uid={index}-run-{run}',
                }).encode(), kind='staged_artifact')
            receipt = {
                'poc_id': poc_id, 'chain_id': chain_id, 'auth_mode': auth_mode,
                'poc_sha256': digest, 'stability_result': '3_of_3',
                'successful_replays': replays,
            }
            self.evidence.put('task-1', script_ref, script, kind='staged_artifact')
            self.evidence.put('task-1', evidence_ref, json.dumps(receipt).encode(),
                             kind='staged_artifact')
            parent = Path(relative).parent
            artifacts.extend([
                {'relative_path': relative, 'artifact_ref': script_ref},
                {'relative_path': str(parent / 'repro.md'), 'artifact_ref': f'poc-repro-{index}'},
                {'relative_path': str(parent / 'evidence.json'), 'artifact_ref': evidence_ref},
            ])
            self.evidence.put('task-1', f'poc-repro-{index}', b'run\n', kind='staged_artifact')
        self.evidence.put('task-1', 'poc-index', _csv(columns, rows), kind='staged_artifact')
        self.evidence.put('task-1', 'poc-report', b'# PoC report\n', kind='staged_artifact')
        return artifacts

    def report_artifacts(self, public=('poc-a', 'poc-b')):
        findings = []
        artifacts = [
            {'relative_path': 'analysis_report.md', 'artifact_ref': 'report-overall'},
            {'relative_path': 'report.json', 'artifact_ref': 'report-json'},
            {'relative_path': 'coverage_limits.csv', 'artifact_ref': 'report-limits'},
        ]
        for index, (poc_id, chain_id, auth_mode) in enumerate((
            ('poc-a', 'chain-a', 'unauth_rce'),
            ('poc-b', 'chain-b', 'unauth_rce'),
            ('poc-auth', 'chain-auth', 'auth_rce'),
        ), 1):
            relative = f'reports/{auth_mode}/{chain_id}/{poc_id}/analysis_report.md'
            reference = f'report-file-{index}'
            findings.append({
                'poc_id': poc_id, 'chain_id': chain_id, 'auth_mode': auth_mode,
                'report_path': relative,
            })
            artifacts.append({'relative_path': relative, 'artifact_ref': reference})
            self.evidence.put('task-1', reference, f'# Final {poc_id}\n'.encode(),
                              kind='staged_artifact')
        for name, reference, body in (
            ('analysis_report.md', 'report-overall', b'# Overall report\n'),
            ('coverage_limits.csv', 'report-limits', b'scope_id\nscope-a\n'),
        ):
            self.evidence.put('task-1', reference, body, kind='staged_artifact')
        self.evidence.put('task-1', 'report-json', json.dumps({
            'target': {'product_id': 'product-a'}, 'sections': (), 'claims': (),
            'open_items': (), 'stop_reasons': (), 'coverage_refs': (),
            'findings': findings,
        }).encode(), kind='staged_artifact')
        return artifacts

    def publish(self):
        return publish_product_findings(store=self.store, evidence=self.evidence, task_id='task-1')

    def test_current_report_packet_excludes_history_but_keeps_its_own_identity_gate(self):
        wrong = {'findings': [{'poc_id': 'old-poc', 'chain_id': 'chain-a', 'auth_mode': 'unauth_rce'}]}
        for index in (1, 2, 3):
            reference = f'old-report-{index}'
            artifacts = [{'relative_path': 'report.json', 'artifact_ref': reference}]
            self.evidence.put('task-1', reference, json.dumps(wrong).encode(), kind='staged_artifact')
            self.fixture_delivery(f'wo-old-{index}', 'report_writer', artifacts, f'del-{20 + index}')
            if index < 3:
                publish_packet(self.store, task_id='task-1', port_type=PortType.PRODUCT_REPORT_BUNDLE,
                               producer_expert_id='report_writer', work_order_id=f'wo-old-{index}',
                               delivery_id=f'del-{20 + index}', artifacts=artifacts)
        current = self.store.list_deliveries_for_work_order('wo-report')[-1]
        publish_packet(self.store, task_id='task-1', port_type=PortType.PRODUCT_REPORT_BUNDLE,
                       producer_expert_id='report_writer', work_order_id='wo-report',
                       delivery_id='del-13', artifacts=current['artifacts'])
        self.assertEqual(self.publish()['finding_count'], 2)

        # A new current report with the wrong identity must not fall back to the old correct report.
        artifacts = [{'relative_path': 'report.json', 'artifact_ref': 'old-report-1'}]
        self.fixture_delivery('wo-current-wrong', 'report_writer', artifacts, 'del-24')
        publish_packet(self.store, task_id='task-1', port_type=PortType.PRODUCT_REPORT_BUNDLE,
                       producer_expert_id='report_writer', work_order_id='wo-current-wrong',
                       delivery_id='del-24', artifacts=artifacts)
        result = self.publish()
        self.assertEqual(result['finding_count'], 0)
        self.assertTrue(any('no unique accepted final report mapping' in row['reason']
                            for row in result['unpublished_rows']))

    def test_every_accepted_unauth_rce_receives_an_independent_immutable_package(self):
        result = self.publish()
        self.assertEqual(result['finding_count'], 2)
        self.assertEqual([row['chain_id'] for row in result['findings']], ['chain-a', 'chain-b'])
        directories = [Path(row['directory_path']) for row in result['findings']]
        self.assertNotEqual(*directories)
        for directory, finding in zip(directories, result['findings']):
            for relative in (
                'poc.py', 'repro.md', 'evidence.json', 'analysis_report.md',
                'chain.json', 'manifest.json', 'final_analysis_report.md', 'report.json',
            ):
                self.assertTrue((directory / relative).is_file(), relative)
            manifest = json.loads((directory / 'manifest.json').read_text())
            self.assertEqual(manifest['poc_id'], finding['poc_id'])
            self.assertEqual(manifest['category'], 'unauthenticated_remote_code_execution')

        first = directories[0]
        before = {path.name: path.read_bytes() for path in first.iterdir()}
        self.assertEqual(self.publish(), result)
        after = {path.name: path.read_bytes() for path in first.iterdir()}
        self.assertEqual(before, after)

    def test_final_output_contains_only_poc_and_final_report(self):
        internal = self.publish()
        output_root = self.root / 'host-output'
        result = publish_final_product_outputs(
            store=self.store, task_id='task-1', output_root=output_root)
        self.assertEqual(result['product_version'], '2025.1.2')
        self.assertEqual(result['finding_count'], 2)
        self.assertEqual({row['finding_id'] for row in result['findings']}, {
            _finding_id('chain-a', 'poc-a'), _finding_id('chain-b', 'poc-b')})
        for internal_finding, public_row in zip(internal['findings'], result['findings']):
            directory = Path(public_row['directory_path'])
            self.assertEqual(
                set(path.name for path in directory.iterdir()), {'poc.py', 'analysis.md'})
            self.assertEqual(directory.name, public_row['finding_id'])
            self.assertEqual(
                (directory / 'poc.py').read_bytes(),
                (Path(internal_finding['directory_path']) / 'poc.py').read_bytes())
            self.assertEqual(
                (directory / 'analysis.md').read_bytes(),
                (Path(internal_finding['directory_path']) / 'final_analysis_report.md').read_bytes())
            self.assertFalse((directory / 'evidence.json').exists())
            self.assertFalse((directory / 'manifest.json').exists())
        before = {path: path.read_bytes() for row in result['findings']
                  for path in Path(row['directory_path']).iterdir()}
        second = publish_final_product_outputs(
            store=self.store, task_id='task-1', output_root=output_root)
        self.assertEqual(second, result)
        after = {path: path.read_bytes() for row in result['findings']
                 for path in Path(row['directory_path']).iterdir()}
        self.assertEqual(before, after)

    def test_conflicting_final_output_is_never_overwritten(self):
        self.publish()
        output_root = self.root / 'host-output-conflict'
        result = publish_final_product_outputs(
            store=self.store, task_id='task-1', output_root=output_root)
        destination = Path(result['findings'][0]['directory_path'])
        (destination / 'analysis.md').write_bytes(b'tampered\n')
        with self.assertRaisesRegex(Exception, 'different bytes'):
            publish_final_product_outputs(
                store=self.store, task_id='task-1', output_root=output_root)
        self.assertEqual((destination / 'analysis.md').read_bytes(), b'tampered\n')

    def test_finding_id_resolves_separator_collisions_and_stays_bounded(self):
        first = _finding_id('a__b', 'c')
        second = _finding_id('a', 'b__c')
        self.assertNotEqual(first, second)
        long_id = 'x' * 200
        self.assertLessEqual(len(_finding_id(long_id, long_id)), 255)

    def test_existing_parent_symlink_cannot_satisfy_final_output(self):
        self.publish()
        output_root = self.root / 'host-output-parent-link'
        outside = self.root / 'outside-final-output'
        outside.mkdir()
        output_root.mkdir()
        (output_root / 'product-a').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(Exception, 'symbolic link'):
            publish_final_product_outputs(
                store=self.store, task_id='task-1', output_root=output_root)
        self.assertEqual(list(outside.rglob('poc.py')), [])

    def test_existing_output_file_symlink_is_rejected(self):
        self.publish()
        output_root = self.root / 'host-output-file-link'
        result = publish_final_product_outputs(
            store=self.store, task_id='task-1', output_root=output_root)
        destination = Path(result['findings'][0]['directory_path'])
        report = (destination / 'analysis.md').read_bytes()
        target = destination.parent / 'analysis-target.md'
        target.write_bytes(report)
        (destination / 'analysis.md').unlink()
        (destination / 'analysis.md').symlink_to(target)
        with self.assertRaisesRegex(Exception, 'regular file'):
            publish_final_product_outputs(
                store=self.store, task_id='task-1', output_root=output_root)
        self.assertTrue((destination / 'analysis.md').is_symlink())


    def test_unvalidated_task_writes_no_final_output_product_directory(self):
        output_root = self.root / 'host-output-empty'
        empty_store = KernelStore(Repository(Path(tempfile.mkdtemp()) / 'plumb.db'))
        empty_store.create_task(Task('task-empty', 'product-empty', 'empty', 'authorized',
                                     'simulation', read_roots=(), status=statuses.COMPLETED))
        result = publish_final_product_outputs(
            store=empty_store, task_id='task-empty', output_root=output_root)
        self.assertEqual(result['finding_count'], 0)
        self.assertFalse(output_root.exists())


    def test_three_run_ids_cannot_reuse_one_server_evidence_receipt(self):
        from plumb.kernel.product_findings import _validate_replay_evidence

        fingerprint = 'lab-a'
        self.evidence.put('task-1', 'shared-receipt', json.dumps({
            'run_id': 'run-1', 'chain_id': 'chain-a', 'poc_sha256': 'a' * 64,
            'success': True, 'environment_fingerprint': fingerprint,
            'command_output': 'uid',
        }).encode(), kind='staged_artifact')
        payload = json.dumps({
            'poc_id': 'poc-a', 'chain_id': 'chain-a', 'auth_mode': 'unauth_rce',
            'poc_sha256': 'a' * 64, 'stability_result': '3_of_3',
            'successful_replays': [
                {'run_id': f'run-{index}', 'chain_id': 'chain-a',
                 'poc_sha256': 'a' * 64, 'success': True,
                 'environment_fingerprint': fingerprint,
                 'server_evidence_ref': 'shared-receipt'} for index in range(1, 4)
            ],
        }).encode()
        issue = _validate_replay_evidence(
            self.evidence, 'task-1', payload, poc_id='poc-a',
            chain_id='chain-a', script_sha256='a' * 64)
        self.assertIn('receipt is missing or duplicated', issue)

    def test_symlinked_deliverables_root_writes_nothing_outside_sessions_root(self):
        import shutil as cleanup_module
        outside = self.root / 'outside-symlink'
        outside.mkdir()
        root = self.store.sessions_root
        root.mkdir(parents=True, exist_ok=True)
        try:
            (root / 'deliverables').symlink_to(outside, target_is_directory=True)
            with self.assertRaises(Exception):
                self.publish()
            self.assertEqual(list(outside.rglob('manifest.json')), [])
        finally:
            cleanup_module.rmtree(self.root, ignore_errors=True)

    def test_negative_effect_labels_do_not_pass_the_rce_gate(self):
        from plumb.kernel.product_findings import _is_remote_code_execution

        self.assertTrue(_is_remote_code_execution('remote_code_execution'))
        self.assertTrue(_is_remote_code_execution('Unauth RCE'))
        self.assertFalse(_is_remote_code_execution('not_rce'))
        self.assertFalse(_is_remote_code_execution('unverified_rce'))
        self.assertFalse(_is_remote_code_execution('not_remote_code_execution'))
        self.assertFalse(_is_remote_code_execution('information disclosure'))

    def test_missing_report_binding_prevents_publication_but_writes_honest_index(self):
        empty_store = KernelStore(Repository(Path(tempfile.mkdtemp()) / 'plumb.db'))
        empty_store.create_task(Task('task-empty', 'product-empty', 'empty', 'authorized',
                                     'simulation', read_roots=(), status=statuses.COMPLETED))
        result = publish_product_findings(store=empty_store, evidence=self.evidence,
                                          task_id='task-empty')
        self.assertEqual(result['finding_count'], 0)
        index_path = (empty_store.sessions_root / 'deliverables' / 'product-empty'
                      / 'task-empty' / 'index.json')
        self.assertTrue(index_path.is_file())
        self.assertEqual(json.loads(index_path.read_text())['finding_count'], 0)

    def test_auth_rce_and_incomplete_rows_do_not_enter_the_unauth_deliverables(self):
        result = self.publish()
        self.assertEqual(result['finding_count'], 2)
        rows = {row['poc_id']: row['reason'] for row in result['unpublished_rows']}
        self.assertNotIn('poc-a', rows)
        self.assertNotIn('poc-b', rows)
        self.assertEqual(rows['poc-auth'], 'not an unauthenticated RCE PoC')
        self.assertEqual([row['auth_mode'] for row in result['findings']],
                         ['unauth_rce', 'unauth_rce'])


if __name__ == '__main__':
    unittest.main()
