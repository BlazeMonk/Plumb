"""Sprint 4 verification suite covering all 6 prioritized field-test findings from task-3:
1. Interface extraction over-filtering guard & route_source_inventory servlet/JSP/--extra-root fixes;
2. Non-silent component_progress.json verification + RouteRegistry/RuntimeEnvState port_gate metadata;
3. Strict 4-state dynamic verification separation (STATIC_CANDIDATE / CONDITION_BLOCKED /
   NOT_REPRODUCED / REFUTED), del-55 condition-blocked preservation, & zero-candidate prober rejection;
4. Persistent Lead coverage_gaps board, code_restorer plain-text/template classification, &
   accepted_records acceptance_kind provenance;
5. Shared node-lock promotion for static/lane-serialized plumb_lab_run, removal of obsolete
   prerequisite-spam prompt, repairable closed-enum format recovery, & auth_precondition alignment;
6. Duplicate completed-audit incremental-scope gate, zero-confirmed chain_analyst rejection, &
   timely report_writer spine_next recommendation.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from plumb.adapters.knowledge_supply import KnowledgeSupply
from plumb.context.history import accepted_records
from plumb.contracts.authorization import SIMULATION_ONLY
from plumb.contracts.budget import Budget
from plumb.contracts.io_registry import PortType, get_expert_contract
from plumb.contracts.plan import ProposedWorkOrder
from plumb.kernel import IdSequencer, KernelStore, statuses
from plumb.kernel.format_recovery import record_format_failure, repair_content_problem
from plumb.kernel.port_bus import (
    MAX_PLANNER_VIEW_BYTES,
    PACKET_ACCEPTED,
    build_planner_view,
    publish_packet,
    resolve_inputs_for_expert,
)
from plumb.kernel.port_gate import extract_packet_capabilities_and_meta
from plumb.kernel.port_mounter import mount_port_inputs
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.static_audit_shared import AUTH_PRECONDITIONS, normalize_auth_precondition
from plumb.kernel.vuln_ledger import (
    FALSIFIED_LEDGER_STATES,
    SETTLED_VERIFICATION_STATES,
    STATE_CONDITION_BLOCKED,
    STATE_NOT_REPRODUCED,
    STATE_REFUTED,
    STATE_STATIC_CANDIDATE,
    STATE_VERIFYING,
    VulnLedgerReducer,
)
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository
from plumb.service.lab_effects import PRIVATE_PROCESSING, SHARED_OR_UNKNOWN
from plumb.service.lab_resources import LabCallContext
from plumb.service.tool_runtime import HostTools
from plumb.workflow.conductor.gate import ACCEPTED, REJECTED, ProposalVerdict, gate_dependencies
from plumb.workflow.conductor.lead_knowledge import role_lines

KB_ROOT = (
    Path(__file__).resolve().parents[1]
    / 'src' / 'plumb' / 'modules' / 'knowledge' / 'content'
).resolve()
SHARD_SCRIPT = KB_ROOT / 'experts' / 'api_extractor' / 'scripts' / 'shard_and_verify_interfaces.py'
INVENTORY_SCRIPT = KB_ROOT / 'experts' / 'api_extractor' / 'scripts' / 'route_source_inventory.py'
EMIT_DYNAMIC_SCRIPT = KB_ROOT / 'experts' / 'dynamic_prober' / 'scripts' / 'emit_dynamic_result.py'
DYN_CHECK_SCRIPT = KB_ROOT / 'experts' / 'dynamic_prober' / 'scripts' / 'dynamic_verification_check.py'
PARALLEL_RESTORE_SCRIPT = KB_ROOT / 'experts' / 'code_restorer' / 'scripts' / 'parallel_restore.py'


def _put_blob(evidence: EvidenceStore, task_id: str, ref: str, text: str) -> dict:
    raw = text.encode('utf-8')
    evidence.put(task_id, ref, raw, kind='artifact')
    return {'relative_path': ref, 'artifact_ref': ref, 'bytes': len(raw)}


class Sprint4FieldFeedbackFixesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix='plumb_sprint4_'))
        self.evidence = EvidenceStore(self.tmp / 'evidence')
        self.store = KernelStore(Repository(self.tmp / 'plumb.db'))
        self.ids = IdSequencer()
        self.task = Task(
            'task-s4',
            'prod-s4',
            'Audit target product for unauth_rce and report coverage honestly.',
            'authorized',
            SIMULATION_ONLY,
            read_roots=(str(self.tmp),),
            status=statuses.RUNNING,
            budget=Budget.unbounded(),
        )
        self.store.create_task(self.task)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------
    # 1. Findings 1 & 2: Non-silent component_progress + over-filtering guard
    # ------------------------------------------------------------------
    def test_01_shard_and_verify_rejects_metadata_only_progress_and_overfiltering(self) -> None:
        work_dir = self.tmp / 'api_work'
        out_dir = self.tmp / 'api_out' / 'interfaces'
        loc_path = self.tmp / 'api_out' / 'interface_location.json'
        work_dir.mkdir(parents=True)

        jsonl = work_dir / 'interfaces.jsonl'
        jsonl.write_text(
            '\n'.join([
                json.dumps({
                    'interface_id': 'api_0001',
                    'product_component': 'pm-console',
                    'protocol': 'http',
                    'listen_or_entry_path': '/pm/api/status',
                    'bind_scope': '0.0.0.0:9900',
                    'ingress_or_gateway': 'direct',
                    'auth_boundary': 'unknown',
                    'evidence_ref': 'obs-1',
                    'source_path': 'pm/StatusServlet.java',
                    'notes': 'extracted',
                }),
                json.dumps({
                    'interface_id': 'api_0002',
                    'product_component': 'pm-console',
                    'protocol': 'http',
                    'listen_or_entry_path': '/pm/login.jsp',
                    'bind_scope': '0.0.0.0:9900',
                    'ingress_or_gateway': 'direct',
                    'auth_boundary': 'anonymous',
                    'evidence_ref': 'obs-1',
                    'source_path': 'pm/WEB-INF/web.xml',
                    'notes': 'dynamic jsp',
                }),
            ]) + '\n',
            encoding='utf-8',
        )

        # (A) Metadata-only component_progress.json (task-3 failure!) MUST fail loudly!
        bad_prog = work_dir / 'bad_progress.json'
        bad_prog.write_text(
            json.dumps({
                'environment': 'docker',
                'features': ['pm-console', 'cm-console'],
                'source_dir': '/opt/restored',
            }),
            encoding='utf-8',
        )
        res_bad = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(jsonl),
                '--out-dir', str(out_dir),
                '--location', str(loc_path),
                '--component-progress', str(bad_prog),
                '--coverage-state', 'partial',
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(res_bad.returncode, 2)
        self.assertIn('missing required per-component scan status', res_bad.stderr)

        # (B) Wholesale JSP-as-static exclusion MUST be rejected by --exclusion-summary!
        good_prog = work_dir / 'good_progress.json'
        good_prog.write_text(
            json.dumps({
                'components': [
                    {'name': 'pm-console', 'active': True, 'status': 'scanned'},
                    {'name': 'cm-console', 'active': True, 'status': 'scanned'},
                ],
            }),
            encoding='utf-8',
        )
        bad_excl = work_dir / 'bad_excl.json'
        bad_excl.write_text(
            json.dumps({
                'raw_registrations': 2054,
                'deduped_registrations': 1128,
                'exclusions': [
                    {'category': 'web.xml_jsp', 'count': 212, 'reason': 'JSP static file excluded'},
                ],
            }),
            encoding='utf-8',
        )
        res_jsp = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(jsonl),
                '--out-dir', str(out_dir),
                '--location', str(loc_path),
                '--component-progress', str(good_prog),
                '--exclusion-summary', str(bad_excl),
                '--coverage-state', 'partial',
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(res_jsp.returncode, 2)
        self.assertIn('dynamic server-side page', res_jsp.stderr)

        # (C) >50% unresolved-handler drop under complete MUST fail, under partial emits explicit warning!
        drop_excl = work_dir / 'drop_excl.json'
        drop_excl.write_text(
            json.dumps({
                'deduped_registrations': 1102,
                'exclusions': [
                    {'category': 'servlet_reg', 'count': 1072, 'reason': 'missing_servlet_ref'},
                ],
            }),
            encoding='utf-8',
        )
        res_drop_complete = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(jsonl),
                '--out-dir', str(out_dir),
                '--location', str(loc_path),
                '--component-progress', str(good_prog),
                '--exclusion-summary', str(drop_excl),
                '--coverage-state', 'complete',
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(res_drop_complete.returncode, 2)
        self.assertIn('over-filtering alert', res_drop_complete.stderr)

        res_ok = subprocess.run(
            [
                sys.executable, str(SHARD_SCRIPT),
                '--from-jsonl', str(jsonl),
                '--out-dir', str(out_dir),
                '--location', str(loc_path),
                '--component-progress', str(good_prog),
                '--exclusion-summary', str(drop_excl),
                '--coverage-state', 'partial',
                '--gap', 'cm-console dynamic handlers pending',
                '--evidence-ref', 'obs-1',
            ],
            capture_output=True, text=True, check=True,
        )
        payload = json.loads(res_ok.stdout)
        self.assertTrue(payload['component_progress_verified'])
        self.assertEqual(payload['zero_hit_active_components'], ['cm-console'])
        self.assertEqual(payload['unknown_auth_boundary_count'], 1)
        self.assertTrue(payload['over_filtering_warnings'])
        self.assertIn('attribute gap', payload['attribute_gaps']['note'])

    # ------------------------------------------------------------------
    # 2. Finding 1: route_source_inventory servlet/JSP/multi-pattern/--extra-root
    # ------------------------------------------------------------------
    def test_02_route_source_inventory_servlet_jsp_multi_pattern_and_extra_root(self) -> None:
        src_root = self.tmp / 'src_root'
        cfg_root = self.tmp / 'cfg_root'
        src_root.mkdir()
        cfg_root.mkdir()

        (src_root / 'web.xml').write_text(
            '''<web-app>
              <servlet>
                <servlet-name>adminServlet</servlet-name>
                <servlet-class>com.example.AdminServlet</servlet-class>
              </servlet>
              <servlet>
                <servlet-name>legacyJsp</servlet-name>
                <jsp-file>/WEB-INF/jsp/run.jsp</jsp-file>
              </servlet>
              <servlet-mapping>
                <servlet-name>adminServlet</servlet-name>
                <url-pattern>/admin/exec</url-pattern>
                <url-pattern>/admin/diag/*</url-pattern>
              </servlet-mapping>
              <servlet-mapping>
                <servlet-name>legacyJsp</servlet-name>
                <url-pattern>/legacy/run.jsp</url-pattern>
              </servlet-mapping>
            </web-app>''',
            encoding='utf-8',
        )
        (src_root / 'beans_route.xml').write_text(
            '''<beans>
              <bean id="r1" class="demo.RouteRegistration">
                <property name="pathSpec" value="/ext/fromCfg"/>
                <property name="handler" ref="cfgHandler"/>
              </bean>
            </beans>''',
            encoding='utf-8',
        )
        (cfg_root / 'beans_handlers.xml').write_text(
            '<beans><bean id="cfgHandler" class="com.example.CfgHandler"/></beans>',
            encoding='utf-8',
        )

        out_json = self.tmp / 'candidates.json'
        res = subprocess.run(
            [
                sys.executable, str(INVENTORY_SCRIPT),
                str(src_root),
                '--extra-root', str(cfg_root),
                '--output', str(out_json),
            ],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(res.returncode, 0)
        data = json.loads(out_json.read_text(encoding='utf-8'))
        by_path = {c['path_expression']: c for c in data['candidates']}
        self.assertEqual(by_path['/admin/exec']['handler_reference'], 'com.example.AdminServlet')
        self.assertEqual(by_path['/admin/diag/*']['handler_reference'], 'com.example.AdminServlet')
        self.assertEqual(by_path['/legacy/run.jsp']['handler_reference'], '/WEB-INF/jsp/run.jsp')
        self.assertEqual(by_path['/legacy/run.jsp']['resolution_state'], 'resolved')
        self.assertEqual(by_path['/ext/fromCfg']['handler_reference'], 'com.example.CfgHandler')
        self.assertEqual(by_path['/ext/fromCfg']['resolution_state'], 'resolved')
        self.assertIn('extra_roots', data['input_snapshot_ref'])

    # ------------------------------------------------------------------
    # 3. Findings 2 & 4: port_gate extracts open_gaps, unknown_auth, runtime instance
    # ------------------------------------------------------------------
    def test_03_port_gate_extracts_route_gaps_unknown_auth_and_runtime_instance(self) -> None:
        shards = self.tmp / 'shards'
        shards.mkdir()
        (shards / 'interfaces_0001.csv').write_text(
            'interface_id,product_component,protocol,listen_or_entry_path,bind_scope,'
            'ingress_or_gateway,auth_boundary,evidence_ref,source_path,notes\n'
            'i1,pm,http,/a,0.0.0.0:8080,direct,unknown,obs-1,A.java,\n'
            'i2,pm,http,/b,0.0.0.0:8080,direct,unknown,obs-1,B.java,\n'
            'i3,pm,http,/c,0.0.0.0:8080,direct,admin,obs-1,C.java,\n',
            encoding='utf-8',
        )
        loc_doc = {
            'schema': 'interface-inventory/v1',
            'inventory_dir_abs': str(shards),
            'shard_count': 1,
            'interface_count': 3,
            'protocol_counts': {'http': 3},
            'sample_interface_id': 'i1',
            'coverage_state': 'partial',
            'open_gaps': ['osgi dynamic servlets unexpanded'],
            'evidence_refs': ['obs-1'],
        }
        _caps, route_meta = extract_packet_capabilities_and_meta(
            'api_extractor', 'route_registry',
            [{'relative_path': 'interface_location.json', 'content': json.dumps(loc_doc)}],
            self.evidence, 'task-s4',
        )
        self.assertEqual(route_meta['open_gap_count'], 1)
        self.assertEqual(route_meta['open_gaps'], ['osgi dynamic servlets unexpanded'])
        self.assertEqual(route_meta['unknown_auth_boundary_count'], 2)

        dep_doc = {
            'server_address': 'http://127.0.0.1:9900/',
            'container': 'target-pm-9900',
            'product_components': ['pm-console', 'cm-console'],
            'username': 'admin', 'password': 'pw',
            'has_installation_flow': False, 'installation_completed': True,
            'login_verified': True, 'login_page_is_install_state': False,
            'pages_after_login_accessible': True,
        }
        _dep_caps, dep_meta = extract_packet_capabilities_and_meta(
            'deployment_engineer', 'runtime_env',
            [{'relative_path': 'deployment_result.json', 'content': json.dumps(dep_doc)}],
            self.evidence, 'task-s4',
        )
        self.assertEqual(dep_meta['server_address'], 'http://127.0.0.1:9900/')
        self.assertEqual(dep_meta['instance_id'], 'target-pm-9900')
        self.assertEqual(dep_meta['product_components'], ['pm-console', 'cm-console'])

    # ------------------------------------------------------------------
    # 4. Finding 3: 4 distinct epistemic states + del-55 condition-blocked preservation
    # ------------------------------------------------------------------
    def test_04_dynamic_verification_four_states_and_del55_protection(self) -> None:
        # (A) emit_dynamic_result.py + dynamic_verification_check.py support structured non-positive outcomes
        outcomes_jsonl = self.tmp / 'outcomes.jsonl'
        outcomes_jsonl.write_text(
            '\n'.join([
                json.dumps({
                    'source_expert_id': 'free_auditor',
                    'point_id': 'p_cond',
                    'verdict': 'condition_blocked',
                    'blocking_condition': '当前实例缺少对应组件，需要匹配环境',
                    'required_environment': 'pm-console module enabled on port 9900',
                }),
                json.dumps({
                    'source_expert_id': 'vuln_code_exec',
                    'point_id': 'p_not_repro',
                    'verdict': 'not_reproduced',
                    'reason': 'tested on matching endpoint; payload blocked by WAF',
                }),
                json.dumps({
                    'source_expert_id': 'vuln_route_bypass',
                    'point_id': 'p_refuted',
                    'verdict': 'refuted',
                    'reason': 'handler strictly rejects normalized path before dispatch',
                    'evidence_refs': ['obs-refute-1'],
                }),
                json.dumps({
                    'source_expert_id': 'vuln_deserialization',
                    'point_id': 'p_untested',
                    'verdict': 'untested',
                    'reason': 'time budget reached before testing',
                }),
            ]) + '\n',
            encoding='utf-8',
        )
        dyn_out = self.tmp / 'dynamic_verification_result.json'
        subprocess.run(
            [
                sys.executable, str(EMIT_DYNAMIC_SCRIPT),
                '--outcomes-jsonl', str(outcomes_jsonl),
                '--out', str(dyn_out),
                '--target-ref', 'http://127.0.0.1:9900/',
                '--instance-id', 'inst-1',
            ],
            capture_output=True, text=True, check=True,
        )
        dyn_text = dyn_out.read_text(encoding='utf-8')
        ns: dict = {}
        exec(compile(DYN_CHECK_SCRIPT.read_text(encoding='utf-8'), DYN_CHECK_SCRIPT.name, 'exec'), ns)
        self.assertEqual(ns['check']({'files': {'dynamic_verification_result.json': dyn_text}}), [])

        # Refuted without evidence_refs MUST fail emit_dynamic_result.py
        bad_refute = self.tmp / 'bad_refute.jsonl'
        bad_refute.write_text(
            json.dumps({
                'source_expert_id': 'free_auditor',
                'point_id': 'p_bad',
                'verdict': 'refuted',
                'reason': 'guessed false positive',
            }) + '\n',
            encoding='utf-8',
        )
        res_bad_refute = subprocess.run(
            [
                sys.executable, str(EMIT_DYNAMIC_SCRIPT),
                '--outcomes-jsonl', str(bad_refute),
                '--out', str(self.tmp / 'bad_out.json'),
                '--target-ref', 'http://127.0.0.1:9900/',
                '--instance-id', 'inst-1',
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(res_bad_refute.returncode, 2)
        self.assertIn('evidence_refs', res_bad_refute.stderr)

        # (B) Ingest structured outcomes -> 4 distinct states in VulnLedger
        for src, pid in (
            ('free_auditor', 'p_cond'),
            ('vuln_code_exec', 'p_not_repro'),
            ('vuln_route_bypass', 'p_refuted'),
            ('vuln_deserialization', 'p_untested'),
        ):
            VulnLedgerReducer.record_static_candidates(
                self.store, task_id='task-s4', product_id='prod-s4',
                source_expert_id=src, point_ids=[pid], delivery_id='del-s',
            )
        VulnLedgerReducer.mark_verifying(
            self.store, 'task-s4',
            ['free_auditor:p_cond', 'vuln_code_exec:p_not_repro',
             'vuln_route_bypass:p_refuted', 'vuln_deserialization:p_untested'],
            work_order_id='wo-dp-1',
        )
        dyn_blob = _put_blob(self.evidence, 'task-s4', 'ev-dyn-4state', dyn_text)
        VulnLedgerReducer.ingest_delivery(
            self.store, self.evidence, task_id='task-s4', product_id='prod-s4',
            expert_id='dynamic_prober', delivery_id='del-dp-1',
            artifacts=[{**dyn_blob, 'relative_path': 'dynamic_verification_result.json'}],
        )

        e_cond = VulnLedgerReducer.get_entry(self.store, 'task-s4', 'free_auditor', 'p_cond')
        e_nr = VulnLedgerReducer.get_entry(self.store, 'task-s4', 'vuln_code_exec', 'p_not_repro')
        e_ref = VulnLedgerReducer.get_entry(self.store, 'task-s4', 'vuln_route_bypass', 'p_refuted')
        e_unt = VulnLedgerReducer.get_entry(self.store, 'task-s4', 'vuln_deserialization', 'p_untested')
        self.assertEqual(e_cond.state, STATE_CONDITION_BLOCKED)
        self.assertIn('缺少对应组件', e_cond.blocking_condition)
        self.assertEqual(e_cond.required_environment, 'pm-console module enabled on port 9900')
        self.assertNotIn(STATE_CONDITION_BLOCKED, FALSIFIED_LEDGER_STATES)
        self.assertNotIn(STATE_CONDITION_BLOCKED, SETTLED_VERIFICATION_STATES)
        self.assertEqual(e_nr.state, STATE_NOT_REPRODUCED)
        self.assertNotIn(STATE_NOT_REPRODUCED, FALSIFIED_LEDGER_STATES)
        self.assertEqual(e_ref.state, STATE_REFUTED)
        self.assertIn(STATE_REFUTED, FALSIFIED_LEDGER_STATES)
        self.assertEqual(e_unt.state, STATE_STATIC_CANDIDATE)

        # (C) Reproduce del-55 scenario: unlisted VERIFYING points + env mismatch in open_items -> CONDITION_BLOCKED!
        VulnLedgerReducer.record_static_candidates(
            self.store, task_id='task-s4', product_id='prod-s4',
            source_expert_id='free_auditor', point_ids=['del55_a', 'del55_b'], delivery_id='del-s2',
        )
        VulnLedgerReducer.mark_verifying(
            self.store, 'task-s4', ['free_auditor:del55_a', 'free_auditor:del55_b'],
            work_order_id='wo-dp-55',
        )
        self.store.append_delivery('del-55', {
            'delivery_id': 'del-55',
            'work_order_id': 'wo-dp-55',
            'attempt': 1,
            'disposition': 'accepted',
            'reason': 'completed with environment mismatch open items',
            'output': {
                'status': 'complete',
                'open_items': ['当前实例缺少对应条件，需要匹配环境后再复测'],
            },
            'artifacts': [],
        })
        empty_dyn = _put_blob(
            self.evidence, 'task-s4', 'ev-dyn-55',
            json.dumps({
                'schema': 'dynamic-verifier/v2',
                'target_ref': 'http://127.0.0.1:9900/',
                'environment_fingerprint': {'instance_id': 'inst-wrong'},
                'verified_vulnerabilities': [],
                'message': 'no dynamically reproduced audited vulnerability',
            }),
        )
        VulnLedgerReducer.ingest_delivery(
            self.store, self.evidence, task_id='task-s4', product_id='prod-s4',
            expert_id='dynamic_prober', delivery_id='del-55',
            artifacts=[{**empty_dyn, 'relative_path': 'dynamic_verification_result.json'}],
        )
        for pid in ('del55_a', 'del55_b'):
            entry = VulnLedgerReducer.get_entry(self.store, 'task-s4', 'free_auditor', pid)
            self.assertEqual(entry.state, STATE_CONDITION_BLOCKED)
            self.assertIn('缺少对应条件', entry.blocking_condition)

        # PortMounter exposes condition_blocked_vulnerabilities in _verified_context.json
        sess_dir = self.tmp / 'sess-mount-cb'
        sess_dir.mkdir()
        mount_port_inputs(self.store, self.evidence, task_id='task-s4', expert_id='dynamic_prober', session_dir=sess_dir)
        ctx = json.loads((sess_dir / 'inputs' / '_verified_context.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(ctx['condition_blocked_count'], 3)

    # ------------------------------------------------------------------
    # 5. Finding 4: parallel_restore excludes readable scripts/templates/configs from unresolved compiled carriers
    # ------------------------------------------------------------------
    def test_05_parallel_restore_separates_scripts_templates_and_configs(self) -> None:
        root = self.tmp / 'restore_in'
        root.mkdir()
        compiled = root / 'app.pyc'
        compiled.write_bytes(b'\x00\x01BYTECODE_CARRIER')
        script = root / 'start.sh'
        script.write_text('#!/bin/sh\necho hi\n', encoding='utf-8')
        jsp = root / 'index.jsp'
        jsp.write_text('<%@ page language="java" %><html>ok</html>\n', encoding='utf-8')
        ftl = root / 'mail.ftl'
        ftl.write_text('Hello ${user}\n', encoding='utf-8')
        xsl = root / 'transform.xsl'
        xsl.write_text('<xsl:stylesheet/>\n', encoding='utf-8')
        shebang_noext = root / 'launcher'
        shebang_noext.write_text('#!/usr/bin/env bash\nrun\n', encoding='utf-8')

        carrier_list = self.tmp / 'carriers.txt'
        carrier_list.write_text(
            '\n'.join(str(p) for p in (compiled, script, jsp, ftl, xsl, shebang_noext)) + '\n',
            encoding='utf-8',
        )
        helper = self.tmp / 'mock_dec.py'
        helper.write_text(
            'import pathlib, sys\n'
            'out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)\n'
            '(out / "app.py").write_text("x = 1\\n", encoding="utf-8")\n',
            encoding='utf-8',
        )
        out_dir = self.tmp / 'restored_code' / 'app'
        loc = out_dir / 'location.json'
        res = subprocess.run(
            [
                sys.executable, str(PARALLEL_RESTORE_SCRIPT),
                '--carrier-list', str(carrier_list),
                '--input-root', str(root),
                '--out-dir', str(out_dir),
                '--artifact-id', 'app',
                '--cmd-template', f'{sys.executable} {helper} {{input}} {{output}}',
                '--location', str(loc),
            ],
            capture_output=True, text=True, check=True,
        )
        summary = json.loads(res.stdout)
        self.assertEqual(summary['already_readable_source_count'], 4)  # .sh, .jsp, .ftl, shebang
        self.assertEqual(summary['non_code_resource_count'], 1)        # .xsl
        self.assertEqual(summary['unresolved_by_kind'], {})
        loc_doc = json.loads(loc.read_text(encoding='utf-8'))
        self.assertEqual(
            loc_doc['carrier_closure'],
            {
                'primary_code_carrier_count': 1,
                'restored_primary_carrier_count': 1,
                'unresolved_primary_carrier_count': 0,
                'unknown_code_carrier_count': 0,
            },
        )

    # ------------------------------------------------------------------
    # 6. Findings 3, 4 & 6: coverage_gaps board, zero-candidate prober block, & history acceptance_kind
    # ------------------------------------------------------------------
    def test_06_port_bus_coverage_gaps_zero_candidate_prober_and_history_provenance(self) -> None:
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer', work_order_id='wo-1',
            capabilities=('container_up', 'http_reachable'),
            summary_meta={'server_address': 'http://127.0.0.1:9900/', 'instance_id': 'inst-pm'},
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='wo-2',
            summary_meta={'detected_stacks': ['java', 'jar']},
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.RESTORED_SOURCE_TREE,
            producer_expert_id='code_restorer', work_order_id='wo-3',
            summary_meta={
                'carrier_closure': {
                    'primary_code_carrier_count': 100,
                    'restored_primary_carrier_count': 95,
                    'unresolved_primary_carrier_count': 5,
                    'unknown_code_carrier_count': 0,
                },
            },
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor', work_order_id='wo-4',
            summary_meta={
                'interface_count': 532,
                'coverage_state': 'partial',
                'open_gaps': ['1102 servlet registrations pending handler expansion'],
                'open_gap_count': 1,
                'unknown_auth_boundary_count': 306,
            },
        )
        # Zero-candidate static bundle -> dynamic_prober MUST NOT activate or be accepted by gate!
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.STATIC_CANDIDATE_BUNDLE,
            producer_expert_id='free_auditor', work_order_id='wo-5',
            summary_meta={'candidate_point_count': 0, 'point_ids': []},
        )

        _bound, missing = resolve_inputs_for_expert(self.store, 'task-s4', 'dynamic_prober')
        self.assertTrue(any('0 verifiable candidate' in m for m in missing), missing)

        dp_prop = ProposedWorkOrder(
            goal='Probe zero candidates', profile_id='dynamic_prober', priority=1,
            acceptance=('Deliver result',), operation='research',
        )
        dp_verdict = gate_dependencies(self.store, 'task-s4', [ProposalVerdict(dp_prop, ACCEPTED, 'ok')])[0]
        self.assertEqual(dp_verdict.disposition, REJECTED)
        self.assertIn('Zero-candidate dynamic_prober', dp_verdict.reason)

        # Record 1 condition-blocked candidate -> appears in coverage_gaps & condition_blocked_board!
        VulnLedgerReducer.record_dynamic_verdict(
            self.store, task_id='task-s4', product_id='prod-s4',
            source_expert_id='free_auditor', point_id='cand-1',
            verdict='condition_blocked', delivery_id='del-cb',
            blocking_condition='needs matching PM container', required_environment='pm-9900',
        )

        view = build_planner_view(self.store, 'task-s4')
        self.assertLess(len(json.dumps(view, ensure_ascii=False).encode('utf-8')), MAX_PLANNER_VIEW_BYTES)
        gap_types = {g['type'] for g in view['coverage_gaps']}
        self.assertEqual(
            gap_types,
            {'interface_coverage', 'auth_boundary_attribute', 'restoration_carriers', 'verification_condition'},
        )
        self.assertEqual(view['completed_audits'], {'free_auditor': 0})
        self.assertEqual(view['condition_blocked_board'][0]['key'], 'free_auditor:cand-1')
        self.assertIn('inst-pm', view['surface_cursor']['runtime_instance'])

        # Compact role_lines preserves new fields and stays < 12 KiB
        ws = self.tmp / 'kb_ws'
        ws.mkdir()
        mount_rep = KnowledgeSupply(workspace=ws).mount_report(product_id='default')
        line = role_lines(mount_rep, [e['expert_id'] for e in mount_rep['experts']],
                          store=self.store, task_id='task-s4')[0]
        self.assertLess(len(line.encode('utf-8')), MAX_PLANNER_VIEW_BYTES)
        compact = json.loads(line.removeprefix('port_planner_view: '))
        self.assertIn('coverage_gaps', compact)
        self.assertIn('condition_blocked_board', compact)
        self.assertIn('completed_audits', compact)

        # history.accepted_records exposes distinct acceptance_kind values
        for idx, (wid, del_id, extras) in enumerate((
            ('wo-h1', 'del-1', {'review_coverage': [{'item_id': 'g1', 'verdict': 'met'}], 'reason': 'reviewed'}),
            ('wo-h2', 'del-2', {'reason': 'accepted_with_gaps partial-usable'}),
            ('wo-h3', 'del-3', {'reason': 'zero-positive fast-pass'}),
            ('wo-h4', 'del-4', {'reason': 'L0 machine check passed'}),
        ), 1):
            self.store.create_work_order(WorkOrder(
                wid, 'task-s4', f'goal {idx}', ('done',), 'api_extractor',
                status=statuses.COMPLETED, attempts=1, operation='research',
            ))
            self.store.append_delivery(del_id, {
                'delivery_id': del_id, 'work_order_id': wid, 'session_id': f'sess-{idx}',
                'attempt': 1, 'disposition': 'accepted', 'output': {'findings': []},
                'artifacts': [], **extras,
            })
        recs = {r['work_order_id']: r['acceptance_kind'] for r in accepted_records(self.store, 'task-s4')}
        self.assertEqual(recs['wo-h1'], 'independently_reviewed')
        self.assertEqual(recs['wo-h2'], 'accepted_with_gaps')
        self.assertEqual(recs['wo-h3'], 'zero_positive_fast_pass')
        self.assertEqual(recs['wo-h4'], 'machine_only')

    # ------------------------------------------------------------------
    # 7. Finding 5: shared lock for static plumb_lab_run, prompt fix, enum repair, auth_precondition
    # ------------------------------------------------------------------
    def test_07_tool_runtime_concurrency_prompt_and_enum_format_repair(self) -> None:
        # (A) _effective_effect promotes static & dynamic_prober plumb_lab_run to PRIVATE_PROCESSING
        #     while keeping deployment_engineer exclusive (SHARED_OR_UNKNOWN)!
        for wid, eid, stage, expected_cls in (
            ('wo-fa', 'free_auditor', 'dag:static', PRIVATE_PROCESSING),
            ('wo-api', 'api_extractor', 'lab:static', PRIVATE_PROCESSING),
            ('wo-dp', 'dynamic_prober', 'dag:verify', PRIVATE_PROCESSING),
            ('wo-dep', 'deployment_engineer', 'lab:environment:deployment', SHARED_OR_UNKNOWN),
        ):
            self.store.create_work_order(WorkOrder(
                wid, 'task-s4', 'run', ('done',), eid, status=statuses.RUNNING,
                operation='research', research_stage=stage,
            ))
            sess_id = f'sess-{wid}'
            self.store.create_session(Session(sess_id, wid, 'task-s4', 'expert', status=statuses.SESSION_RUNNING))
            host = object.__new__(HostTools)
            host.store = self.store
            req = SimpleNamespace(task_id='task-s4', session_dir=str(self.tmp / sess_id))
            owner = LabCallContext('task-s4', wid, 'agent-1', sess_id)
            eff = host._effective_effect(req, 'plumb_lab_run', {'command': 'python3 work/scan.py'}, owner)
            self.assertEqual(eff.classification, expected_cls, eid)
            self.assertEqual(eff.requires_exclusive_node, expected_cls == SHARED_OR_UNKNOWN, eid)

        # (B) Obsolete prereq-spam wording removed from tool_runtime.py
        tr_source = (Path(__file__).resolve().parents[1] / 'src/plumb/service/tool_runtime.py').read_text(encoding='utf-8')
        self.assertNotIn('Do not use shell status predicates to obtain these fixed diagnostics', tr_source)
        self.assertIn('use plumb_lab_run directly instead of repeatedly calling plumb_prerequisite_request', tr_source)

        # (C) Closed-vocabulary enum mismatch routes to format_repair instead of contract_rejected!
        wo_enum = WorkOrder('wo-enum', 'task-s4', 'audit', ('c1 text',), 'vuln_code_exec',
                            status=statuses.RUNNING, operation='research')
        self.store.create_work_order(wo_enum)
        sess_orig = Session('sess-enum-1', 'wo-enum', 'task-s4', 'expert',
                            delivery_contract_version=3, logical_delivery_id='sess-enum-1',
                            delivery_round=1, format_revision=0,
                            acceptance_items=({'id': 'c1', 'text': 'c1 text'},))
        self.store.create_session(sess_orig)
        orig_out = {
            'work_order_id': 'wo-enum',
            'status': 'complete',
            'findings': ['checked routes'],
            'goal_coverage': [{'criterion_id': 'c1', 'verdict': 'met', 'evidence_ref': ['obs-1'], 'reason': 'done'}],
            'open_items': [],
            'evidence_produced': [],
            'material_dependencies': [],
            'exit_gate_coverage': [{
                'gate_id': 'gate-1', 'item_id': 'g1', 'verdict': 'passed',  # non-canonical enum typo!
                'reason': 'checked', 'evidence_refs': ['obs-1'], 'artifact_paths': [],
            }],
            'artifacts': [],
            'artifact_refs': [],
            'external_input_requests': [],
            'runtime_prerequisite_gaps': [{
                'gap_id': 'gap-1', 'condition_kind': 'missing_component',  # non-canonical enum typo!
                'target_instance_ref': 'target', 'observed_state': 'absent',
                'criterion_ids': [], 'exit_gate_item_ids': [], 'evidence_refs': ['obs-1'],
                'suggested_owner_expert_id': 'deployment_engineer',
                'minimum_unlock_condition': 'enable component',
            }],
            'host_control_waits': [],
        }
        self.evidence.put('task-s4', 'sess-enum-1-final', json.dumps(orig_out).encode('utf-8'), kind='session_final_raw')
        diags = [
            {'path': '$.exit_gate_coverage[0].verdict', 'code': 'enum', 'message': 'invalid verdict'},
            {'path': '$.runtime_prerequisite_gaps[0].condition_kind', 'code': 'enum', 'message': 'invalid kind'},
        ]
        state = record_format_failure(
            self.store, self.evidence, sess_orig,
            SimpleNamespace(output=orig_out, output_error=None, final_text=json.dumps(orig_out), stop_reason=None),
            diags,
        )
        self.assertEqual(state['state'], 'pending')

        repaired_out = json.loads(json.dumps(orig_out))
        repaired_out['exit_gate_coverage'][0]['verdict'] = 'met'
        repaired_out['runtime_prerequisite_gaps'][0]['condition_kind'] = 'missing_listener'
        sess_rep = Session('sess-enum-2', 'wo-enum', 'task-s4', 'expert',
                           delivery_contract_version=3, logical_delivery_id='sess-enum-1',
                           delivery_round=1, format_revision=1, repair_of_session_id='sess-enum-1')
        self.assertIsNone(
            repair_content_problem(
                self.evidence, sess_rep,
                SimpleNamespace(output=repaired_out, output_error=None, submission_provenance=None),
                store=self.store, allow_empty_artifacts=True,
            )
        )
        # Tampering with findings during enum repair is still strictly rejected!
        tampered = json.loads(json.dumps(repaired_out))
        tampered['findings'] = ['invented finding']
        self.assertIsNotNone(
            repair_content_problem(
                self.evidence, sess_rep,
                SimpleNamespace(output=tampered, output_error=None, submission_provenance=None),
                store=self.store, allow_empty_artifacts=True,
            )
        )

        # (D) auth_precondition alias normalization
        self.assertEqual(normalize_auth_precondition('unauth'), 'anonymous')
        self.assertEqual(normalize_auth_precondition('authenticated'), 'user')
        self.assertIn(normalize_auth_precondition('unauth'), AUTH_PRECONDITIONS)

    # ------------------------------------------------------------------
    # 8. Finding 6: incremental audit gate, no zero-vuln chain_analyst, timely report_writer
    # ------------------------------------------------------------------
    def test_08_incremental_audit_gate_zero_vuln_chain_and_timely_report_writer(self) -> None:
        # Verify new optional input slots on api_extractor and report_writer
        api_slots = {s.name: s.port_type for s in get_expert_contract('api_extractor').inputs}
        self.assertEqual(api_slots.get('runtime_env'), PortType.RUNTIME_ENV_STATE)
        rep_slots = {s.name: s.port_type for s in get_expert_contract('report_writer').inputs}
        self.assertEqual(rep_slots.get('route_registry'), PortType.ROUTE_REGISTRY)
        self.assertEqual(rep_slots.get('dynamic_results'), PortType.DYNAMIC_VERIFICATION_SET)
        self.assertEqual(rep_slots.get('runtime_env'), PortType.RUNTIME_ENV_STATE)

        # Seed pipeline up through 0-confirmed dynamic verification
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.RUNTIME_ENV_STATE,
            producer_expert_id='deployment_engineer', work_order_id='wo-1',
            capabilities=('container_up', 'http_reachable'),
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.EXTRACTED_TREE,
            producer_expert_id='extractor', work_order_id='wo-2',
            capabilities=('source_readable',), summary_meta={'detected_stacks': ['python']},
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.ROUTE_REGISTRY,
            producer_expert_id='api_extractor', work_order_id='wo-3',
            summary_meta={'interface_count': 20},
        )
        wo_fa = WorkOrder('wo-4', 'task-s4', 'Round 1 free audit', ('done',), 'free_auditor',
                          status=statuses.COMPLETED, attempts=1, operation='research')
        self.store.create_work_order(wo_fa)
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.STATIC_CANDIDATE_BUNDLE,
            producer_expert_id='free_auditor', work_order_id='wo-4',
            summary_meta={'candidate_point_count': 1, 'point_ids': ['p1']},
        )
        VulnLedgerReducer.record_dynamic_verdict(
            self.store, task_id='task-s4', product_id='prod-s4',
            source_expert_id='free_auditor', point_id='p1',
            verdict='not_reproduced', delivery_id='del-dp',
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.DYNAMIC_VERIFICATION_SET,
            producer_expert_id='dynamic_prober', work_order_id='wo-5',
            summary_meta={'exists_count': 0, 'verified_keys': []},
        )
        publish_packet(
            self.store, task_id='task-s4', port_type=PortType.VALIDATED_VULN_REGISTRY,
            producer_expert_id='dynamic_prober', work_order_id='wo-5',
            summary_meta={'exists_count': 0, 'verified_keys': []},
        )

        # (A) spine_next MUST recommend report_writer (NOT chain_analyst) when 0 vulns confirmed!
        view = build_planner_view(self.store, 'task-s4')
        self.assertEqual(view['spine_next'], ['report_writer'])

        # (B) gate_dependencies MUST reject chain_analyst when 0 confirmed vulns exist!
        ch_prop = ProposedWorkOrder(
            goal='Build chains with 0 confirmed vulns', profile_id='chain_analyst',
            priority=1, acceptance=('Deliver chains',), operation='research',
        )
        ch_verdict = gate_dependencies(self.store, 'task-s4', [ProposalVerdict(ch_prop, ACCEPTED, 'ok')])[0]
        self.assertEqual(ch_verdict.disposition, REJECTED)
        self.assertIn('Zero-confirmed chain_analyst', ch_verdict.reason)

        # (C) Re-dispatching completed free_auditor WITHOUT independent_reason is REJECTED!
        dup_fa = ProposedWorkOrder(
            goal='Round 2 free audit', profile_id='free_auditor',
            priority=1, acceptance=('Deliver bundle',), operation='research',
        )
        v_dup = gate_dependencies(self.store, 'task-s4', [ProposalVerdict(dup_fa, ACCEPTED, 'ok')])[0]
        self.assertEqual(v_dup.disposition, REJECTED)
        self.assertEqual(v_dup.field, 'independent_reason')
        self.assertIn('uncovered incremental delta scope', v_dup.reason)

        # (D) Supplying explicit independent_reason stating incremental delta scope is ACCEPTED!
        delta_fa = ProposedWorkOrder(
            goal='Round 2 free audit on newly exposed JSP handlers',
            profile_id='free_auditor', priority=1, acceptance=('Deliver bundle',),
            operation='research',
            independent_reason='Round 1 covered JAX-RS only; Round 2 covers 212 JSP/Servlet mappings.',
        )
        v_delta = gate_dependencies(self.store, 'task-s4', [ProposalVerdict(delta_fa, ACCEPTED, 'ok')])[0]
        self.assertEqual(v_delta.disposition, ACCEPTED, v_delta.reason)


if __name__ == '__main__':
    unittest.main()
