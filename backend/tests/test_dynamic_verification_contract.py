"""The lightweight dynamic artifact stays machine-checkable without model side effects."""

import json
from pathlib import Path

from plumb.kernel.dynamic_verification_validation import bind_dynamic_verification_contract
from plumb.kernel.records import WorkOrder

ROOT = Path(__file__).resolve().parents[2] / 'backend/src/plumb/modules/knowledge/content'
CHECKER = (ROOT / 'experts/dynamic_prober/scripts/dynamic_verification_check.py')


def _result(items=(), message='no dynamically reproduced audited vulnerability'):
    return json.dumps({
        'schema': 'dynamic-verifier/v2',
        'target_ref': 'http://127.0.0.1:9900',
        'environment_fingerprint': {'container': 'lab-1'},
        'verified_vulnerabilities': list(items),
        'message': message,
    })


def _item(**override):
    item = {
        'source_expert_id': 'vuln_route_bypass',
        'point_id': 'relative-segment-scope-confusion',
        'marker': 'handler-invoked:script-test-marker',
        'evidence_refs': ['ev-candidate', 'ev-baseline', 'ev-negative'],
        'summary': 'same-principal controls show candidate reached the target with content marker',
    }
    item.update(override)
    return item


def test_empty_result_is_valid():
    checker = compile(CHECKER.read_text(encoding='utf-8'), CHECKER.name, 'exec')
    namespace = {}
    exec(checker, namespace)
    assert namespace['check']({'files': {
        'dynamic_verification_result.json': _result(),
    }}) == []


def test_reproduced_vulnerability_is_valid():
    checker = compile(CHECKER.read_text(encoding='utf-8'), CHECKER.name, 'exec')
    namespace = {}
    exec(checker, namespace)
    assert namespace['check']({'files': {
        'dynamic_verification_result.json': _result([_item()], '1 audited vulnerability reproduced'),
    }}) == []


def test_empty_result_needs_fixed_message():
    checker = compile(CHECKER.read_text(encoding='utf-8'), CHECKER.name, 'exec')
    namespace = {}
    exec(checker, namespace)
    problems = namespace['check']({'files': {
        'dynamic_verification_result.json': _result([], 'no vulnerability'),
    }})
    assert any(problem['code'] == 'result.empty_message' for problem in problems)


def test_verified_item_requires_evidence_and_marker():
    checker = compile(CHECKER.read_text(encoding='utf-8'), CHECKER.name, 'exec')
    namespace = {}
    exec(checker, namespace)
    problems = namespace['check']({'files': {
        'dynamic_verification_result.json': _result(
            [_item(marker='', evidence_refs=[], summary='')],
            'one vulnerability reproduced',
        ),
    }})
    assert {problem['code'] for problem in problems} == {
        'item.marker', 'item.evidence', 'item.summary'
    }


def test_contract_binds_only_one_json_and_pinned_checker():
    work = WorkOrder('wo-1', 'task-1', 'Dynamic verify', (), 'dynamic_prober', operation='research')
    source = CHECKER.read_text(encoding='utf-8')
    bound = bind_dynamic_verification_contract(work, checker_source=source)
    assert bound.artifact_contract['required_paths'] == ['dynamic_verification_result.json']
    assert bound.artifact_contract['conditional_paths'] == []
    assert bound.artifact_contract['csv_columns'] == {}
    assert bound.artifact_contract['dynamic_verification']['local_checker_source'] == source
    other = WorkOrder('wo-2', 'task-1', 'Static audit', (), 'vuln_route_bypass', operation='research')
    assert bind_dynamic_verification_contract(other) is other
