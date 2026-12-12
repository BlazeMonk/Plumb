"""Host-pinned machine check for ``dynamic-verifier/v2``.

This deliberately validates only one JSON artifact. It never executes an exploit and never
infers a finding from a status code.
"""

from __future__ import annotations

import json
from pathlib import PurePosixPath
import re


_RESULT = 'dynamic_verification_result.json'
_SCHEMA = 'dynamic-verifier/v2'
_EMPTY_MESSAGE = 'no dynamically reproduced audited vulnerability'
_EXPERT_ID_RE = re.compile(r'^[a-z][a-z0-9_]{1,62}$')


def problem(code, pointer, message, repair_kind='content'):
    return {'code': code, 'artifact': _RESULT, 'pointer': pointer,
            'message': message, 'repair_kind': repair_kind}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _safe_id(value):
    return _text(value) and '/' not in value and '..' not in value


def _safe_path(value):
    if not _text(value):
        return False
    if '\x00' in value or '\\' in value:
        return False
    parts = PurePosixPath(value.strip()).parts
    return bool(parts) and '..' not in parts


def _valid_expert_id(value):
    return isinstance(value, str) and bool(_EXPERT_ID_RE.fullmatch(value))


def _fingerprint(value):
    return (isinstance(value, dict) and bool(value)) or _text(value)


def check(payload):
    files = payload.get('files') if isinstance(payload, dict) else None
    if not isinstance(files, dict):
        return [problem('input.files', '$', 'The host must supply a dict of submitted artifact text.', 'runtime')]
    raw = files.get(_RESULT)
    if not isinstance(raw, str) or not raw.strip():
        return [problem('artifact.missing', '$', f'{_RESULT} must be submitted as nonempty JSON text.', 'format')]
    try:
        result = json.loads(raw)
    except json.JSONDecodeError as error:
        return [problem('result.parse', '$', f'{_RESULT} is not valid JSON: {error}', 'format')]
    if not isinstance(result, dict):
        return [problem('result.type', '$', f'{_RESULT} must be a JSON object.', 'format')]

    problems = []
    if result.get('schema') != _SCHEMA:
        problems.append(problem('result.schema', '/schema', f'schema must be {_SCHEMA!r}.', 'format'))
    if not _text(result.get('target_ref')):
        problems.append(problem('result.target', '/target_ref', 'target_ref must be a nonempty string.', 'format'))
    if not _fingerprint(result.get('environment_fingerprint')):
        problems.append(problem('result.fingerprint', '/environment_fingerprint',
                                'environment_fingerprint must identify the authorized instance.', 'format'))

    vulnerabilities = result.get('verified_vulnerabilities')
    if not isinstance(vulnerabilities, list):
        problems.append(problem('result.items', '/verified_vulnerabilities',
                                'verified_vulnerabilities must be an array.', 'format'))
        vulnerabilities = []

    seen = set()
    for index, item in enumerate(vulnerabilities):
        base = f'/verified_vulnerabilities/{index}'
        if not isinstance(item, dict):
            problems.append(problem('item.type', base, 'Each verified vulnerability must be an object.', 'format'))
            continue
        source = item.get('source_expert_id')
        point = item.get('point_id')
        if not _valid_expert_id(source):
            problems.append(problem('item.source', f'{base}/source_expert_id',
                                    'source_expert_id must match ^[a-z][a-z0-9_]{1,62}$.', 'format'))
        if not _safe_id(point):
            problems.append(problem('item.point', f'{base}/point_id',
                                    'point_id must be a safe nonempty candidate or method-family ID.', 'format'))
        key = (source, point)
        if key in seen:
            problems.append(problem('item.duplicate', base, 'The same source and point may appear only once.', 'format'))
        if key != (None, None):
            seen.add(key)
        marker = item.get('marker')
        if not _safe_id(marker):
            problems.append(problem('item.marker', f'{base}/marker',
                                    'exists must declare a nonempty machine-visible marker.', 'content'))
        references = item.get('evidence_refs')
        if (not isinstance(references, list) or not references
                or not all(_safe_id(ref) for ref in references)):
            problems.append(problem('item.evidence', f'{base}/evidence_refs',
                                    'exists must cite a nonempty array of evidence IDs.', 'content'))
        if not _text(item.get('summary')):
            problems.append(problem('item.summary', f'{base}/summary',
                                    'exists must have a concise substantive conclusion.', 'content'))
        if 'repro_script_path' in item and not _safe_path(item.get('repro_script_path')):
            problems.append(problem('item.repro_script_path', f'{base}/repro_script_path',
                                    'repro_script_path must be a safe nonempty path string.', 'content'))
        if 'exploitation_conditions' in item:
            conditions = item.get('exploitation_conditions')
            if not isinstance(conditions, list) or not all(_text(cond) for cond in conditions):
                problems.append(problem('item.exploitation_conditions', f'{base}/exploitation_conditions',
                                        'exploitation_conditions must be an array of nonempty strings.', 'format'))

    outcome_seen = set(seen)
    for bucket_key in (
        'condition_blocked_vulnerabilities',
        'not_reproduced_vulnerabilities',
        'refuted_vulnerabilities',
        'untested_vulnerabilities',
    ):
        if bucket_key not in result:
            continue
        bucket = result.get(bucket_key)
        if not isinstance(bucket, list):
            problems.append(problem('result.outcome_items', f'/{bucket_key}',
                                    f'{bucket_key} must be an array when present.', 'format'))
            continue
        for index, item in enumerate(bucket):
            base = f'/{bucket_key}/{index}'
            if not isinstance(item, dict):
                problems.append(problem('outcome.type', base, 'Each outcome record must be an object.', 'format'))
                continue
            source = item.get('source_expert_id')
            point = item.get('point_id')
            if not _valid_expert_id(source):
                problems.append(problem('outcome.source', f'{base}/source_expert_id',
                                        'source_expert_id must match ^[a-z][a-z0-9_]{1,62}$.', 'format'))
            if not _safe_id(point):
                problems.append(problem('outcome.point', f'{base}/point_id',
                                        'point_id must be a safe nonempty candidate ID.', 'format'))
            key = (source, point)
            if key in outcome_seen:
                problems.append(problem('outcome.conflict', base,
                                        'A candidate point may not appear in multiple verification outcome arrays.', 'format'))
            if key != (None, None):
                outcome_seen.add(key)
            reason_text = item.get('reason') or item.get('blocking_condition') or item.get('summary')
            if not _text(reason_text):
                problems.append(problem('outcome.reason', f'{base}/reason',
                                        f'{bucket_key} entry must provide a nonempty reason.', 'content'))
            if bucket_key == 'condition_blocked_vulnerabilities':
                if not _text(item.get('blocking_condition') or item.get('reason')):
                    problems.append(problem('outcome.blocking_condition', f'{base}/blocking_condition',
                                            'condition_blocked_vulnerabilities must explain the missing condition.', 'content'))
            if bucket_key == 'refuted_vulnerabilities':
                refs = item.get('evidence_refs')
                if not isinstance(refs, list) or not refs or not all(_safe_id(ref) for ref in refs):
                    problems.append(problem('outcome.refuted_evidence', f'{base}/evidence_refs',
                                            'refuted_vulnerabilities must cite nonempty evidence_refs proving falsification.',
                                            'content'))

    message = result.get('message')
    if vulnerabilities:
        if not _text(message):
            problems.append(problem('result.message', '/message',
                                    'A nonempty verified result needs a concise message.', 'content'))
    else:
        if message != _EMPTY_MESSAGE:
            problems.append(problem('result.empty_message', '/message',
                                    f'When no audited vulnerability is reproduced, message must be {_EMPTY_MESSAGE!r}.',
                                    'content'))
    return problems
