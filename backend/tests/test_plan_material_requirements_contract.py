"""The Lead's natural contract and wire schema agree on material_requirements."""

from types import SimpleNamespace
import unittest

from plumb.contracts.plan import plan_defaults
from plumb.kernel.delivery_validation import schema_problems
from plumb.workflow.conductor.lead_format import lead_schema
from plumb.workflow.conductor.lead_taskpack import _plan_contract_lines


PROPOSAL = {
    'goal': 'Audit an authorized target',
    'profile_id': 'vuln_code_exec',
    'priority': 1,
    'acceptance': ['Produce a bounded conclusion'],
    'targets': [],
    'operation': 'research',
    'purpose': 'static',
    'work_order_id': '',
    'independent_reason': 'Independent expertise',
    'depends_on': [],
    'replacement_of': '',
    'replacement_reason': '',
    'rebind_dependents': [],
    'production_kind': 'analysis',
}

BASE = {
    'next_work_orders': [PROPOSAL],
    'stop_recommendation': False,
    'progress_narrative': '',
    'input_resolutions': [],
    'repair_resolutions': [],
    'gap_assignments': [],
    'materials_index': None,
}


class PlanMaterialRequirementsContractTest(unittest.TestCase):
    def test_lead_prompt_routes_by_typed_port_readiness(self):
        grant = {'deployment_policy': {'version': 3}}
        lines = '\n'.join(_plan_contract_lines(grant))
        self.assertIn('port_planner_view', lines)
        self.assertIn('expert_id is accepted as an alias for profile_id', lines)

    def test_lead_prompt_keeps_boilerplate_fields_optional(self):
        grant = {'deployment_policy': {'version': 3}}
        lines = '\n'.join(_plan_contract_lines(grant))
        self.assertIn('material_requirements', lines)
        self.assertIn('default cleanly when omitted', lines)

    def test_plan_defaults_replaces_strict_wire_noise_without_changing_claims(self):
        session = SimpleNamespace(delivery_contract_version=4)
        proposal = PROPOSAL | {
            'material_requirements': [{
                'request_id': '',
                'source_refs': ['task-target:task-1'],
                'criterion_ids': [PROPOSAL['acceptance'][0]],
                'source_scope': ['/authorized/source'],
                'representation': 'files',
                'coverage': [['one', 'two'], 'three'],
                'access': 'direct',
                'replaces_dependency': None,
            }],
        }
        body = BASE | {
            'next_work_orders': [proposal],
            'environment_responsibilities': [],
            'runtime_gap_resolutions': [],
            'findings': [],
        }
        normalized = plan_defaults(body)
        self.assertNotIn('findings', normalized)
        self.assertEqual(normalized['next_work_orders'][0]['material_requirements'][0]['coverage'],
                         ['one', 'two', 'three'])
        self.assertNotIn('replaces_dependency',
                         normalized['next_work_orders'][0]['material_requirements'][0])
        self.assertEqual(schema_problems(normalized, lead_schema(session)), [])

        unsupported = dict(BASE | {'next_work_orders': [PROPOSAL | {
            'material_requirements': [{'coverage': [{'name': 'not text'}]}]
        }]})
        self.assertNotEqual(schema_problems(unsupported, lead_schema(session)), [])

    def test_current_schema_accepts_omitted_or_empty_material_requirements(self):
        session = SimpleNamespace(delivery_contract_version=4)
        schema = lead_schema(session)
        valid = plan_defaults(BASE | {'next_work_orders': [PROPOSAL | {'material_requirements': []}]})
        self.assertEqual(schema_problems(valid, schema), [])

        omitted = plan_defaults(dict(BASE))
        self.assertEqual(schema_problems(omitted, schema), [])
        self.assertEqual(omitted['next_work_orders'][0]['material_requirements'], [])


    def test_exhausted_wire_noise_rejection_is_reassessed_from_original_output(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace

        from plumb.kernel.records import Session
        from plumb.persistence.evidence_store import EvidenceStore
        from plumb.workflow.conductor.plan_correction import _wire_noise_rejection_resolved

        proposal = PROPOSAL | {'material_requirements': [{'request_id': '',
            'source_refs': ['task-target:task-1'], 'criterion_ids': [],
            'source_scope': [], 'representation': 'files',
            'coverage': [['one', 'two']], 'access': 'direct',
            'replaces_dependency': None}]}
        body = BASE | {'next_work_orders': [proposal],
                       'environment_responsibilities': [], 'runtime_gap_resolutions': []}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = EvidenceStore(root / 'evidence')
            evidence.put('task-1', 'lead-99-final',
                         json.dumps(body, ensure_ascii=False).encode(), kind='session_final_raw')
            session = Session('lead-99', '', 'task-1', 'lead', delivery_contract_version=4)
            store = SimpleNamespace(
                _repo=SimpleNamespace(path=root / 'plumb.db'),
                load_session=lambda session_id: SimpleNamespace(
                    record=Session.from_dict(session.as_dict()) if session_id == 'lead-99' else None,
                    revision=0),
            )
            state = {'session_id': 'lead-99', 'diagnostics': schema_problems(
                plan_defaults(body, normalize_wire=False), lead_schema(session, compatibility=True))}
            self.assertTrue(_wire_noise_rejection_resolved(store, 'task-1', state))

            body['next_work_orders'][0]['material_requirements'][0]['coverage'] = [{}]
            evidence.put('task-1', 'lead-100-final',
                         json.dumps(body, ensure_ascii=False).encode(), kind='session_final_raw')
            second = Session('lead-100', '', 'task-1', 'lead', delivery_contract_version=4)
            store.load_session = lambda session_id: SimpleNamespace(
                record=Session.from_dict(second.as_dict()),
                revision=0) if session_id == 'lead-100' else None
            state['session_id'] = 'lead-100'
            self.assertFalse(_wire_noise_rejection_resolved(store, 'task-1', state))

    def test_task46_regression_omitted_request_id_and_progress_note_pass_schema_and_from_dict(self):
        import json
        import tempfile
        from pathlib import Path

        from plumb.contracts.plan import Plan
        from plumb.kernel.records import Session
        from plumb.persistence.evidence_store import EvidenceStore
        from plumb.workflow.conductor.lead_format import judge_lead_format
        from plumb.workflow.conductor.plan_correction import _wire_noise_rejection_resolved

        def _order(profile_id, goal, criterion):
            return {
                'goal': goal,
                'profile_id': profile_id,
                'priority': '1',
                'acceptance': [criterion],
                'targets': [],
                'operation': 'research',
                'purpose': 'static',
                'work_order_id': None,
                'independent_reason': '',
                'depends_on': [],
                'replacement_of': None,
                'replacement_reason': None,
                'rebind_dependents': [],
                'production_kind': 'analysis',
                'material_requirements': [{
                    'source_refs': ['task-target:task-46'],
                    'criterion_ids': [criterion],
                    'source_scope': ['/home/product/akana-api-platform'],
                    'representation': 'files',
                    'access': 'direct',
                    'replaces_dependency': None,
                }],
            }

        raw_plan = {
            'next_work_orders': [
                _order('extractor', 'Unpack akana packages', 'Deliver extracted manifest'),
                _order('predeploy_planner', 'Plan deployment', 'Deliver predeploy recipe'),
                _order('deployment_engineer', 'Deploy target', 'Deliver readiness verification'),
                _order('intel_scout', 'Survey known CVEs', 'Deliver historical catalog'),
            ],
            'stop_recommendation': 'false',
            'progress_note': '首波并行启动提取、预部署与情报盘点。',
        }
        session = Session('lead-176', '', 'task-46', 'lead', delivery_contract_version=4)
        normalized = plan_defaults(raw_plan)
        self.assertEqual(schema_problems(normalized, lead_schema(session, compatibility=True)), [])
        self.assertEqual(normalized['progress_narrative'], '首波并行启动提取、预部署与情报盘点。')
        self.assertNotIn('progress_note', normalized)
        for item in normalized['next_work_orders']:
            self.assertEqual(item['priority'], 1)
            self.assertEqual(item['material_requirements'][0]['request_id'], '')
            self.assertEqual(item['material_requirements'][0]['coverage'], [])

        # Judge and Plan.from_dict must agree on the exact same raw provider output.
        result = SimpleNamespace(output=raw_plan, output_error=None, stop_reason='')
        self.assertIsNone(judge_lead_format(None, None, session, result))
        parsed = Plan.from_dict(raw_plan)
        self.assertEqual(len(parsed.next_work_orders), 4)
        self.assertEqual(parsed.progress_narrative, '首波并行启动提取、预部署与情报盘点。')
        self.assertFalse(parsed.stop_recommendation)
        self.assertEqual(parsed.next_work_orders[0].material_requirements[0]['request_id'], '')

        # Mutually exclusive reverse direction: request_id set, source_refs omitted.
        by_request = {
            'next_work_orders': [{
                'profile_id': 'code_restorer',
                'goal': 'Restore decompiled source',
                'acceptance': ['Produce restored source tree'],
                'material_requirements': [{
                    'request_id': 'prereq-1',
                    'criterion_ids': ['Produce restored source tree'],
                    'source_scope': ['/home/product/akana-api-platform'],
                    'representation': 'source_text',
                    'access': 'complete',
                }],
            }],
            'progress_narrative': 'Continuing restoration.',
            'progress_note': 'Waiting on prereq-1.',
        }
        self.assertEqual(schema_problems(plan_defaults(by_request), lead_schema(session, compatibility=True)), [])
        parsed_req = Plan.from_dict(by_request)
        self.assertEqual(parsed_req.next_work_orders[0].material_requirements[0]['source_refs'], [])
        self.assertEqual(parsed_req.next_work_orders[0].material_requirements[0]['coverage'], [])
        self.assertIn('Continuing restoration.', parsed_req.progress_narrative)
        self.assertIn('Waiting on prereq-1.', parsed_req.progress_narrative)

        # Persisted exhausted wire rejection from pre-fix lead-176 is recognized as resolved.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = EvidenceStore(root / 'evidence')
            evidence.put('task-46', 'lead-176-final',
                         json.dumps(raw_plan, ensure_ascii=False).encode(), kind='session_final_raw')
            store = SimpleNamespace(
                _repo=SimpleNamespace(path=root / 'plumb.db'),
                load_session=lambda sid: SimpleNamespace(
                    record=Session.from_dict(session.as_dict()) if sid == 'lead-176' else None,
                    revision=0),
            )
            old_diags = schema_problems(
                plan_defaults(raw_plan, normalize_wire=False),
                lead_schema(session, compatibility=True),
            )
            self.assertTrue(any(row['path'] == '$.progress_note' for row in old_diags))
            self.assertTrue(any(row['path'].endswith('.request_id') for row in old_diags))
            state = {'session_id': 'lead-176', 'diagnostics': old_diags}
            self.assertTrue(_wire_noise_rejection_resolved(store, 'task-46', state))

    def test_lead_rejection_compacts_anyof_noise_and_routes_unknown_field_to_replan(self):
        import tempfile
        from pathlib import Path

        from plumb.kernel.records import Session, Task
        from plumb.kernel.store import KernelStore
        from plumb.persistence.repository import Repository
        from plumb.workflow.conductor.lead_format import compact_plan_diagnostics, judge_lead_format
        from plumb.workflow.conductor.plan_correction import correction_brief, record_plan_problem

        session = Session('lead-10', '', 'task-1', 'lead', delivery_contract_version=4)
        missing_scope = {
            'next_work_orders': [{
                'profile_id': 'extractor',
                'goal': 'Inspect package',
                'acceptance': ['Deliver inventory'],
                'material_requirements': [{
                    'source_refs': ['task-target:task-1'],
                    'criterion_ids': ['Deliver inventory'],
                    'representation': 'files',
                    'access': 'direct',
                }],
            }],
            'progress_narrative': 'Starting.',
        }
        verdict = judge_lead_format(
            None, None, session,
            SimpleNamespace(output=missing_scope, output_error=None, stop_reason=''),
        )
        self.assertIsNotNone(verdict)
        self.assertTrue(verdict['replan'])
        self.assertNotIn('alternatives', verdict['reason'])
        self.assertNotIn('unknown_field', verdict['reason'])
        self.assertEqual(
            verdict['diagnostics'],
            [{'path': '$.next_work_orders[0].material_requirements[0].source_scope', 'code': 'required'}],
        )

        # Unrecognized top-level field must route to bounded replan (never impossible format-only repair).
        bad_key = {
            'next_work_orders': [PROPOSAL],
            'progress_narrative': 'Starting.',
            'invented_extra_field': 'not allowed',
        }
        verdict_unknown = judge_lead_format(
            None, None, session,
            SimpleNamespace(output=bad_key, output_error=None, stop_reason=''),
        )
        self.assertIsNotNone(verdict_unknown)
        self.assertTrue(verdict_unknown['replan'])
        self.assertEqual(
            verdict_unknown['diagnostics'],
            [{'path': '$.invented_extra_field', 'code': 'unknown_field'}],
        )

        # Compact feedback payload strips legacy anyOf alternatives and adds targeted guidance.
        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'p', 'goal', 'scope', 'simulation_only'))
            raw_anyof = [
                {
                    'path': '$.next_work_orders[0]',
                    'code': 'anyOf',
                    'alternatives': [
                        [{'path': '$.next_work_orders[0].material_requirements[0].source_scope', 'code': 'required'}],
                        [{'path': '$.next_work_orders[0].priority', 'code': 'unknown_field'}],
                    ],
                },
                {'path': '$.next_work_orders[0].material_requirements[0].source_scope', 'code': 'required'},
                {'path': '$.invented_extra_field', 'code': 'unknown_field'},
            ]
            self.assertEqual(len(compact_plan_diagnostics(raw_anyof)), 2)
            record_plan_problem(
                store, 'task-1', 'lead-10',
                'Planning protocol rejected: raw', {}, 0, diagnostics=raw_anyof,
            )
            feedback = correction_brief(store, 'task-1')
            self.assertNotIn('alternatives', feedback)
            self.assertNotIn('"priority"', feedback)
            self.assertIn('Remove every unknown_field key', feedback)
            self.assertIn('Omit material_requirements', feedback)
            self.assertIn('Planning source_scope candidates:', feedback)

    def test_assessment_diagnostics_uses_normalized_defaults_and_codex_avoids_duplicate_agents(self):
        import tempfile
        from pathlib import Path

        from plumb.executor.codex import _compose_prompt
        from plumb.kernel.records import Session
        from plumb.workflow.conductor.lead_format import judge_lead_format

        session = Session('lead-11', '', 'task-1', 'lead', delivery_contract_version=4)
        compact_with_assessment = {
            'next_work_orders': [PROPOSAL],
            'progress_narrative': 'Assessed advice.',
            'input_assessments': [{
                'input_id': 'in-1',
                'disposition': 'accepted',
                'reason': 'Useful target focus.',
                'next_step': 'Audit the endpoint.',
            }],
        }
        self.assertIsNone(judge_lead_format(
            None, None, session,
            SimpleNamespace(output=compact_with_assessment, output_error=None, stop_reason=''),
            input_ids=('in-1',),
        ))

        with tempfile.TemporaryDirectory() as directory:
            session_dir = Path(directory)
            agents_text = '---\nexpert_id: "conductor"\n---\nUnique conductor dossier text.'
            (session_dir / 'AGENTS.md').write_text(agents_text, encoding='utf-8')
            embedded = f'TaskPack header\nConductor dossier (AGENTS.md):\n{agents_text}\n'
            composed = _compose_prompt(session_dir, embedded)
            self.assertEqual(composed.count('Unique conductor dossier text.'), 1)

    def test_task_dispatchable_roster_matches_goal_mode_and_rejects_nonstring_progress_note(self):
        from plumb.contracts.research_experts import task_dispatchable_roster
        from plumb.workflow.conductor.goal import REVIEWER

        report = {
            'experts': [
                {'expert_id': 'conductor'},
                {'expert_id': 'extractor'},
                {'expert_id': 'vuln_code_exec'},
                {'expert_id': REVIEWER},
                {'expert_id': 'review_falsifier'},
            ]
        }
        goal_roster = task_dispatchable_roster(
            report,
            goal='/home/product/example-product',
            goal_criteria=('produce unauth rce',),
            goal_reviewer=REVIEWER,
        )
        self.assertIn('extractor', goal_roster)
        self.assertIn('review_falsifier', goal_roster)
        self.assertNotIn('conductor', goal_roster)
        # Sprint 3: review_attack_validator is retained for DAG blind-replay in goal_mode too.
        self.assertIn(REVIEWER, goal_roster)

        session = SimpleNamespace(delivery_contract_version=4)
        bad_note = dict(BASE | {'progress_note': {'nested': 'bad'}})
        problems = schema_problems(plan_defaults(bad_note), lead_schema(session, compatibility=True))
        self.assertIn({'path': '$.progress_note', 'code': 'unknown_field'}, problems)

    def test_round2_both_request_id_and_source_refs_reports_all_orders_with_concrete_example(self):
        from plumb.contracts.material_requirement import MATERIAL_REQUIREMENT_SCHEMA
        from plumb.contracts.plan import Plan

        self.assertIn('request_id', MATERIAL_REQUIREMENT_SCHEMA.get('description', ''))
        self.assertIn('"request_id": ""', MATERIAL_REQUIREMENT_SCHEMA.get('description', ''))
        self.assertIn('Never invent a request_id', MATERIAL_REQUIREMENT_SCHEMA.get('description', ''))

        bad_orders = []
        for idx in range(4):
            criterion = f'Deliver output {idx}'
            bad_orders.append({
                'profile_id': 'extractor',
                'goal': f'Goal {idx}',
                'priority': 1,
                'acceptance': [criterion],
                'material_requirements': [{
                    'request_id': f'invented-{idx}',
                    'source_refs': ['task-target:task-46'],
                    'criterion_ids': [criterion],
                    'source_scope': ['/home/product/akana-api-platform'],
                    'representation': 'files',
                    'coverage': [],
                    'access': 'direct',
                }],
            })
        with self.assertRaises(ValueError) as raised:
            Plan.from_dict({'next_work_orders': bad_orders, 'progress_narrative': 'Round 2'})
        message = str(raised.exception)
        self.assertIn('keep both keys and leave the unused one empty', message)
        self.assertIn('"request_id": ""', message)
        self.assertIn('Never invent a request_id', message)
        self.assertIn('"material_requirements": []', message)
        paths = [diag['path'] for diag in getattr(raised.exception, 'diagnostics', ())]
        self.assertEqual(
            paths,
            [f'$.next_work_orders[{i}].material_requirements[0]' for i in range(4)],
        )

    def test_protocol_retry_limits_allow_at_least_ten_corrections(self):
        import tempfile
        from pathlib import Path

        from plumb.kernel.format_recovery import MAX_REPAIRS
        from plumb.kernel.records import Task
        from plumb.kernel.store import KernelStore
        from plumb.persistence.repository import Repository
        from plumb.workflow.conductor.plan_correction import (
            MAX_PLAN_CORRECTIONS, claim_correction, correction_block_reason,
            correction_pending, record_plan_problem,
        )
        from plumb.workflow.conductor.tool_protocol_recovery import MAX_TOOL_PROTOCOL_REPAIRS

        self.assertGreaterEqual(MAX_PLAN_CORRECTIONS, 10)
        self.assertGreaterEqual(MAX_REPAIRS, 10)
        self.assertGreaterEqual(MAX_TOOL_PROTOCOL_REPAIRS, 10)

        with tempfile.TemporaryDirectory() as directory:
            store = KernelStore(Repository(Path(directory) / 'store.db'))
            store.create_task(Task('task-1', 'p', 'goal', 'scope', 'simulation_only'))
            # Initial rejection creates pending correction (attempts=0).
            record_plan_problem(store, 'task-1', 'lead-0', 'bad plan', {}, 0)
            for attempt in range(1, MAX_PLAN_CORRECTIONS):
                self.assertTrue(correction_pending(store, 'task-1'))
                self.assertEqual(correction_block_reason(store, 'task-1'), '')
                claim_correction(store, 'task-1', f'lead-{attempt}')
                reason = record_plan_problem(store, 'task-1', f'lead-{attempt}', 'still bad', {}, 0)
                self.assertNotIn('planning_protocol_blocked', reason)
            # Final 10th correction attempt exhausts the limit.
            self.assertTrue(correction_pending(store, 'task-1'))
            claim_correction(store, 'task-1', f'lead-{MAX_PLAN_CORRECTIONS}')
            final_reason = record_plan_problem(
                store, 'task-1', f'lead-{MAX_PLAN_CORRECTIONS}', 'still bad', {}, 0,
            )
            self.assertIn('planning_protocol_blocked', final_reason)
            self.assertFalse(correction_pending(store, 'task-1'))
            self.assertIn('planning_protocol_blocked', correction_block_reason(store, 'task-1'))


if __name__ == '__main__':
    unittest.main()
