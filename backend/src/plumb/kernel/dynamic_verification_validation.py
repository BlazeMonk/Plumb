"""Host-bound validation for ``dynamic_prober`` verifier artifacts."""

from __future__ import annotations

import types

from plumb.kernel.records import WorkOrder, replace

DYNAMIC_EXPERT = 'dynamic_prober'
DYNAMIC_VERIFIER_SCHEMA = 'dynamic-verifier/v2'
DYNAMIC_VERIFIER_GATE = 'dynamic-verifier'
DYNAMIC_VERIFIER_CONTRACT_DOC = 'common/contract/dynamic_vulnerability_verdict'
DYNAMIC_VERIFICATION_COLUMNS = (
    'source_expert_id', 'point_id', 'verdict', 'marker', 'exit_code',
    'exploit_path', 'verdict_path', 'runlog_path', 'evidence_refs', 'notes',
)
DYNAMIC_RESULT_ARTIFACT = 'dynamic_verification_result.json'
DYNAMIC_REQUIRED_ARTIFACTS = (DYNAMIC_RESULT_ARTIFACT,)


def bind_dynamic_verification_contract(work: WorkOrder, *, checker_source=None) -> WorkOrder:
    """Freeze the Task's mounted checker text for a new dynamic author order."""
    if (work.operation != 'research' or work.exit_review_for or work.parent_delivery
            or work.artifact_contract.get('dynamic_verification')
            or work.expert_id != DYNAMIC_EXPERT):
        return work
    if checker_source is None:
        # A Task mounted before this checker existed retains its original profile contract.
        return work
    existing = dict(work.artifact_contract)
    required = list(DYNAMIC_REQUIRED_ARTIFACTS)
    verifier = {
        'schema': DYNAMIC_VERIFIER_SCHEMA,
        'local_checker_path': _checker_relative_path(),
        'local_checker_source': checker_source,
        'contract_doc': DYNAMIC_VERIFIER_CONTRACT_DOC,
        'result_path': DYNAMIC_RESULT_ARTIFACT,
    }
    # v2 deliberately replaces the historical multi-file/CSV contract: the expert reports
    # reproduced facts in one JSON, and the host derives the product registry from it.
    return replace(work, artifact_contract={'required_paths': required,
                                            'conditional_paths': [],
                                            'csv_columns': {},
                                            'markdown_sections': {},
                                            'dynamic_verification': verifier})


def dynamic_verification_gate_checks(work: WorkOrder, artifacts, evidence, task_id: str):
    config = work.artifact_contract.get('dynamic_verification', {})
    if not config:
        return ()
    files = {}
    problems = []
    for row in artifacts:
        if row.get('binary'):
            continue
        try:
            files[row['relative_path']] = evidence.read_bytes(task_id, row['artifact_ref']).decode('utf-8')
        except (OSError, UnicodeDecodeError, ValueError) as error:
            problems.append(_problem('artifact.read', row['relative_path'], '$',
                                     f'Cannot read text artifact: {error}', 'runtime'))
    problems.extend(_expert_problems(work, config, files))
    return tuple(_check(problem) for problem in problems)


def _expert_problems(work: WorkOrder, config: dict, files: dict):
    pinned_source = config.get('local_checker_source')
    if not isinstance(pinned_source, str):
        return [_problem('checker.source', _checker_relative_path(), '$',
                        'Host checker snapshot must be text.', 'runtime')]
    source = pinned_source.encode('utf-8')
    module = types.ModuleType('plumb_dynamic_verifier')
    try:
        exec(compile(source, _checker_relative_path(), 'exec', flags=0, dont_inherit=True), module.__dict__)
        raw = module.check({'expert_id': work.expert_id, 'files': files})
    except Exception as error:
        return [_problem('checker.error', _checker_relative_path(), '$',
                         f'{type(error).__name__}: {error}', 'runtime')]
    if not isinstance(raw, list):
        return [_problem('checker.result', _checker_relative_path(), '$',
                         'The dynamic verifier checker must return an array of problems.', 'runtime')]
    result = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get('message'), str) or not item['message']:
            result.append(_problem('checker.item', _checker_relative_path(), '$',
                                   f'Invalid verifier checker result: {item!r}', 'runtime'))
            continue
        result.append(_problem(item.get('code', 'expert.constraint'),
                              item.get('artifact', _checker_relative_path()),
                              item.get('pointer', '$'), item['message'],
                              item.get('repair_kind', 'content')))
    return result


def _check(problem):
    return {'gate_id': DYNAMIC_VERIFIER_GATE, 'item_id': problem['code'], 'verdict': 'unmet',
            'reason': f"{problem['artifact']} {problem['pointer']}: {problem['message']} "
                      f"[repair={problem['repair_kind']}]",
            'check_kind': 'schema', 'source_doc': DYNAMIC_VERIFIER_CONTRACT_DOC,
            'semantic_review_required': False}


def _problem(code, artifact, pointer, message, repair_kind='content'):
    return {'code': code, 'artifact': artifact, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def _checker_relative_path():
    return f'experts/{DYNAMIC_EXPERT}/scripts/dynamic_verification_check.py'
