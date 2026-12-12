"""A completed prose turn gets one bounded substantive finalization, not a dead task."""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from plumb.contracts.executor import SessionRequest
from plumb.executor.tool_profiles import tool_contract
from plumb.kernel.format_recovery import (
    SUBSTANTIVE_FINALIZATION,
    claim_format_session,
    record_format_failure,
    repair_content_problem,
    repair_request,
    _migrate_empty_staged_rejection,
    _migrate_unrecoverable_staged_rejection,
    _needs_substantive_finalization,
)
from plumb.kernel.records import Session, Task, WorkOrder
from plumb.kernel.store import KernelStore
from plumb.persistence.evidence_store import EvidenceStore
from plumb.persistence.repository import Repository


class SubstantiveFinalizationRecoveryTest(unittest.TestCase):
    def _setup(self, final_text='普通叙述，没有结构化 JSON。'):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = KernelStore(Repository(temp / 'test.db'))
        evidence = EvidenceStore(temp / 'evidence')
        task = Task('task-1', 'product', 'goal', 'scope', 'simulation_only')
        store.create_task(task)
        work = WorkOrder('wo-1', 'task-1', 'Deploy', ('c1',), 'deployment_engineer',
                         operation='research', status='pending')
        store.create_work_order(work)
        author = Session('author-1', 'wo-1', 'task-1', 'expert',
                         delivery_contract_version=3,
                         acceptance_items=({'id': 'c1', 'text': 'Deploy truly'},),
                         logical_delivery_id='author-1', delivery_round=1,
                         agent_id='agent-1')
        store.create_session(author)
        evidence.put('task-1', 'author-1-final', final_text.encode(),
                     kind='session_final_raw')
        contract = {'version': 3, 'semantics_version': 7, 'profile': 'structured',
                    'dynamic_tools': [{'type': 'function', 'name': 'plumb_read',
                                       'inputSchema': {'type': 'object'}}],
                    'documentation_search': True, 'capability_request': None,
                    'network_access': True, 'tool_result_projection': 'structured_read_v1'}
        store._repo.save('agents', 'agent-1', {
            'agent_id': 'agent-1', 'task_id': 'task-1', 'work_order_id': 'wo-1',
            'thread_id': 'thread-original', 'tool_contract': contract,
            'status': 'blocked', 'active_session_id': None,
        }, 0)
        return store, evidence, work, author, contract

    def _result(self, final_text, output_error=None):
        return SimpleNamespace(stop_reason=None, output=None,
                                output_error=output_error
                                or 'Codex returned invalid output JSON: found 0 candidates.',
                                final_text=final_text)

    def _legacy_empty_rejection(self, *, staged=True, raw_output='{}', resumable_agent=True):
        """Create the pre-migration shape: empty `{}` final, complete staged files, rejected."""
        store, evidence, work, author, contract = self._setup(final_text=raw_output)
        store.append_delivery('del-1', {
            'delivery_id': 'del-1', 'work_order_id': work.work_order_id,
            'session_id': author.session_id, 'attempt': 1,
            'disposition': 'review_required',
            'output': {}, 'raw_output': raw_output,
        })
        if staged:
            evidence.put(work.task_id, 'legacy-staged-artifact-1', b'# complete prior work',
                         kind='staged_expert_artifact')
            store._repo.save('artifact_staging', 'author-1/call:0', {
                'task_id': work.task_id, 'work_order_id': work.work_order_id,
                'session_id': author.session_id, 'logical_delivery_id': author.logical_delivery_id,
                'artifact_ref': 'legacy-staged-artifact-1', 'status': 'staged',
                'submission': {'relative_path': 'analysis_report.md',
                               'media_type': 'text/markdown', 'evidence_refs': [],
                               'content': '# complete prior work'},
                'simulation': True}, 0)
        if not resumable_agent:
            loaded, revision = store._repo.load('agents', author.agent_id)
            store._repo.save('agents', author.agent_id, {**loaded, 'thread_id': None}, revision)
        state = {
            'task_id': work.task_id, 'work_order_id': work.work_order_id,
            'role': 'expert', 'logical_delivery_id': author.logical_delivery_id,
            'source_session_id': author.session_id, 'delivery_round': 1,
            'format_revision': 0, 'max_repairs': 2,
            'delivery_contract_version': author.delivery_contract_version,
            'acceptance_items': list(author.acceptance_items), 'state': 'content_rejected',
            'reason': ('protocol_content_missing: Original final output has no substantive content; '
                       'format-only repair cannot supply conclusions or evidence.'),
            'source_diagnostics': [], 'current_session_id': None,
        }
        store._repo.save('delivery_formats', author.logical_delivery_id, state, 0)
        return store, evidence, work, author, contract, state

    def test_prose_final_creates_one_bounded_substantive_finalization(self):
        store, evidence, work, author, contract = self._setup()
        diagnostics = [{'path': '$', 'code': 'json_syntax', 'message': 'found 0 candidates.'}]
        state = record_format_failure(store, evidence, author,
                                      self._result('MySQL 容器未完全启动。'), diagnostics)
        self.assertEqual(state['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(state['state'], 'pending')
        self.assertEqual(state['source_agent_id'], 'agent-1')
        self.assertIn('substantive final Delivery', state['reason'])
        claimed = claim_format_session(store, work, 'retry-1')
        self.assertEqual(claimed, {'logical_delivery_id': 'author-1', 'delivery_round': 1,
                                  'format_revision': 1, 'repair_of_session_id': 'author-1',
                                  'delivery_contract_version': 3,
                                  'acceptance_items': author.acceptance_items})
        retry = Session('retry-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=3, acceptance_items=author.acceptance_items,
                        logical_delivery_id='author-1', delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')
        store.create_session(retry)
        base = SessionRequest('task-1', '/tmp/session', '/tmp/taskpack.json', '/tmp/taskpack.json',
                              'original prompt', tool_profile='legacy', tool_contract_version=1,
                              network_access=False, documentation_search=False)
        request = repair_request(store, evidence, retry, base)
        self.assertEqual(request.thread_id, 'thread-original')
        self.assertEqual(request.prior_tool_contract, contract)
        self.assertEqual(tool_contract(request), contract)
        self.assertIn('substantive finalization', request.prompt.lower())

    def _stage_artifact(self, store, evidence, work, author, artifact_ref='staged-artifact-1'):

        store._repo.save('artifact_staging', f'{author.session_id}/call:0', {
            'task_id': work.task_id, 'work_order_id': work.work_order_id,
            'session_id': author.session_id, 'logical_delivery_id': author.logical_delivery_id,
            'artifact_ref': artifact_ref, 'status': 'staged',
            'submission': {
                'relative_path': 'analysis_report.md', 'media_type': 'text/markdown',
                'evidence_refs': ['observation-1'], 'content': '# complete prior work',
            },
            'simulation': True,
        }, 0)
        evidence.put(work.task_id, artifact_ref, b'# complete prior work',
                     kind='staged_expert_artifact')

    def test_unrecoverable_json_like_final_with_staged_artifacts_gets_one_author_finalization(self):
        final_text = '{"status": partial unfinished'
        store, evidence, work, author, contract = self._setup(final_text=final_text)
        self._stage_artifact(store, evidence, work, author)
        diagnostics = [{
            'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON',
        }]
        result = SimpleNamespace(
            stop_reason=None, output=None, output_error='invalid JSON', final_text=final_text,
        )
        state = record_format_failure(store, evidence, author, result, diagnostics)
        self.assertEqual(state['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(state['state'], 'pending')
        self.assertEqual(state['recovery_cause'],
                         'unrecoverable_final_with_verified_staged_artifacts')
        self.assertEqual(state['staged_artifacts'][0]['artifact_ref'], 'staged-artifact-1')
        claimed = claim_format_session(store, work, 'retry-unrecoverable-1')
        self.assertEqual(claimed['repair_of_session_id'], author.session_id)
        retry = Session(
            'retry-unrecoverable-1', work.work_order_id, work.task_id, 'expert',
            delivery_contract_version=author.delivery_contract_version,
            acceptance_items=author.acceptance_items,
            logical_delivery_id=author.logical_delivery_id,
            delivery_round=author.delivery_round, format_revision=1,
            repair_of_session_id=author.session_id,
        )
        store.create_session(retry)
        base = SessionRequest(
            work.task_id, '/tmp/session', '/tmp/taskpack.json', '/tmp/taskpack.json',
            'original prompt', tool_profile='legacy', tool_contract_version=1,
            network_access=False, documentation_search=False,
        )
        request = repair_request(store, evidence, retry, base)
        self.assertEqual(request.thread_id, 'thread-original')
        self.assertEqual(request.prior_tool_contract, contract)
        self.assertIn('staged-artifact-1', request.prompt)
        self.assertIn('json-like final', request.prompt.lower())

    def test_recoverable_json_like_final_stays_syntax_only_when_staging_exists(self):
        final_text = '{"status":"partial"'
        store, evidence, work, author, _ = self._setup(final_text=final_text)
        self._stage_artifact(store, evidence, work, author)
        diagnostics = [{
            'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON',
        }]
        result = SimpleNamespace(
            stop_reason=None, output=None, output_error='invalid JSON', final_text=final_text,
        )
        state = record_format_failure(store, evidence, author, result, diagnostics)
        self.assertEqual(state['state'], 'pending')
        self.assertNotEqual(state.get('mode'), SUBSTANTIVE_FINALIZATION)

    def test_legacy_unrecoverable_rejection_migrates_to_one_finalization(self):
        final_text = '{"status": partial unfinished'
        store, evidence, work, author, contract = self._setup(final_text=final_text)
        self._stage_artifact(store, evidence, work, author)
        state = {
            'task_id': work.task_id, 'work_order_id': work.work_order_id,
            'role': 'expert', 'logical_delivery_id': author.logical_delivery_id,
            'source_session_id': author.session_id, 'delivery_round': author.delivery_round,
            'format_revision': 0, 'max_repairs': 2,
            'delivery_contract_version': author.delivery_contract_version,
            'acceptance_items': list(author.acceptance_items), 'state': 'content_rejected',
            'reason': (
                'protocol_content_unrecoverable: Original final text cannot be isolated as JSON '
                'fields and values without discarding content; a new substantive reply is required.'
            ),
            'diagnostics': [{'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}],
            'source_diagnostics': [
                {'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}
            ], 'current_session_id': None,
        }
        store._repo.save('delivery_formats', author.logical_delivery_id, state, 0)
        store.append_delivery('del-100', {
            'delivery_id': 'del-100', 'work_order_id': work.work_order_id,
            'session_id': author.session_id, 'attempt': author.delivery_round,
            'disposition': 'review_required', 'output': {}, 'raw_output': final_text,
        })
        migrated = _migrate_unrecoverable_staged_rejection(store, work, state, evidence)
        self.assertEqual(migrated['state'], 'pending')
        self.assertEqual(migrated['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(migrated['recovery_cause'],
                         'unrecoverable_final_with_verified_staged_artifacts')
        self.assertEqual(migrated['staged_artifacts'][0]['artifact_ref'], 'staged-artifact-1')

        claimed = claim_format_session(store, work, 'retry-legacy-unrecoverable-1')
        self.assertEqual(claimed['format_revision'], 1)
        self.assertEqual(claimed['repair_of_session_id'], author.session_id)
        retry = Session(
            'retry-legacy-unrecoverable-1', work.work_order_id, work.task_id, 'expert',
            delivery_contract_version=author.delivery_contract_version,
            acceptance_items=author.acceptance_items,
            logical_delivery_id=author.logical_delivery_id,
            delivery_round=author.delivery_round, format_revision=1,
            repair_of_session_id=author.session_id,
        )
        store.create_session(retry)
        base = SessionRequest(
            work.task_id, '/tmp/session', '/tmp/taskpack.json', '/tmp/taskpack.json',
            'original prompt', tool_profile='legacy', tool_contract_version=1,
            network_access=False, documentation_search=False,
        )
        request = repair_request(store, evidence, retry, base)
        self.assertEqual(request.thread_id, 'thread-original')
        self.assertEqual(request.prior_tool_contract, contract)
        self.assertIn('json-like final', request.prompt.lower())
        self.assertIn('staged-artifact-1', request.prompt)

    def test_empty_final_with_staged_artifacts_gets_one_author_finalization(self):
        store, evidence, work, author, _ = self._setup()
        store._repo.save('artifact_staging', 'author-1/call:0', {
            'task_id': 'task-1', 'work_order_id': 'wo-1', 'session_id': 'author-1',
            'logical_delivery_id': 'author-1', 'artifact_ref': 'staged-artifact-1',
            'status': 'staged',
            'submission': {'relative_path': 'analysis_report.md', 'media_type': 'text/markdown',
                            'evidence_refs': ['observation-1'], 'content': '# complete prior work'},
            'simulation': True}, 0)
        evidence.put('task-1', 'staged-artifact-1', '# complete prior work'.encode(),
                     kind='staged_expert_artifact')
        state = record_format_failure(store, evidence, author,
                                      SimpleNamespace(stop_reason=None, output={},
                                                       output_error=None, final_text='{}'),
                                      [{'path': '$', 'code': 'coverage_content_missing',
                                        'message': 'required Delivery fields are absent'}])
        self.assertEqual(state['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(state['state'], 'pending')
        self.assertEqual(state['recovery_cause'],
                         'empty_final_with_verified_staged_artifacts')
        self.assertEqual(state['staged_artifacts'][0]['artifact_ref'], 'staged-artifact-1')
        claimed = claim_format_session(store, work, 'retry-empty-1')
        self.assertEqual(claimed['repair_of_session_id'], 'author-1')
        retry = Session('retry-empty-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=3, acceptance_items=author.acceptance_items,
                        logical_delivery_id='author-1', delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')
        store.create_session(retry)
        base = SessionRequest('task-1', '/tmp/session', '/tmp/taskpack.json', '/tmp/taskpack.json',
                              'original prompt', tool_profile='legacy', tool_contract_version=1,
                              network_access=False, documentation_search=False)
        request = repair_request(store, evidence, retry, base)
        self.assertIn('staged-artifact-1', request.prompt)
        self.assertIn('empty object', request.prompt)
        self.assertEqual(request.thread_id, 'thread-original')

    def test_second_empty_finalization_is_bounded(self):
        store, evidence, work, author, _ = self._setup()
        store._repo.save('artifact_staging', 'author-1/call:0', {
            'task_id': 'task-1', 'work_order_id': 'wo-1', 'session_id': 'author-1',
            'logical_delivery_id': 'author-1', 'artifact_ref': 'staged-artifact-1',
            'status': 'staged',
            'submission': {'relative_path': 'analysis_report.md', 'media_type': 'text/markdown',
                            'evidence_refs': [], 'content': '# prior work'},
            'simulation': True}, 0)
        evidence.put('task-1', 'staged-artifact-1', '# prior work'.encode(),
                     kind='staged_expert_artifact')
        record_format_failure(store, evidence, author,
                              SimpleNamespace(stop_reason=None, output={},
                                               output_error=None, final_text='{}'), [])
        claim_format_session(store, work, 'retry-empty-1')
        retry = Session('retry-empty-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=3, acceptance_items=author.acceptance_items,
                        logical_delivery_id='author-1', delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')
        store.create_session(retry)
        failed = record_format_failure(store, evidence, retry,
                                       SimpleNamespace(stop_reason=None, output={},
                                                       output_error=None, final_text='{}'), [])
        self.assertEqual(failed['state'], 'exhausted')
        self.assertIn('substantive finalization retry limit reached', failed['reason'])

    def test_empty_final_without_staged_artifacts_stays_content_rejected(self):
        store, evidence, _work, author, _ = self._setup()
        state = record_format_failure(store, evidence, author,
                                     SimpleNamespace(stop_reason=None, output={},
                                                     output_error=None, final_text='{}'), [])
        self.assertEqual(state['state'], 'content_rejected')
        self.assertNotEqual(state.get('mode'), SUBSTANTIVE_FINALIZATION)
        self.assertIn('protocol_content_missing', state['reason'])

    def test_invalid_finalization_retry_exhausts_without_a_loop(self):
        store, evidence, work, author, _ = self._setup()
        diagnostics = [{'path': '$', 'code': 'json_syntax', 'message': 'found 0 candidates.'}]
        state = record_format_failure(store, evidence, author,
                                      self._result('产品还未 ready。'), diagnostics)
        claim_format_session(store, work, 'retry-1')
        retry = Session('retry-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=3, acceptance_items=author.acceptance_items,
                        logical_delivery_id='author-1', delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')
        store.create_session(retry)
        failed = record_format_failure(store, evidence, retry,
                                       self._result('仍未得到结构化交付。'), diagnostics)
        self.assertEqual(failed['state'], 'exhausted')
        self.assertEqual(failed['format_revision'], 1)
        self.assertIn('substantive finalization retry limit reached', failed['reason'])

    def test_substantive_retry_is_not_scalar_preserved(self):
        store, evidence, _work, author, _ = self._setup()
        diagnostics = [{'path': '$', 'code': 'json_syntax', 'message': 'found 0 candidates.'}]
        record_format_failure(store, evidence, author, self._result('只有叙述。'), diagnostics)
        retry = Session('retry-1', 'wo-1', 'task-1', 'expert',
                        delivery_contract_version=3, acceptance_items=author.acceptance_items,
                        logical_delivery_id='author-1', delivery_round=1, format_revision=1,
                        repair_of_session_id='author-1')
        store.create_session(retry)
        self.assertIsNone(repair_content_problem(
            evidence, retry, SimpleNamespace(output={'status': 'partial'}, output_error=None),
            store=store))

    def test_nonempty_substantive_reply_switches_to_preservation_repair(self):
        store, evidence, work, author, _ = self._setup(final_text='{}')
        store._repo.save('artifact_staging', 'author-1/call:0', {
            'task_id': work.task_id, 'work_order_id': work.work_order_id,
            'session_id': author.session_id, 'logical_delivery_id': author.logical_delivery_id,
            'artifact_ref': 'staged-artifact-1', 'status': 'staged',
            'submission': {'relative_path': 'analysis_report.md',
                           'media_type': 'text/markdown', 'evidence_refs': [],
                           'content': '# complete prior work'},
            'simulation': True}, 0)
        evidence.put(work.task_id, 'staged-artifact-1', b'# complete prior work',
                     kind='staged_expert_artifact')
        record_format_failure(store, evidence, author,
                               SimpleNamespace(stop_reason=None, output={}, output_error=None,
                                               final_text='{}'), [])
        claim_format_session(store, work, 'retry-nonempty-1')
        first = Session('retry-nonempty-1', work.work_order_id, work.task_id, 'expert',
                        logical_delivery_id=author.logical_delivery_id,
                        delivery_round=author.delivery_round, format_revision=1,
                        repair_of_session_id=author.session_id,
                        delivery_contract_version=author.delivery_contract_version,
                        acceptance_items=author.acceptance_items)
        store.create_session(first)
        candidate = {'status': 'partial', 'open_items': ['bind current evidence'],
                     'unknown_field': 'wire noise'}
        final_text = json.dumps(candidate)
        evidence.put(work.task_id, first.session_id + '-final', final_text.encode(),
                     kind='session_final_raw')
        diagnostics = [{'path': '$.unknown_field', 'code': 'unknown_field',
                        'message': 'unknown fields are frozen out'}]
        state = record_format_failure(store, evidence, first,
                                      SimpleNamespace(stop_reason=None, output=candidate,
                                                      output_error=None, final_text=final_text),
                                      diagnostics)
        self.assertIsNone(state.get('mode'))
        self.assertEqual(state['state'], 'pending')
        self.assertEqual(state['correction_source_ref'], first.session_id + '-final')
        self.assertEqual(state['source_diagnostics'], diagnostics)

        claimed = claim_format_session(store, work, 'retry-nonempty-2')
        self.assertEqual(claimed['format_revision'], 2)
        second = Session('retry-nonempty-2', work.work_order_id, work.task_id, 'expert',
                         logical_delivery_id=author.logical_delivery_id,
                         delivery_round=author.delivery_round, format_revision=2,
                         repair_of_session_id=author.session_id,
                         delivery_contract_version=author.delivery_contract_version,
                         acceptance_items=author.acceptance_items)
        store.create_session(second)
        base = SessionRequest(work.task_id, '/tmp/session', '/tmp/taskpack.json',
                              '/tmp/taskpack.json', 'original prompt', tool_profile='legacy',
                              tool_contract_version=1, network_access=False,
                              documentation_search=False)
        request = repair_request(store, evidence, second, base)
        self.assertIn('Correct only JSON syntax', request.prompt)
        self.assertNotIn('Substantive finalization', request.prompt)
        self.assertIsNone(request.thread_id)
        same = SimpleNamespace(output=candidate, output_error=None)
        self.assertIsNone(repair_content_problem(evidence, second, same, store=store))
        changed = SimpleNamespace(output={**candidate, 'status': 'complete'}, output_error=None)
        self.assertIn('cannot prove preservation',
                      repair_content_problem(evidence, second, changed, store=store))

    def test_legacy_empty_rejection_with_staged_files_migrates_to_one_finalization(self):
        store, evidence, work, author, contract, state = self._legacy_empty_rejection()
        migrated = _migrate_empty_staged_rejection(store, work, state, evidence)
        self.assertEqual(migrated['state'], 'pending')
        self.assertEqual(migrated['mode'], SUBSTANTIVE_FINALIZATION)
        self.assertEqual(migrated['recovery_cause'],
                         'empty_final_with_verified_staged_artifacts')
        self.assertEqual(migrated['source_agent_id'], author.agent_id)
        self.assertEqual([row['artifact_ref'] for row in migrated['staged_artifacts']],
                         ['legacy-staged-artifact-1'])

        claimed = claim_format_session(store, work, 'retry-legacy-1')
        self.assertEqual(claimed, {
            'logical_delivery_id': author.logical_delivery_id, 'delivery_round': 1,
            'format_revision': 1, 'repair_of_session_id': author.session_id,
            'delivery_contract_version': author.delivery_contract_version,
            'acceptance_items': author.acceptance_items,
        })
        retry = Session('retry-legacy-1', work.work_order_id, work.task_id, 'expert',
                        delivery_contract_version=author.delivery_contract_version,
                        acceptance_items=author.acceptance_items,
                        logical_delivery_id=author.logical_delivery_id,
                        delivery_round=1, format_revision=1,
                        repair_of_session_id=author.session_id)
        store.create_session(retry)
        base = SessionRequest('task-1', '/tmp/session', '/tmp/taskpack.json',
                              '/tmp/taskpack.json', 'original prompt', tool_profile='legacy',
                              tool_contract_version=1, network_access=False,
                              documentation_search=False)
        request = repair_request(store, evidence, retry, base)
        self.assertEqual(request.thread_id, 'thread-original')
        self.assertEqual(request.prior_tool_contract, contract)
        self.assertIn('legacy-staged-artifact-1', request.prompt)
        self.assertIn('empty object', request.prompt)

    def test_legacy_empty_rejection_migrates_only_with_verified_empty_staged_work(self):
        cases = {
            'without_staged_artifacts': {'staged': False},
            'with_nonempty_raw_object': {'raw_output': '{"status":"partial"}'},
            'with_nonresumable_author_thread': {'resumable_agent': False},
        }
        for name, kwargs in cases.items():
            with self.subTest(case=name):
                store, evidence, work, _author, _contract, state = self._legacy_empty_rejection(**kwargs)
                self.assertIsNone(_migrate_empty_staged_rejection(store, work, state, evidence))
                self.assertEqual(claim_format_session(store, work, 'unused'), {})

    def test_json_like_malformed_original_stays_format_recovery_not_prose_retry(self):
        self.assertFalse(_needs_substantive_finalization(
            self._result('{"status":"partial"'), [
                {'path': '$', 'code': 'json_syntax', 'message': 'invalid JSON'}]))


if __name__ == '__main__':
    unittest.main()
