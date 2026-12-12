"""Unit tests for Sprint 2 Track 2C: `~/.plumb/0day/` exporter, B-class blind-replay gate,
streaming `port_publication` hook, post-hoc retraction, and CLI summary/report display.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plumb.cli.research_summary import summary_lines
from plumb.cli.terminal_render import conversation_reply, report_text, status_text
from plumb.contracts.io_registry import CHAIN_INDEX_COLUMNS, PortType
from plumb.kernel import statuses
from plumb.kernel.ids import IdSequencer
from plumb.kernel.port_bus import PACKET_PROVISIONAL, publish_packet
from plumb.kernel.port_publication import (
    promote_provisional_packets,
    publish_delivery_ports_and_ledger,
)
from plumb.kernel.records import Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.kernel.vuln_ledger import (
    STATE_DYNAMIC_EXISTS,
    STATE_INDEPENDENTLY_CONFIRMED,
    STATE_REFUTED,
    VulnLedgerReducer,
)
from plumb.kernel.zero_day_exporter import (
    ZERO_DAY_EXPORTED_EVENT,
    ZERO_DAY_RETRACTED_EVENT,
    ZeroDayExportError,
    export_zero_day_outputs,
    read_zero_day_outputs,
    zero_day_output_root,
)
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


def _csv_bytes(columns: tuple[str, ...], rows: list[dict]) -> bytes:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode('utf-8')


VALIDATOR_COLUMNS = (
    'result_id',
    'target_ref',
    'lab_instance_ref',
    'point_id',
    'trigger_result',
    'replay_count',
    'evidence_ref',
    'control_ref',
    'runlog_ref',
    'status',
    'followup',
    'notes',
)


class Sprint2ZeroDayExporterTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix='plumb_0day_test_'))
        self.evidence = EvidenceStore(self.tmp_dir / 'evidence')
        self.store = KernelStore(Repository(self.tmp_dir / 'plumb.db'))
        self.ids = IdSequencer()
        self.zero_day_root = self.tmp_dir / 'custom_0day'

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _put_artifact(self, task_id: str, ref: str, rel_path: str, payload: bytes | str) -> dict:
        raw = payload if isinstance(payload, bytes) else payload.encode('utf-8')
        self.evidence.put(task_id, ref, raw, kind='staged_artifact')
        return {
            'relative_path': rel_path,
            'artifact_ref': ref,
            'sha256': hashlib.sha256(raw).hexdigest(),
            'bytes': len(raw),
        }

    def _seed_task(
        self,
        task_id: str = 'task-1',
        product_id: str = 'acme-gateway',
        mode: str = 'authorized',
        version: str | None = '3.4.1',
    ) -> Task:
        task = Task(
            task_id=task_id,
            product_id=product_id,
            goal='discover unauthenticated RCE',
            scope='authorized lab target',
            mode=mode,
            read_roots=(),
            status=statuses.RUNNING,
        )
        self.store.create_task(task)
        if version is not None:
            self.store.append_event(self.ids.mint('evt'), {
                'task_id': task_id,
                'kind': 'artifact_import',
                'simulation': True,
                'artifacts': ({'version': version, 'name': product_id},),
            })
        return task

    def _seed_unauth_rce_pipeline(
        self,
        *,
        task_id: str = 'task-1',
        product_id: str = 'acme-gateway',
        chain_id: str = 'chain-spel-1',
        poc_id: str = 'poc-spel-1',
        point_id: str = 'spel_eval_1',
        title: str = 'Unauthenticated SpEL Expression RCE in Gateway Filter',
        include_auth_rce_noise: bool = False,
        report_order_status: str = statuses.COMPLETED,
    ) -> dict:
        # 1. Seed dynamic vuln in ledger
        VulnLedgerReducer.record_dynamic_verdict(
            self.store,
            task_id=task_id,
            product_id=product_id,
            source_expert_id='vuln_code_exec',
            point_id=point_id,
            verdict='exists',
            delivery_id='del-dyn-1',
            marker='RCE_CANARY_9912',
            target_ref='http://127.0.0.1:8080',
            environment_instance_id='lab-clean-1',
            evidence_refs=('obs-dyn-1',),
        )

        # 2. chain_analyst
        chain_rows = [{
            'chain_id': chain_id,
            'family_id': 'rce',
            'secondary_families': '',
            'auth_mode': 'unauth_rce',
            'chain_status': 'complete',
            'entry_point': '/api/v1/filter',
            'prerequisites': 'none',
            'materials_collected': '[]',
            'material_usages': '[]',
            'final_effect': 'remote_code_execution',
            'owner_experts': 'vuln_code_exec',
            'step_scripts': '[]',
            'evidence_refs': json.dumps([f'vuln_code_exec:{point_id}']),
            'runtime_binding_refs': '[]',
            'missing_capability': '',
            'missing_reason': '',
            'notes': f'Exploits vuln_code_exec:{point_id}',
        }]
        if include_auth_rce_noise:
            chain_rows.extend([
                {
                    'chain_id': 'chain-auth-admin',
                    'family_id': 'rce',
                    'secondary_families': '',
                    'auth_mode': 'auth_rce',
                    'chain_status': 'complete',
                    'entry_point': '/admin/script',
                    'prerequisites': 'admin_session',
                    'materials_collected': '[]',
                    'material_usages': '[]',
                    'final_effect': 'remote_code_execution',
                    'owner_experts': 'auth_rce_expert',
                    'step_scripts': '[]',
                    'evidence_refs': '["vuln_code_exec:admin_groovy"]',
                    'runtime_binding_refs': '[]',
                    'missing_capability': '',
                    'missing_reason': '',
                    'notes': 'Authenticated RCE',
                },
                {
                    'chain_id': 'chain-info-leak',
                    'family_id': 'info',
                    'secondary_families': '',
                    'auth_mode': 'unauth_rce',
                    'chain_status': 'complete',
                    'entry_point': '/actuator/env',
                    'prerequisites': 'none',
                    'materials_collected': '[]',
                    'material_usages': '[]',
                    'final_effect': 'information_disclosure',
                    'owner_experts': 'vuln_admin_surface',
                    'step_scripts': '[]',
                    'evidence_refs': '[]',
                    'runtime_binding_refs': '[]',
                    'missing_capability': '',
                    'missing_reason': '',
                    'notes': 'Non-RCE leak',
                },
            ])

        chain_arts = [
            self._put_artifact(
                task_id, f'{task_id}-chain-idx', 'chain_index.csv',
                _csv_bytes(CHAIN_INDEX_COLUMNS, chain_rows),
            ),
            self._put_artifact(
                task_id, f'{task_id}-chain-md', 'attack_chain_report.md',
                '# Attack Chain Report\n',
            ),
        ]
        wo_chain = WorkOrder(
            f'{task_id}-wo-chain', task_id, 'compose chains', ('complete',), 'chain_analyst',
            operation='research', status=statuses.COMPLETED,
        )
        self.store.create_work_order(wo_chain)
        del_chain_id = self.ids.mint('del')
        self.store.append_delivery(del_chain_id, {
            'delivery_id': del_chain_id,
            'work_order_id': wo_chain.work_order_id,
            'task_id': task_id,
            'session_id': f'{task_id}-sess-chain',
            'attempt': 0,
            'disposition': 'accepted',
            'reason': 'accepted',
            'output': {},
            'artifacts': chain_arts,
        })
        publish_packet(
            self.store,
            task_id=task_id,
            port_type=PortType.ATTACK_CHAIN_SET,
            producer_expert_id='chain_analyst',
            work_order_id=wo_chain.work_order_id,
            delivery_id=del_chain_id,
            artifacts=chain_arts,
            summary_meta={
                'chain_count': len(chain_rows),
                'chain_ids': [r['chain_id'] for r in chain_rows],
                'referenced_points': [f'vuln_code_exec:{point_id}'],
            },
        )

        # 3. poc_author
        poc_script = (
            '#!/usr/bin/env python3\n'
            f'print("EXPLOIT_OK:{chain_id}")\n'
        ).encode('utf-8')
        poc_sha = hashlib.sha256(poc_script).hexdigest()

        poc_specs = [(poc_id, chain_id, 'unauth_rce', poc_script, poc_sha)]
        if include_auth_rce_noise:
            auth_script = b'#!/usr/bin/env python3\nprint("AUTH_RCE")\n'
            poc_specs.append((
                'poc-auth-1', 'chain-auth-admin', 'auth_rce',
                auth_script, hashlib.sha256(auth_script).hexdigest(),
            ))
            leak_script = b'#!/usr/bin/env python3\nprint("LEAK")\n'
            poc_specs.append((
                'poc-leak-1', 'chain-info-leak', 'unauth_rce',
                leak_script, hashlib.sha256(leak_script).hexdigest(),
            ))

        poc_index_rows = []
        poc_arts = [
            self._put_artifact(task_id, f'{task_id}-poc-summary', 'analysis_report.md', '# PoCs\n'),
        ]
        for idx, (pid, cid, amode, s_bytes, s_sha) in enumerate(poc_specs, 1):
            replays = []
            for run_i in range(1, 4):
                srv_ref = f'{task_id}-srv-{idx}-{run_i}'
                self.evidence.put(task_id, srv_ref, json.dumps({
                    'run_id': f'{pid}-run-{run_i}',
                    'chain_id': cid,
                    'poc_sha256': s_sha,
                    'success': True,
                    'environment_fingerprint': 'lab-clean-1',
                    'command_output': f'uid=0(root) marker=RCE_CANARY_9912 run={run_i}',
                }).encode('utf-8'), kind='observation')
                replays.append({
                    'run_id': f'{pid}-run-{run_i}',
                    'chain_id': cid,
                    'poc_sha256': s_sha,
                    'success': True,
                    'environment_fingerprint': 'lab-clean-1',
                    'server_evidence_ref': srv_ref,
                })
            rel_py = f'poc/{amode}/{cid}/poc.py'
            rel_repro = f'poc/{amode}/{cid}/repro.md'
            rel_ev = f'poc/{amode}/{cid}/evidence.json'
            ev_bytes = json.dumps({
                'poc_id': pid,
                'chain_id': cid,
                'auth_mode': amode,
                'poc_sha256': s_sha,
                'stability_result': '3_of_3',
                'successful_replays': replays,
            }, indent=2).encode('utf-8')
            poc_arts.extend([
                self._put_artifact(task_id, f'{task_id}-py-{idx}', rel_py, s_bytes),
                self._put_artifact(task_id, f'{task_id}-repro-{idx}', rel_repro, f'# Repro {pid}\n'),
                self._put_artifact(task_id, f'{task_id}-ev-{idx}', rel_ev, ev_bytes),
            ])
            poc_index_rows.append({
                'poc_id': pid,
                'auth_mode': amode,
                'chain_id': cid,
                'status': 'stable_artifact',
                'stability_result': '3_of_3',
                'script_path': rel_py,
                'script_sha256': s_sha,
            })
        poc_arts.insert(
            0,
            self._put_artifact(
                task_id,
                f'{task_id}-poc-idx',
                'poc_index.csv',
                _csv_bytes(
                    ('poc_id', 'auth_mode', 'chain_id', 'status', 'stability_result', 'script_path', 'script_sha256'),
                    poc_index_rows,
                ),
            ),
        )
        wo_poc = WorkOrder(
            f'{task_id}-wo-poc', task_id, 'author pocs', ('complete',), 'poc_author',
            operation='research', status=statuses.COMPLETED, depends_on=(wo_chain.work_order_id,),
        )
        self.store.create_work_order(wo_poc)
        del_poc_id = self.ids.mint('del')
        self.store.append_delivery(del_poc_id, {
            'delivery_id': del_poc_id,
            'work_order_id': wo_poc.work_order_id,
            'task_id': task_id,
            'session_id': f'{task_id}-sess-poc',
            'attempt': 0,
            'disposition': 'accepted',
            'reason': 'accepted',
            'output': {},
            'artifacts': poc_arts,
        })
        publish_packet(
            self.store,
            task_id=task_id,
            port_type=PortType.VERIFIED_EXPLOIT_SET,
            producer_expert_id='poc_author',
            work_order_id=wo_poc.work_order_id,
            delivery_id=del_poc_id,
            artifacts=poc_arts,
            summary_meta={'poc_count': len(poc_specs), 'chain_ids': [s[1] for s in poc_specs]},
        )

        # 4. report_writer
        final_md = (
            f'# {title}\n\n'
            '## Root Cause\nUnauthenticated SpEL evaluation in gateway filter.\n'
        ).encode('utf-8')
        report_findings = []
        rep_arts = [
            self._put_artifact(task_id, f'{task_id}-rep-main', 'analysis_report.md', '# Summary\n'),
        ]
        for idx, (pid, cid, amode, _, _) in enumerate(poc_specs, 1):
            r_path = f'reports/{amode}/{cid}/{pid}/analysis_report.md'
            report_findings.append({
                'poc_id': pid,
                'chain_id': cid,
                'auth_mode': amode,
                'title': title if pid == poc_id else f'Other {pid}',
                'report_path': r_path,
            })
            body = final_md if pid == poc_id else f'# Report {pid}\n'.encode('utf-8')
            rep_arts.append(self._put_artifact(task_id, f'{task_id}-rep-f-{idx}', r_path, body))

        rep_json_bytes = json.dumps({
            'target': {'product_id': product_id},
            'findings': report_findings,
        }, indent=2).encode('utf-8')
        rep_arts.append(self._put_artifact(task_id, f'{task_id}-rep-json', 'report.json', rep_json_bytes))

        wo_report = WorkOrder(
            f'{task_id}-wo-report', task_id, 'write report', ('complete',), 'report_writer',
            operation='research', status=report_order_status,
            depends_on=(wo_chain.work_order_id, wo_poc.work_order_id),
        )
        self.store.create_work_order(wo_report)
        del_report_id = self.ids.mint('del')
        self.store.append_delivery(del_report_id, {
            'delivery_id': del_report_id,
            'work_order_id': wo_report.work_order_id,
            'task_id': task_id,
            'session_id': f'{task_id}-sess-report',
            'attempt': 0,
            'disposition': 'accepted',
            'reason': 'accepted',
            'output': {},
            'artifacts': rep_arts,
        })
        return {
            'poc_bytes': poc_script,
            'poc_sha256': poc_sha,
            'final_md': final_md,
            'wo_chain': wo_chain,
            'wo_poc': wo_poc,
            'wo_report': wo_report,
            'del_report_id': del_report_id,
            'rep_arts': rep_arts,
        }

    def _submit_attack_validator(
        self,
        *,
        task_id: str = 'task-1',
        wo_id: str = 'wo-val-1',
        del_id: str | None = None,
        point_id: str = 'vuln_code_exec:spel_eval_1',
        trigger_result: str = 'yes_on_target',
        evidence_ref: str = 'obs-clean-replay-1',
        extra_columns: dict | None = None,
        via_port_publication: bool = True,
    ) -> list[dict]:
        del_id = self.ids.mint('del')
        base_row = {
            'result_id': f'rv-{del_id}',
            'target_ref': 'http://127.0.0.1:8080',
            'lab_instance_ref': 'lab-clean-restored-1',
            'point_id': point_id,
            'trigger_result': trigger_result,
            'replay_count': '3',
            'evidence_ref': evidence_ref,
            'control_ref': 'ctrl-baseline-1',
            'runlog_ref': 'replays/vuln_code_exec/spel_eval_1/runlog.json',
            'status': 'achieved' if trigger_result == 'yes_on_target' else 'inconclusive',
            'followup': '',
            'notes': 'Clean factory-reset replay check',
        }
        cols = list(VALIDATOR_COLUMNS)
        if extra_columns:
            for k, v in extra_columns.items():
                if k not in cols:
                    cols.append(k)
                base_row[k] = v

        csv_raw = _csv_bytes(tuple(cols), [base_row])
        arts = [
            self._put_artifact(task_id, f'{del_id}-md', 'trigger_report.md', '# Trigger Report\n'),
            self._put_artifact(task_id, f'{del_id}-csv', 'trigger_verdicts.csv', csv_raw),
        ]
        wo_val = WorkOrder(
            wo_id, task_id, 'blind replay validation', ('complete',), 'review_attack_validator',
            operation='research', status=statuses.COMPLETED,
        )
        self.store.create_work_order(wo_val)
        self.store.append_delivery(del_id, {
            'delivery_id': del_id,
            'work_order_id': wo_id,
            'task_id': task_id,
            'session_id': f'sess-{del_id}',
            'attempt': 0,
            'disposition': 'accepted',
            'reason': 'accepted',
            'output': {},
            'artifacts': arts,
        })
        if via_port_publication:
            publish_delivery_ports_and_ledger(
                self.store, self.evidence, self.ids, wo_val, f'sess-{del_id}', del_id, arts,
                provisional=False,
            )
        return arts

    # ------------------------------------------------------------------
    # 1. Full `unauth_rce` + Blind Replay Closure & Exact Directory Layout
    # ------------------------------------------------------------------
    def test_full_unauth_rce_with_blind_replay_exports_exact_layout_and_index(self):
        self._seed_task('task-1', product_id='acme-gateway', version='3.4.1')
        seeded = self._seed_unauth_rce_pipeline(task_id='task-1', product_id='acme-gateway')
        self._submit_attack_validator(
            task_id='task-1',
            point_id='vuln_code_exec:spel_eval_1',
            trigger_result='yes_on_target',
            via_port_publication=False,
        )

        res = export_zero_day_outputs(
            store=self.store,
            evidence=self.evidence,
            task_id='task-1',
            output_root=self.zero_day_root,
        )
        self.assertEqual(res['finding_count'], 1)
        self.assertEqual(res['exported_count'], 1)
        self.assertEqual(res['newly_written_count'], 1)
        self.assertEqual(res['pending_blind_replay'], [])
        self.assertEqual(res['product_name'], 'acme-gateway')
        self.assertEqual(res['product_version'], '3.4.1')

        finding = res['findings'][0]
        vul_name = finding['vul_name']
        self.assertTrue(vul_name.startswith('unauth-rce-spel-expression-'))
        self.assertTrue(vul_name.endswith('__poc-spel-1'))
        self.assertLessEqual(len(vul_name), 80)

        vul_dir = Path(finding['directory_path'])
        self.assertEqual(vul_dir, (self.zero_day_root / 'acme-gateway' / '3.4.1' / vul_name).resolve())
        self.assertEqual(
            {p.name for p in vul_dir.iterdir()},
            {'poc.py', f'{vul_name}.md', 'evidence'},
        )
        self.assertEqual(
            {p.name for p in (vul_dir / 'evidence').iterdir()},
            {'evidence.json', 'repro.md', 'chain.json', 'blind_replay_verdict.json'},
        )

        # Verify byte-exact PoC + executable 0o755 mode + markdown report
        poc_path = vul_dir / 'poc.py'
        self.assertEqual(poc_path.read_bytes(), seeded['poc_bytes'])
        self.assertEqual(stat.S_IMODE(poc_path.stat().st_mode), 0o755)
        self.assertEqual((vul_dir / f'{vul_name}.md').read_bytes(), seeded['final_md'])

        verdict_doc = json.loads((vul_dir / 'evidence' / 'blind_replay_verdict.json').read_text('utf-8'))
        self.assertTrue(verdict_doc['verified'])
        self.assertEqual(verdict_doc['trigger_result'], 'yes_on_target')
        self.assertEqual(verdict_doc['matched_verdicts'][0]['marker'], 'RCE_CANARY_9912')
        self.assertEqual(verdict_doc['matched_verdicts'][0]['evidence_ref'], 'obs-clean-replay-1')

        # Global index.json check
        index_doc = json.loads((self.zero_day_root / 'index.json').read_text('utf-8'))
        self.assertEqual(index_doc['finding_count'], 1)
        self.assertEqual(index_doc['findings'][0]['vul_name'], vul_name)

        # vuln_ledger sync check
        raw_ledger, _rev = self.store._repo.load('vuln_ledger', 'task-1::vuln_code_exec::spel_eval_1')
        self.assertEqual(raw_ledger['exported_0day_path'], str(vul_dir))
        self.assertEqual(
            raw_ledger.get('export_state') or raw_ledger.get('state'),
            'EXPORTED_0DAY',
        )

        # Idempotent second invocation makes zero duplicate writes
        second = export_zero_day_outputs(
            store=self.store,
            evidence=self.evidence,
            task_id='task-1',
            output_root=self.zero_day_root,
        )
        self.assertEqual(second['finding_count'], 1)
        self.assertEqual(second['newly_written_count'], 0)
        self.assertEqual(read_zero_day_outputs(self.store, 'task-1', self.zero_day_root)['finding_count'], 1)

    # ------------------------------------------------------------------
    # 2. Blind-Replay Hard Gate & Real-Time Streaming Hook (`port_publication.py`)
    # ------------------------------------------------------------------
    def test_blind_replay_gate_blocks_until_validator_confirms_then_streams_immediately(self):
        with patch.dict(os.environ, {'PLUMB_0DAY_ROOT': str(self.zero_day_root)}):
            self._seed_task('task-stream', product_id='nexus-appliance', version='9.0.2')
            seeded = self._seed_unauth_rce_pipeline(
                task_id='task-stream',
                product_id='nexus-appliance',
                chain_id='chain-og-1',
                poc_id='poc-og-1',
                point_id='ognl_1',
                title='OGNL Injection Unauth RCE',
            )

            # 2a. Missing review_attack_validator -> strictly blocked, 0day root untouched
            blocked_missing = export_zero_day_outputs(
                store=self.store, evidence=self.evidence, task_id='task-stream',
            )
            self.assertEqual(blocked_missing['finding_count'], 0)
            self.assertEqual(len(blocked_missing['pending_blind_replay']), 1)
            self.assertEqual(
                blocked_missing['pending_blind_replay'][0]['reason'],
                'awaiting_review_attack_validator_blind_replay',
            )
            self.assertFalse(self.zero_day_root.exists())

            # 2b. Empty evidence_ref or empty explicit marker -> still strictly blocked
            self._submit_attack_validator(
                task_id='task-stream',
                wo_id='wo-val-incomplete',
                del_id='del-val-incomplete',
                point_id='vuln_code_exec:ognl_1',
                trigger_result='yes_on_target',
                evidence_ref='',
                extra_columns={'marker': ''},
                via_port_publication=True,
            )
            self.assertFalse(self.zero_day_root.exists())
            self.assertEqual(
                self.store.list_events('task-stream', kinds=(ZERO_DAY_EXPORTED_EVENT,)),
                [],
            )

            # 2c. Separate task with `no_on_target` -> strictly blocked
            self._seed_task('task-no', product_id='nexus-appliance', version='9.0.2')
            self._seed_unauth_rce_pipeline(
                task_id='task-no',
                product_id='nexus-appliance',
                chain_id='chain-no-1',
                poc_id='poc-no-1',
                point_id='no_rce_1',
            )
            self._submit_attack_validator(
                task_id='task-no',
                wo_id='wo-val-no',
                del_id='del-val-no',
                point_id='vuln_code_exec:no_rce_1',
                trigger_result='no_on_target',
                via_port_publication=True,
            )
            res_no = export_zero_day_outputs(
                store=self.store, evidence=self.evidence, task_id='task-no',
            )
            self.assertEqual(res_no['finding_count'], 0)
            self.assertFalse(self.zero_day_root.exists())

            # 2d. Now review_attack_validator delivers valid `yes_on_target` on `task-stream`
            # -> `port_publication.py` streaming hook immediately writes `0day/` + `zero_day_exported` event!
            self._submit_attack_validator(
                task_id='task-stream',
                wo_id='wo-val-ok',
                del_id='del-val-ok',
                point_id='vuln_code_exec:ognl_1',
                trigger_result='yes_on_target',
                evidence_ref='obs-clean-ognl-1',
                extra_columns={'marker': 'RCE_CANARY_9912'},
                via_port_publication=True,
            )
            events = self.store.list_events('task-stream', kinds=(ZERO_DAY_EXPORTED_EVENT,))
            self.assertEqual(len(events), 1)
            ev = events[0]
            self.assertEqual(ev['poc_sha256'], seeded['poc_sha256'])
            self.assertTrue(Path(ev['directory_path']).is_dir())
            self.assertTrue((Path(ev['directory_path']) / 'poc.py').is_file())

            # Re-triggering port_publication (e.g., report_compliance completion) is 100% event-idempotent
            wo_comp = WorkOrder(
                'wo-comp-1', 'task-stream', 'compliance lint', ('complete',), 'report_compliance',
                operation='research', status=statuses.COMPLETED,
            )
            self.store.create_work_order(wo_comp)
            comp_arts = [
                self._put_artifact('task-stream', 'comp-md', 'compliance_review.md', '# OK\n'),
                self._put_artifact('task-stream', 'comp-csv', 'lint_results.csv', 'check_id,status\nc1,pass\n'),
            ]
            del_comp_id = self.ids.mint('del')
            self.store.append_delivery(del_comp_id, {
                'delivery_id': del_comp_id, 'work_order_id': 'wo-comp-1', 'task_id': 'task-stream',
                'session_id': 's-comp-1', 'attempt': 0, 'disposition': 'accepted', 'reason': 'ok',
                'output': {}, 'artifacts': comp_arts,
            })
            publish_delivery_ports_and_ledger(
                self.store, self.evidence, self.ids, wo_comp, 's-comp-1', del_comp_id, comp_arts,
                provisional=False,
            )
            self.assertEqual(
                len(self.store.list_events('task-stream', kinds=(ZERO_DAY_EXPORTED_EVENT,))),
                1,
            )

    def test_streaming_hook_via_promote_provisional_packets_when_report_writer_settles_last(self):
        with patch.dict(os.environ, {'PLUMB_0DAY_ROOT': str(self.zero_day_root)}):
            self._seed_task('task-prov', product_id='edge-router', version='1.2.0')
            # report_writer still in `waiting` (exit_gate_review) when promote_provisional_packets runs!
            seeded = self._seed_unauth_rce_pipeline(
                task_id='task-prov',
                product_id='edge-router',
                report_order_status=statuses.WAITING,
            )
            publish_packet(
                self.store,
                task_id='task-prov',
                port_type=PortType.PRODUCT_REPORT_BUNDLE,
                producer_expert_id='report_writer',
                work_order_id=seeded['wo_report'].work_order_id,
                delivery_id=seeded['del_report_id'],
                artifacts=seeded['rep_arts'],
                status=PACKET_PROVISIONAL,
            )
            self._submit_attack_validator(
                task_id='task-prov',
                wo_id='wo-val-prov',
                point_id='vuln_code_exec:spel_eval_1',
                trigger_result='yes_on_target',
                via_port_publication=False,
            )
            promote_provisional_packets(
                self.store,
                self.evidence,
                self.ids,
                seeded['wo_report'],
                seeded['del_report_id'],
            )
            events = self.store.list_events('task-prov', kinds=(ZERO_DAY_EXPORTED_EVENT,))
            self.assertEqual(len(events), 1)
            self.assertTrue((Path(events[0]['directory_path']) / 'poc.py').is_file())

    # ------------------------------------------------------------------
    # 3. Strict `unauth_rce` Scope Lock (`auth_rce` & Non-RCE Excluded)
    # ------------------------------------------------------------------
    def test_auth_rce_and_non_rce_never_enter_zero_day_directory(self):
        self._seed_task('task-scope', product_id='corp-erp', version='2026.2')
        self._seed_unauth_rce_pipeline(
            task_id='task-scope',
            product_id='corp-erp',
            include_auth_rce_noise=True,
        )
        # Even if validator confirms both the unauth_rce point AND the auth_rce / leak chains
        self._submit_attack_validator(
            task_id='task-scope',
            wo_id='wo-val-unauth',
            del_id='del-val-unauth',
            point_id='vuln_code_exec:spel_eval_1',
            trigger_result='yes_on_target',
            via_port_publication=False,
        )
        self._submit_attack_validator(
            task_id='task-scope',
            wo_id='wo-val-auth',
            del_id='del-val-auth',
            point_id='poc-auth-1',
            trigger_result='yes_on_target',
            via_port_publication=False,
        )

        res = export_zero_day_outputs(
            store=self.store,
            evidence=self.evidence,
            task_id='task-scope',
            output_root=self.zero_day_root,
        )
        self.assertEqual(res['finding_count'], 1)
        self.assertEqual([f['poc_id'] for f in res['findings']], ['poc-spel-1'])
        exported_dirs = list((self.zero_day_root / 'corp-erp' / '2026.2').iterdir())
        self.assertEqual(len(exported_dirs), 1)
        self.assertIn('poc-spel-1', exported_dirs[0].name)

    # ------------------------------------------------------------------
    # 4. Missing-Version Fallback (`unknown`), Root Resolution & Symlink Guard
    # ------------------------------------------------------------------
    def test_missing_version_falls_back_to_unknown_without_blocking(self):
        self._seed_task('task-nover', product_id='iot-camera', version=None)
        self._seed_unauth_rce_pipeline(task_id='task-nover', product_id='iot-camera')
        self._submit_attack_validator(
            task_id='task-nover',
            wo_id='wo-val-nover',
            del_id='del-val-nover',
            point_id='poc-spel-1',
            trigger_result='yes_on_target',
            via_port_publication=False,
        )

        res = export_zero_day_outputs(
            store=self.store,
            evidence=self.evidence,
            task_id='task-nover',
            output_root=self.zero_day_root,
        )
        self.assertEqual(res['product_version'], 'unknown')
        self.assertEqual(res['finding_count'], 1)
        vul_dir = Path(res['findings'][0]['directory_path'])
        self.assertEqual(vul_dir.parent, (self.zero_day_root / 'iot-camera' / 'unknown').resolve())

    def test_zero_day_output_root_precedence_and_sandbox_isolation(self):
        self._seed_task('task-sim', product_id='sim-prod', mode='simulation_only', version=None)
        self._seed_task('task-live', product_id='live-prod', mode='authorized', version=None)

        fake_home = self.tmp_dir / 'fake_home'
        fake_home.mkdir()
        with patch.dict(os.environ, {'HOME': str(fake_home)}, clear=False):
            os.environ.pop('PLUMB_0DAY_ROOT', None)
            # simulation_only -> falls back to sessions_root.parent / '0day'
            sim_root = zero_day_output_root(store=self.store, task_id='task-sim')
            self.assertEqual(sim_root, self.store.sessions_root.parent / '0day')

            # Real authorized mode with writable HOME -> ~/.plumb/0day
            live_root = zero_day_output_root(store=self.store, task_id='task-live')
            self.assertEqual(live_root, fake_home / '.plumb' / '0day')

            # PLUMB_0DAY_ROOT overrides default
            env_dir = self.tmp_dir / 'env_0day'
            with patch.dict(os.environ, {'PLUMB_0DAY_ROOT': str(env_dir)}):
                self.assertEqual(
                    zero_day_output_root(store=self.store, task_id='task-live'),
                    env_dir,
                )
                # Explicit output_root overrides PLUMB_0DAY_ROOT
                explicit = self.tmp_dir / 'explicit_0day'
                self.assertEqual(
                    zero_day_output_root(explicit, store=self.store, task_id='task-live'),
                    explicit,
                )

        # Symlinked product directory under output_root is rejected
        outside = self.tmp_dir / 'outside_target'
        outside.mkdir()
        symlink_root = self.tmp_dir / 'symlink_0day'
        symlink_root.mkdir()
        (symlink_root / 'live-prod').symlink_to(outside, target_is_directory=True)
        self._seed_unauth_rce_pipeline(task_id='task-live', product_id='live-prod')
        self._submit_attack_validator(
            task_id='task-live',
            wo_id='wo-val-live',
            del_id='del-val-live',
            point_id='poc-spel-1',
            trigger_result='yes_on_target',
            via_port_publication=False,
        )
        with self.assertRaises(ZeroDayExportError):
            export_zero_day_outputs(
                store=self.store,
                evidence=self.evidence,
                task_id='task-live',
                output_root=symlink_root,
            )
        self.assertEqual(list(outside.rglob('poc.py')), [])

    # ------------------------------------------------------------------
    # 5. Post-Hoc Falsification / Withdrawal Automatic Retraction (`_retracted/`)
    # ------------------------------------------------------------------
    def test_post_hoc_refutation_atomically_retracts_exported_0day(self):
        with patch.dict(os.environ, {'PLUMB_0DAY_ROOT': str(self.zero_day_root)}):
            self._seed_task('task-ret', product_id='cloud-vpn', version='5.1.0')
            self._seed_unauth_rce_pipeline(task_id='task-ret', product_id='cloud-vpn')
            self._submit_attack_validator(
                task_id='task-ret',
                wo_id='wo-val-ret',
                del_id='del-val-ret',
                point_id='vuln_code_exec:spel_eval_1',
                trigger_result='yes_on_target',
                via_port_publication=True,
            )

            initial = read_zero_day_outputs(self.store, 'task-ret', self.zero_day_root)
            self.assertEqual(initial['finding_count'], 1)
            vul_name = initial['findings'][0]['vul_name']
            formal_dir = Path(initial['findings'][0]['directory_path'])
            self.assertTrue(formal_dir.is_dir())

            # Later, review_falsifier refutes `vuln_code_exec:spel_eval_1` via port_publication!
            falsifier_csv = _csv_bytes(
                ('claim_id', 'claim_owner_expert', 'claim_holds', 'verdict', 'notes'),
                [{
                    'claim_id': 'vuln_code_exec:spel_eval_1',
                    'claim_owner_expert': 'vuln_code_exec',
                    'claim_holds': 'no',
                    'verdict': 'refuted',
                    'notes': 'Sink is unreachable due to upstream static sanitizer',
                }],
            )
            f_arts = [
                self._put_artifact('task-ret', 'f-md', 'analysis_report.md', '# Falsification\n'),
                self._put_artifact('task-ret', 'f-csv', 'verdicts.csv', falsifier_csv),
                self._put_artifact('task-ret', 'f-ce', 'counter_evidence.csv', 'id\nce1\n'),
            ]
            wo_f = WorkOrder(
                'wo-falsifier-1', 'task-ret', 'falsify claims', ('complete',), 'review_falsifier',
                operation='research', status=statuses.COMPLETED,
            )
            self.store.create_work_order(wo_f)
            del_f_id = self.ids.mint('del')
            self.store.append_delivery(del_f_id, {
                'delivery_id': del_f_id, 'work_order_id': 'wo-falsifier-1',
                'task_id': 'task-ret', 'session_id': 's-falsifier-1', 'attempt': 0,
                'disposition': 'accepted', 'reason': 'ok', 'output': {}, 'artifacts': f_arts,
            })
            publish_delivery_ports_and_ledger(
                self.store, self.evidence, self.ids, wo_f,
                's-falsifier-1', del_f_id, f_arts, provisional=False,
            )

            # Formal directory is gone; moved into `_retracted/cloud-vpn/5.1.0/<vul_name>__retracted/`
            self.assertFalse(formal_dir.exists())
            retracted_dir = (
                self.zero_day_root / '_retracted' / 'cloud-vpn' / '5.1.0' / f'{vul_name}__retracted'
            )
            self.assertTrue(retracted_dir.is_dir())
            self.assertTrue((retracted_dir / 'poc.py').is_file())
            reason_file = retracted_dir / 'RETRACTION_REASON.txt'
            self.assertTrue(reason_file.is_file())
            self.assertIn('REFUTED', reason_file.read_text('utf-8'))

            # Global index.json has finding_count == 0 and retracted_count == 1
            index_doc = json.loads((self.zero_day_root / 'index.json').read_text('utf-8'))
            self.assertEqual(index_doc['finding_count'], 0)
            self.assertEqual(index_doc['retracted_count'], 1)

            # Ledger entry reflects REFUTED and cleared exported_0day_path
            ledger_entry = VulnLedgerReducer.get_entry(
                self.store, 'task-ret', 'vuln_code_exec', 'spel_eval_1',
            )
            self.assertEqual(ledger_entry.state, STATE_REFUTED)
            raw_ledger, _ = self.store._repo.load('vuln_ledger', 'task-ret::vuln_code_exec::spel_eval_1')
            self.assertEqual(raw_ledger['exported_0day_path'], '')
            self.assertEqual(raw_ledger['export_state'], 'RETRACTED_0DAY')

            retracted_events = self.store.list_events('task-ret', kinds=(ZERO_DAY_RETRACTED_EVENT,))
            self.assertEqual(len(retracted_events), 1)

    # ------------------------------------------------------------------
    # 6. CLI Summary & Report Rendering (`terminal_render.py` & `research_summary.py`)
    # ------------------------------------------------------------------
    def test_cli_summary_and_report_display_zero_day_paths_without_breaking_baseline(self):
        base_report = {
            'task_id': 'task-cli',
            'status': 'completed',
            'research_summary': {
                'objective': 'Audit gateway',
                'results': [],
                'unresolved': [],
                'outstanding': [],
            },
            'usage': None,
        }
        baseline_report_txt = report_text(base_report)
        baseline_reply_txt = conversation_reply(base_report)
        baseline_status_txt = status_text({'status': 'running', 'work_orders_by_status': {}})
        self.assertNotIn('0day', baseline_report_txt)
        self.assertNotIn('0day', baseline_reply_txt)
        self.assertNotIn('0day', baseline_status_txt)

        controller = SimpleNamespace(
            state={'task_id': 'task-cli', 'status': 'running', 'goal': 'Audit gateway'},
            agents=[],
            authorization_action=None,
        )
        baseline_lines = summary_lines(controller, width=80)
        self.assertEqual(len(baseline_lines), 3)
        self.assertFalse(any('0day' in ln for ln in baseline_lines))

        # Now attach exported 0day info
        sample_path = '/Users/op/.plumb/0day/acme-gateway/3.4.1/unauth-rce-spel__poc-1'
        sample_vul = 'unauth-rce-spel__poc-1'
        enriched_report = {
            **base_report,
            'zero_day_outputs': {
                'finding_count': 1,
                'findings': [{
                    'vul_name': sample_vul,
                    'directory_path': sample_path,
                    'poc_sha256': 'a' * 64,
                }],
            },
        }
        rendered_report = report_text(enriched_report)
        rendered_reply = conversation_reply(enriched_report)
        for text in (rendered_report, rendered_reply):
            self.assertIn(f'{sample_path}/', text)
            self.assertIn('poc.py', text)
            self.assertIn(f'{sample_vul}.md', text)
            self.assertIn('evidence/', text)

        # Controller summary_lines with event stream (and automatic suppression upon retraction)
        controller.state['events'] = [{
            'kind': ZERO_DAY_EXPORTED_EVENT,
            'directory_path': sample_path,
            'vul_name': sample_vul,
            'poc_sha256': 'a' * 64,
        }]
        lines_with_0day = summary_lines(controller, width=80)
        self.assertEqual(len(lines_with_0day), 4)
        self.assertIn(f'{sample_path}/', lines_with_0day[3])
        self.assertIn('poc.py', lines_with_0day[3])
        self.assertIn(f'{sample_vul}.md', lines_with_0day[3])
        self.assertIn('evidence/', lines_with_0day[3])

        controller.state['events'].append({
            'kind': ZERO_DAY_RETRACTED_EVENT,
            'directory_path': sample_path,
            'vul_name': sample_vul,
            'poc_sha256': 'a' * 64,
        })
        self.assertEqual(summary_lines(controller, width=80), baseline_lines)

    # ------------------------------------------------------------------
    # 7. Clean Kernel Layering Invariant
    # ------------------------------------------------------------------
    def test_kernel_modules_do_not_import_workflow_service_or_cli(self):
        src_root = Path(__file__).resolve().parents[1] / 'src' / 'plumb' / 'kernel'
        for mod_name in ('zero_day_exporter.py', 'port_publication.py'):
            mod_path = src_root / mod_name
            tree = ast.parse(mod_path.read_text(encoding='utf-8'), filename=str(mod_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith(('plumb.workflow', 'plumb.service', 'plumb.cli')),
                            f'{mod_name} imports forbidden layer {alias.name}',
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        node.module.startswith(('plumb.workflow', 'plumb.service', 'plumb.cli')),
                        f'{mod_name} imports from forbidden layer {node.module}',
                    )


if __name__ == '__main__':
    unittest.main()
