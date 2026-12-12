"""Conductor's product-wide material index must stay a compact, machine-valid pointer ledger."""

import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from plumb.kernel.artifact_validation import artifact_content_problem
from plumb.kernel.expert_policy import expert_policy
from plumb.contracts.plan import (
    MATERIAL_INDEX_ENTRY_SCHEMA, PLAN_OUTPUT_SCHEMA, Plan, ProposedWorkOrder,
)
from plumb.material_index import MATERIAL_NOTE_MAX_CHARS, materials_index_problem
from plumb.kernel.delivery_validation import schema_problems
from plumb.kernel.ids import IdSequencer
from plumb.kernel.product_material_index import (
    ProductMaterialIndexMissing, product_material_catalog, product_material_index_provenance_problem,
    product_material_index_problem, publish_product_material_index, requires_product_material_index,
    requires_runtime_environment, runtime_environment_problem,
    requires_static_analysis_baselines, static_analysis_baseline_problem,
    render_material_index_markdown)
from plumb.workflow.conductor.loop import ConductorLoop
from plumb.workflow.conductor.material_index import (
    lead_material_index_plan_problem as _lead_material_index_plan_problem, publish_lead_material_index,
)
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.session_context import prepare_context
from plumb.kernel.store import KernelStore
from plumb.persistence.repository import Repository
from plumb.persistence.evidence_store import EvidenceStore


VALID = {
    'version': 1,
    'product_id': 'akana-api-platform',
    'entries': [{
        'key': 'restored_source_root',
        'name': '完整还原源码',
        'type': 'source_tree',
        'status': 'available',
        'absolute_path': '/home/product/task-47/sessions/sess-593/out/restored_code/akana/src',
        'source': {'task_id': 'task-47', 'work_order_id': 'wo-381', 'session_id': 'sess-593',
                   'delivery_id': 'del-1', 'artifact_ref': 'ar-index'},
        'note': '',
        'evidence_refs': ['ar:restored-location'],
    }],
}

_BASELINE = {
    'version': 1,
    'product_id': 'akana-api-platform',
    'entries': [
        {
            'key': 'accepted_attack_surface',
            'name': 'accepted attack surface inventory',
            'type': 'attack_surface',
            'status': 'available',
            'absolute_path': '/home/product/task-47/sessions/sess-593/out/attack_surface.md',
            'source': {'task_id': 'task-47', 'work_order_id': 'wo-381', 'session_id': 'sess-593',
                       'delivery_id': 'del-1', 'artifact_ref': 'ar-surface'},
            'note': '', 'evidence_refs': ['ar-surface'],
        },
        {
            'key': 'accepted_interface_inventory',
            'name': 'accepted interface inventory',
            'type': 'interface_inventory',
            'status': 'available',
            'absolute_path': '/home/product/task-47/sessions/sess-593/out/interfaces.csv',
            'source': {'task_id': 'task-47', 'work_order_id': 'wo-381', 'session_id': 'sess-593',
                       'delivery_id': 'del-1', 'artifact_ref': 'ar-interfaces'},
            'note': '', 'evidence_refs': ['ar-interfaces'],
        },
    ],
}

STATIC_VALID = {
    'version': 1,
    'product_id': VALID['product_id'],
    'entries': VALID['entries'] + _BASELINE['entries'],
}

_RUNTIME_ENTRY = {
    'key': 'canonical_runtime_environment',
    'name': 'accepted runtime environment binding',
    'type': 'runtime_environment',
    'status': 'available',
    'absolute_path': '/home/product/task-47/sessions/sess-593/out/env_state.json',
    'source': {'task_id': 'task-47', 'work_order_id': 'wo-381', 'session_id': 'sess-593',
               'delivery_id': 'del-1', 'artifact_ref': 'ar-runtime'},
    'note': '', 'evidence_refs': ['ar-runtime'],
}

RUNTIME_VALID = {
    'version': 1,
    'product_id': VALID['product_id'],
    'entries': VALID['entries'] + _BASELINE['entries'] + [_RUNTIME_ENTRY],
}


def accepted_artifacts():
    return [{'relative_path': 'materials_index.json', 'artifact_ref': 'ar-index',
             'evidence_refs': ['ar:restored-location']},
            {'relative_path': 'attack_surface.md', 'artifact_ref': 'ar-surface'},
            {'relative_path': 'interfaces.csv', 'artifact_ref': 'ar-interfaces'},
            {'relative_path': 'env_state.json', 'artifact_ref': 'ar-runtime'}]


class FakeEvidence:
    def __init__(self, artifacts):
        self.artifacts = artifacts

    def read_bytes(self, task_id, ref):
        return self.artifacts[(task_id, ref)]


class ProductMaterialIndexTest(unittest.TestCase):
    def test_conductor_requires_the_plan_field_but_not_a_materials_file(self):
        root = Path(__file__).resolve().parents[1]
        policy = expert_policy({'path': root / 'src/plumb/modules/knowledge/content/experts/conductor'})
        self.assertNotIn('materials_index.json', policy['artifacts']['required_paths'])
        self.assertIn('port_planner_view', '\n'.join(item['assert'] for item in policy['exit_gate']['items']))
        self.assertEqual(artifact_content_problem(
            'materials_index.json', json.dumps(VALID), {}), '')
        self.assertIn('version=1', materials_index_problem({'version': 1}))
        self.assertIn('absolute POSIX path', artifact_content_problem(
            'materials_index.json', json.dumps({**VALID, 'entries': [
                {**VALID['entries'][0], 'absolute_path': 'out/restored'}]}), {}))
        self.assertIn('may contain only letters', artifact_content_problem(
            'materials_index.json', json.dumps({**VALID, 'entries': [
                {**VALID['entries'][0], 'key': 'runtime_environment:akana-task1'}]}), {}))
        self.assertIn('Duplicate materials key', artifact_content_problem(
            'materials_index.json', json.dumps({**VALID, 'entries': [
                VALID['entries'][0], VALID['entries'][0]]}), {}))
        self.assertEqual(product_material_index_problem(VALID, VALID['product_id']), '')

    def test_materials_note_limit_is_shared_by_schema_and_validator(self):
        valid = {**VALID, 'entries': [
            {**VALID['entries'][0], 'note': MATERIAL_NOTE_MAX_CHARS * 'x'}]}
        self.assertEqual(materials_index_problem(valid), '')
        self.assertEqual(product_material_index_problem(valid, valid['product_id']), '')
        self.assertEqual(schema_problems(valid['entries'][0], MATERIAL_INDEX_ENTRY_SCHEMA), [])

        invalid = {**VALID, 'entries': [
            {**VALID['entries'][0], 'note': (MATERIAL_NOTE_MAX_CHARS + 1) * 'x'}]}
        expected = (f'Materials entry {VALID["entries"][0]["key"]!r} note exceeds '
                    f'{MATERIAL_NOTE_MAX_CHARS} characters.')
        self.assertEqual(materials_index_problem(invalid), expected)
        problems = schema_problems(invalid['entries'][0], MATERIAL_INDEX_ENTRY_SCHEMA)
        self.assertEqual([row['code'] for row in problems], ['maxLength'])
        self.assertEqual(problems[0]['expected'], MATERIAL_NOTE_MAX_CHARS)
        self.assertEqual(problems[0]['actual'], MATERIAL_NOTE_MAX_CHARS + 1)

    def test_materials_markdown_view_escapes_table_text_without_truncating_notes(self):
        document = {**VALID, 'entries': [
            {**VALID['entries'][0], 'name': 'material | name', 'note': 'alpha | beta\ngamma'}]}
        rendered = render_material_index_markdown(document)
        self.assertIn(r'material \| name', rendered)
        self.assertIn(r'alpha \| beta gamma', rendered)
        self.assertNotIn('alpha | beta\ngamma', rendered)

    def test_plan_schema_and_boundary_support_materials_index(self):
        body = {
            'next_work_orders': [], 'stop_recommendation': False,
            'progress_narrative': '', 'input_assessments': [],
            'input_resolutions': [], 'repair_resolutions': [], 'gap_assignments': [],
            'materials_index': None, 'environment_responsibilities': [], 'runtime_gap_resolutions': [],
        }
        self.assertEqual(schema_problems(body, PLAN_OUTPUT_SCHEMA), [])
        self.assertEqual(Plan.from_dict(body).materials_index, None)
        body['materials_index'] = dict(VALID)
        self.assertEqual(Plan.from_dict(body).materials_index, VALID)
        body['materials_index'] = json.loads(json.dumps(RUNTIME_VALID))
        self.assertEqual(schema_problems(body, PLAN_OUTPUT_SCHEMA), [])
        self.assertEqual(Plan.from_dict(body).materials_index, RUNTIME_VALID)
        body['materials_index'] = dict(VALID)
        missing = dict(body)
        del missing['materials_index']
        problems = schema_problems(missing, PLAN_OUTPUT_SCHEMA)
        self.assertIn({'path': '$.materials_index', 'code': 'required'}, problems)


    def test_runtime_environment_entry_is_valid_and_must_be_unique_for_runtime_work(self):
        self.assertEqual(product_material_index_problem(RUNTIME_VALID, RUNTIME_VALID['product_id']), '')
        self.assertEqual(runtime_environment_problem(RUNTIME_VALID), '')
        dynamic = SimpleNamespace(expert_id='dynamic_prober', research_stage='')
        chain = SimpleNamespace(expert_id='chain_analyst', research_stage='')
        stage = SimpleNamespace(expert_id='future_vertex', research_stage='product:1:dynamic_analysis')
        for work in (dynamic, chain, stage):
            self.assertTrue(requires_runtime_environment(work))
        static = SimpleNamespace(expert_id='code_restorer', research_stage='product:1:static_analysis')
        self.assertFalse(requires_runtime_environment(static))
        self.assertIn('found 0', runtime_environment_problem(STATIC_VALID))
        duplicate = {**RUNTIME_VALID, 'entries': RUNTIME_VALID['entries'] + [{
            **_RUNTIME_ENTRY, 'key': 'duplicate-runtime-environment',
            'absolute_path': _RUNTIME_ENTRY['absolute_path'] + '.2'}]}
        self.assertIn('exactly one', runtime_environment_problem(duplicate))

    def _accepted_provenance_store(self):
        root = Path(self.temp) / self.id()
        root.mkdir()
        store = KernelStore(Repository(root / 'store.db'))
        store.create_task(Task(
            'task-47', VALID['product_id'], 'restore source', 'authorized', 'simulation',
            read_roots=('/home/product',), status='completed'))
        store.create_work_order(WorkOrder(
            'wo-381', 'task-47', 'restore source', ('valid',), 'code_restorer',
            status='completed'))
        store.create_session(Session('sess-593', 'wo-381', 'task-47', 'expert'))
        session_output = (Path(store.sessions_root) / VALID['product_id'] / 'task-47'
                          / 'sess-593' / 'out-sess-593')
        session_output.mkdir(parents=True, exist_ok=True)
        (session_output / 'materials_index.json').write_text(json.dumps(VALID), encoding='utf-8')
        store.append_delivery('del-1', {
            'delivery_id': 'del-1', 'session_id': 'sess-593', 'work_order_id': 'wo-381',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'accepted', 'output': {},
            'artifacts': accepted_artifacts(),
        })
        return store, root

    def test_kernel_requires_accepted_delivery_provenance(self):
        store, _ = self._accepted_provenance_store()
        self.assertEqual(product_material_index_provenance_problem(
            VALID, store, VALID['product_id']), '')
        rejected = {**VALID, 'entries': [{**VALID['entries'][0], 'source': {
            **VALID['entries'][0]['source'], 'delivery_id': 'del-2'}}]}
        store.append_delivery('del-2', {
            'delivery_id': 'del-2', 'session_id': 'sess-593', 'work_order_id': 'wo-381',
            'attempt': 0, 'disposition': 'rejected', 'reason': 'rejected', 'output': {}, 'artifacts': [],
        })
        self.assertIn('accepted delivery', product_material_index_provenance_problem(
            rejected, store, VALID['product_id']))
        mismatch = {**VALID, 'product_id': 'other-product', 'entries': []}
        self.assertIn('does not match', product_material_index_problem(mismatch, VALID['product_id']))

    def test_conductor_loop_publishes_accepted_index_and_records_event(self):
        store, _ = self._accepted_provenance_store()
        conductor = ConductorLoop(store=store, executor=object(), kernel_loop=SimpleNamespace(),
                                    ids=IdSequencer(), mount=object(), product_id=VALID['product_id'])
        receipt = publish_lead_material_index(
            store, conductor._ids, 'task-47', 'lead-1', VALID['product_id'], dict(VALID))
        index_path = Path(receipt['index_path'])
        self.assertTrue(index_path.is_file())
        self.assertEqual(json.loads(index_path.read_text(encoding='utf-8')), VALID)
        self.assertTrue((index_path.with_name('INDEX.md')).is_file())
        event = store.list_events('task-47')[-1]
        self.assertEqual(event['kind'], 'product_material_index_updated')
        self.assertEqual(event['source'], 'lead_plan')
        self.assertEqual(event['lead_session_id'], 'lead-1')

    def test_static_consumer_requires_a_published_index(self):
        store, _ = self._accepted_provenance_store()
        plan = Plan(next_work_orders=(ProposedWorkOrder(
            'audit source', 'vuln_code_exec', 1),), materials_index=None)
        self.assertIn('requires plan/v1.materials_index', _lead_material_index_plan_problem(
            store, 'task-47', plan, research_stage='product:1:static_analysis'))
        conductor = ConductorLoop(store=store, executor=object(), kernel_loop=SimpleNamespace(),
                                    ids=IdSequencer(), mount=object(), product_id=VALID['product_id'])
        publish_lead_material_index(
            store, conductor._ids, 'task-47', 'lead-1', VALID['product_id'], dict(VALID))
        self.assertIn('interface_inventory', _lead_material_index_plan_problem(
            store, 'task-47', plan, research_stage='product:1:static_analysis'))
        publish_lead_material_index(
            store, conductor._ids, 'task-47', 'lead-2', VALID['product_id'], dict(STATIC_VALID))
        self.assertEqual(_lead_material_index_plan_problem(
            store, 'task-47', plan, research_stage='product:1:static_analysis'), '')

    def _second_runtime_entry(self, store, root):
        reference = 'ar-runtime-second'
        EvidenceStore(root / 'evidence').put('task-47', reference,
            b'{"schema":"env_state/v1","instance":"second"}', kind='accepted_artifact')
        store.create_session(Session('sess-594', 'wo-381', 'task-47', 'expert', status='completed'))
        store.append_delivery('del-2', {'delivery_id': 'del-2', 'session_id': 'sess-594',
            'work_order_id': 'wo-381', 'attempt': 0, 'disposition': 'accepted',
            'reason': 'accepted independent runtime fixture', 'output': {},
            'artifacts': [{'relative_path': 'env_state.json', 'artifact_ref': reference,
                           'evidence_refs': [reference]}]})
        return {**_RUNTIME_ENTRY, 'key': 'second-runtime-environment',
            'absolute_path': '/home/product/task-47/sessions/sess-594/out/env_state.json',
            'source': {'task_id': 'task-47', 'work_order_id': 'wo-381', 'session_id': 'sess-594',
                       'delivery_id': 'del-2', 'artifact_ref': reference},
            'evidence_refs': [reference]}

    def test_runtime_work_requires_the_unique_environment_entry(self):
        store, root = self._accepted_provenance_store()
        proposal = ProposedWorkOrder('construct chain', 'chain_analyst', 1)
        stage = 'product:2:dynamic_analysis'
        missing = Plan(next_work_orders=(proposal,), materials_index=None)
        self.assertIn('runtime_environment', _lead_material_index_plan_problem(
            store, 'task-47', missing, research_stage=stage))
        valid = Plan(next_work_orders=(proposal,), materials_index=dict(RUNTIME_VALID))
        self.assertEqual(_lead_material_index_plan_problem(
            store, 'task-47', valid, research_stage=stage), '')
        duplicate = {**RUNTIME_VALID, 'entries': RUNTIME_VALID['entries'] + [{
            **_RUNTIME_ENTRY, 'key': 'duplicate-runtime-environment'}]}
        invalid = Plan(next_work_orders=(proposal,), materials_index=duplicate)
        self.assertIn('Duplicate materials absolute_path', _lead_material_index_plan_problem(
            store, 'task-47', invalid, research_stage=stage))
        distinct = {**RUNTIME_VALID, 'entries': RUNTIME_VALID['entries'] + [
            self._second_runtime_entry(store, root)]}
        self.assertEqual(product_material_index_provenance_problem(distinct, store, VALID['product_id']), '')
        invalid = Plan(next_work_orders=(proposal,), materials_index=distinct)
        self.assertIn('found 2', _lead_material_index_plan_problem(
            store, 'task-47', invalid, research_stage=stage))

    def test_static_plan_can_carry_the_two_required_baselines(self):
        store, _ = self._accepted_provenance_store()
        plan = Plan(next_work_orders=(ProposedWorkOrder(
            'audit source', 'vuln_code_exec', 1),), materials_index=dict(STATIC_VALID))
        self.assertEqual(static_analysis_baseline_problem(STATIC_VALID), '')
        self.assertTrue(requires_static_analysis_baselines(
            SimpleNamespace(expert_id='vuln_code_exec',
                            research_stage='product:1:static_analysis')))
        self.assertEqual(_lead_material_index_plan_problem(
            store, 'task-47', plan, research_stage='product:1:static_analysis'), '')

    def test_static_plan_can_carry_the_lean_interface_baseline_only(self):
        store, _ = self._accepted_provenance_store()
        interface = _BASELINE['entries'][1]
        document = {'version': 1, 'product_id': VALID['product_id'], 'entries': [interface]}
        plan = Plan(next_work_orders=(ProposedWorkOrder(
            'audit source', 'vuln_code_exec', 1),), materials_index=document)
        self.assertEqual(product_material_index_provenance_problem(
            document, store, VALID['product_id']), '')
        self.assertEqual(static_analysis_baseline_problem(document), '')
        self.assertEqual(_lead_material_index_plan_problem(
            store, 'task-47', plan, research_stage='product:1:static_analysis'), '')

    def test_pending_static_work_forces_planning_while_baselines_are_missing(self):
        store, _ = self._accepted_provenance_store()
        store.create_work_order(WorkOrder(
            'wo-static', 'task-47', 'audit source', ('valid',), 'vuln_code_exec',
            status='pending'))
        conductor = ConductorLoop(store=store, executor=object(), kernel_loop=SimpleNamespace(),
                                  ids=IdSequencer(), mount=object(),
                                  product_id=VALID['product_id'])
        self.assertIn('published product materials index',
                      conductor._static_baseline_gap('task-47'))
        publish_lead_material_index(
            store, conductor._ids, 'task-47', 'lead-1', VALID['product_id'], dict(VALID))
        self.assertIn('interface_inventory',
                      conductor._static_baseline_gap('task-47'))
        publish_lead_material_index(
            store, conductor._ids, 'task-47', 'lead-2', VALID['product_id'], dict(STATIC_VALID))
        self.assertEqual(conductor._static_baseline_gap('task-47'), '')

    def test_lead_catalog_projects_product_accepted_source_ids_and_paths(self):
        store, _ = self._accepted_provenance_store()
        catalog = product_material_catalog(store, 'task-47')
        self.assertIsNone(catalog['published_index'])
        self.assertEqual(len(catalog['accepted_materials']), 1)
        row = catalog['accepted_materials'][0]
        self.assertEqual(row['source']['delivery_id'], 'del-1')
        self.assertEqual(row['artifacts'][0]['artifact_ref'], 'ar-index')
        self.assertIn('out-sess-593/materials_index.json', row['artifacts'][0]['session_output_path'])

    def test_accepted_conductor_index_is_materialized_under_product_workspace(self):
        store, _ = self._accepted_provenance_store()
        receipt = publish_product_material_index(
            FakeEvidence({('task-47', 'ar-index'): json.dumps(VALID).encode('utf-8')}),
            store=store, sessions_root=Path(self.temp), product_id='akana-api-platform',
            delivery={
                'task_id': 'task-47', 'work_order_id': 'wo-381', 'delivery_id': 'del-1',
                'artifacts': [{'artifact_ref': 'ar-index', 'relative_path': 'materials_index.json'}],
            })
        root = Path(self.temp) / 'akana-api-platform' / 'materials'
        self.assertEqual(receipt['entry_count'], 1)
        self.assertEqual(json.loads((root / 'index.json').read_text())['product_id'], 'akana-api-platform')
        self.assertIn('完整还原源码', (root / 'INDEX.md').read_text())
        self.assertIn('/home/product/task-47/', (root / 'INDEX.md').read_text())

    def test_product_mismatch_is_rejected(self):
        store, _ = self._accepted_provenance_store()
        with self.assertRaisesRegex(ValueError, 'does not match'):
            publish_product_material_index(
                FakeEvidence({('task-47', 'ar-index'): json.dumps(VALID).encode('utf-8')}),
                store=store, sessions_root=Path(self.temp), product_id='other-product',
                delivery={
                    'task_id': 'task-47', 'work_order_id': 'wo-381',
                    'artifacts': [{'artifact_ref': 'ar-index', 'relative_path': 'materials_index.json'}],
                })

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.temp = cls._temp.name

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()


class ProductMaterialIndexConsumerContextTest(unittest.TestCase):
    """Downstream analysis cannot start from old session paths instead of the lead index."""

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.temp = Path(cls._temp.name)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def setUp(self):
        self.root = self.temp / f'consumer-{self.id()}'
        self.root.mkdir()
        self.store = KernelStore(Repository(self.root / 'store.db'))
        self.store.create_task(Task(
            'task-47', VALID['product_id'], 'research akana', 'authorized', 'simulation',
            read_roots=('/home/product',)))
        self.store.create_work_order(WorkOrder(
            'wo-381', 'task-47', 'restore source', ('valid',), 'code_restorer',
            status='completed'))
        self.store.create_session(Session('sess-593', 'wo-381', 'task-47', 'expert'))
        session_output = (Path(self.store.sessions_root) / VALID['product_id'] / 'task-47'
                          / 'sess-593' / 'out-sess-593')
        session_output.mkdir(parents=True, exist_ok=True)
        (session_output / 'materials_index.json').write_text(json.dumps(VALID), encoding='utf-8')
        self.store.append_delivery('del-1', {
            'delivery_id': 'del-1', 'session_id': 'sess-593', 'work_order_id': 'wo-381',
            'attempt': 0, 'disposition': 'accepted', 'reason': 'accepted', 'output': {},
            'artifacts': accepted_artifacts(),
        })
        self.evidence = FakeEvidence({
            ('task-47', 'ar-index'): json.dumps(VALID).encode('utf-8'),
            ('task-47', 'ar-surface'): b'# Attack surface\n',
            ('task-47', 'ar-interfaces'): b'method,path\nGET,/api\n',
            ('task-47', 'ar-runtime'): b'{"schema":"env_state/v1"}',
            ('task-47', 'ar:restored-location'): b'accepted source observation',
        })
        self.directory = self.root / 'sess-1'
        self.directory.mkdir()

    def _publish_index(self):
        self._publish_document(RUNTIME_VALID)

    def _publish_document(self, document):
        artifact_ref = document['entries'][0]['source']['artifact_ref']
        publish_product_material_index(
            FakeEvidence({('task-47', artifact_ref): json.dumps(document).encode('utf-8')}),
            store=self.store, sessions_root=self.store.sessions_root, product_id=document['product_id'],
            delivery={
                'task_id': 'task-47', 'work_order_id': 'wo-381', 'delivery_id': 'del-1',
                'artifacts': [{'artifact_ref': artifact_ref,
                               'relative_path': 'materials_index.json'}],
            })

    @staticmethod
    def _work(expert_id, research_stage=''):
        return WorkOrder(
            'wo-381', 'task-47', 'research', tuple(), expert_id,
            status='running', operation='read', research_stage=research_stage)

    def test_static_dynamic_and_chain_consumers_receive_the_index_as_readable_context(self):
        self._publish_index()
        from plumb.kernel.validated_vulnerability_registry import (
            write_validated_vulnerability_registry,
        )
        write_validated_vulnerability_registry(
            [], sessions_root=self.store.sessions_root, product_id=VALID['product_id'])
        for expert_id in ('vuln_code_exec', 'vuln_sqli', 'dynamic_prober', 'chain_analyst'):
            with self.subTest(expert_id=expert_id):
                directory = self.root / f'sess-{expert_id}'
                directory.mkdir()
                context = prepare_context(self._work(expert_id), self.store, self.evidence, directory)
                local_index = directory / 'context/product_material_index/index.json'
                self.assertIn('kernel-enforced mandatory input', context)
                self.assertIn('context/product_material_index/index.json', context)
                self.assertEqual(json.loads(local_index.read_text(encoding='utf-8')), RUNTIME_VALID)
                self.assertIn('完整还原源码',
                              (local_index.with_name('INDEX.md')).read_text(encoding='utf-8'))
        runtime_manifest = json.loads((
            self.root / 'sess-chain_analyst/context/product_material_index/runtime_environment.json'
        ).read_text(encoding='utf-8'))
        self.assertEqual(runtime_manifest['selection_mode'], 'single_canonical_environment')
        self.assertEqual(runtime_manifest['entry']['type'], 'runtime_environment')
        static_context = prepare_context(self._work('vuln_code_exec'), self.store, self.evidence,
                                         self.root / 'static-baseline-session')
        self.assertIn('Static audit baseline constraint', static_context)
        baselines = json.loads((self.root / 'static-baseline-session'
                                / 'context/product_material_index/static_baselines.json')
                               .read_text(encoding='utf-8'))
        self.assertEqual(tuple(sorted(baselines['entries_by_type'])),
                         ('attack_surface', 'interface_inventory'))
        self.assertEqual(tuple(baselines['required_types']), ('interface_inventory',))

    def test_lean_static_context_accepts_interface_inventory_without_surface(self):
        document = {'version': 1, 'product_id': VALID['product_id'],
                    'entries': [_BASELINE['entries'][1]]}
        self._publish_document(document)
        context = prepare_context(self._work('vuln_code_exec'), self.store, self.evidence,
                                  self.root / 'lean-static')
        self.assertIn('accepted interface_inventory baseline', context)
        baselines = json.loads((self.root / 'lean-static'
                                / 'context/product_material_index/static_baselines.json')
                               .read_text(encoding='utf-8'))
        self.assertEqual(tuple(baselines['required_types']), ('interface_inventory',))
        self.assertEqual(tuple(baselines['entries_by_type']), ('interface_inventory',))

    def test_static_baseline_gap_blocks_static_work_but_not_dynamic_consumers(self):
        self._publish_document(VALID)
        directory = self.root / 'static-gap'
        directory.mkdir()
        with self.assertRaisesRegex(ValueError, 'interface_inventory'):
            prepare_context(self._work('vuln_code_exec'), self.store, self.evidence, directory)
        dynamic_document = {**VALID, 'entries': VALID['entries'] + [_RUNTIME_ENTRY]}
        self._publish_document(dynamic_document)
        dynamic_context = prepare_context(self._work('dynamic_prober'), self.store, self.evidence,
                                          self.root / 'dynamic-ok')
        self.assertIn('runtime_environment.json', dynamic_context)

    def test_missing_or_duplicate_runtime_environment_blocks_dynamic_and_chain_work(self):
        self._publish_document(STATIC_VALID)
        for expert_id in ('dynamic_prober', 'chain_analyst'):
            with self.subTest(expert_id=expert_id):
                with self.assertRaisesRegex(ValueError, 'runtime_environment'):
                    prepare_context(self._work(expert_id), self.store, self.evidence,
                                    self.root / f'runtime-gap-{expert_id}')
        duplicate = {**RUNTIME_VALID, 'entries': RUNTIME_VALID['entries'] + [{
            **_RUNTIME_ENTRY, 'key': 'duplicate-runtime-environment',
            'absolute_path': _RUNTIME_ENTRY['absolute_path'] + '.2'}]}
        self._publish_document(duplicate)
        with self.assertRaisesRegex(ValueError, 'found 2'):
            prepare_context(self._work('chain_analyst'), self.store, self.evidence,
                            self.root / 'runtime-duplicate')

    def test_static_baseline_context_copies_controller_local_accepted_files(self):
        session_output = (Path(self.store.sessions_root) / VALID['product_id'] / 'task-47'
                          / 'sess-593' / 'out-sess-593')
        surface_path = session_output / 'attack_surface.md'
        interface_path = session_output / 'interfaces.csv'
        surface_path.write_text('# Attack surface\n', encoding='utf-8')
        interface_path.write_text('method,path\nGET,/api\n', encoding='utf-8')
        document = json.loads(json.dumps(STATIC_VALID))
        rows = {row['key']: row for row in document['entries']}
        rows['accepted_attack_surface']['absolute_path'] = str(surface_path.resolve())
        rows['accepted_interface_inventory']['absolute_path'] = str(interface_path.resolve())
        self._publish_document(document)
        directory = self.root / 'static-copied-baselines'
        context = prepare_context(self._work('vuln_code_exec'), self.store, self.evidence,
                                  directory)
        baselines = json.loads((directory / 'context/product_material_index'
                                / 'static_baselines.json').read_text(encoding='utf-8'))
        surface = baselines['entries_by_type']['attack_surface'][0]['context_path']
        interface = baselines['entries_by_type']['interface_inventory'][0]['context_path']
        self.assertIn('# Attack surface', Path(surface).read_text(encoding='utf-8'))
        self.assertIn('GET,/api', Path(interface).read_text(encoding='utf-8'))
        self.assertIn('copies accepted archived artifacts', context)

    def test_independent_attack_reviewer_receives_only_its_assigned_inputs(self):
        self._publish_index()
        directory = self.root / 'sess-review'
        directory.mkdir()
        work = self._work('review_attack_validator')
        context = prepare_context(work, self.store, self.evidence, directory)
        self.assertEqual(context, '')
        self.assertFalse((directory / 'context/product_material_index/index.json').exists())

    def test_preparation_experts_do_not_depend_on_or_receive_the_index(self):
        for expert_id in ('conductor', 'extractor', 'code_restorer', 'arch_analyst', 'api_extractor',
                          'surface_mapper', 'sca_analyst', 'cred_config_hunter', 'intel_scout'):
            with self.subTest(expert_id=expert_id):
                work = self._work(expert_id, 'product:1:attack_surface')
                self.assertFalse(requires_product_material_index(work))
                directory = self.root / f'prep-{expert_id}'
                directory.mkdir()
                context = prepare_context(work, self.store, self.evidence, directory)
                self.assertNotIn('kernel-enforced mandatory input', context)
                self.assertFalse((directory / 'context/product_material_index').exists())

    def test_product_research_stage_requires_index_even_for_an_unregistered_expert(self):
        # ID matching is only a safety net. A phase cannot become bypassable merely by adding a new expert.
        for stage, required in (('product:1:static_analysis', True),
                                ('product:2:dynamic_analysis', True),
                                ('product:3:challenge', False)):
            with self.subTest(stage=stage):
                self.assertEqual(requires_product_material_index(
                    self._work('future_vertex_auditor', stage)), required)
        # A challenge remains assigned-input review even without a review_ expert name.
        self.assertEqual(prepare_context(
            self._work('future_vertex_auditor', 'product:3:challenge'),
            self.store, self.evidence, self.directory), '')
        self.assertFalse((self.directory / 'context/product_material_index').exists())

        for expert_id in ('extractor', 'code_restorer', 'arch_analyst', 'surface_mapper',
                          'api_extractor', 'sca_analyst', 'cred_config_hunter', 'intel_scout'):
            with self.subTest(prep_expert=expert_id):
                self.assertFalse(requires_product_material_index(
                    self._work(expert_id, 'product:1:open_research')))

        with self.assertRaises(ProductMaterialIndexMissing):
            prepare_context(self._work('future_vertex_auditor', 'product:1:static_analysis'),
                            self.store, self.evidence, self.directory)

    def test_product_challenge_reviewer_does_not_receive_unassigned_product_history(self):
        self._publish_index()
        directory = self.root / 'sess-challenge-reviewer'
        directory.mkdir()
        context = prepare_context(
            self._work('review_reanalyst', 'product:1:challenge'), self.store, self.evidence, directory)
        self.assertEqual(context, '')
        self.assertFalse((directory / 'context/product_material_index/index.json').exists())

    def test_non_product_reviewer_keeps_its_original_contract(self):
        self.assertFalse(requires_product_material_index(
            self._work('review_reanalyst', 'source:challenge')))

    def test_missing_index_is_a_hard_preparation_failure_for_downstream_consumers(self):
        with self.assertRaises(ProductMaterialIndexMissing) as failure:
            prepare_context(self._work('vuln_code_exec'), self.store, self.evidence, self.directory)
        self.assertIn('Product materials index is missing', str(failure.exception))
        # Preparation experts can still run and are the way to remove the unique gap.
        (self.root / 'prep-missing').mkdir()
        context = prepare_context(self._work('code_restorer'), self.store, self.evidence,
                                  self.root / 'prep-missing')
        self.assertNotIn('kernel-enforced mandatory input', context)

    def test_malformed_or_wrong_product_index_prevents_downstream_start(self):
        root = self.store.sessions_root / VALID['product_id'] / 'materials'
        root.mkdir(parents=True)
        (root / 'index.json').write_text('[]', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Materials index must be a JSON object'):
            prepare_context(self._work('dynamic_prober'), self.store, self.evidence, self.directory)
        (root / 'index.json').write_text(json.dumps(
            {**VALID, 'product_id': 'other-product'}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            prepare_context(self._work('chain_analyst'), self.store, self.evidence, self.directory)


if __name__ == '__main__':
    unittest.main()
