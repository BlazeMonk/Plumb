"""Value-limited evidence from one explicitly selected native-goal probe rollout."""

from collections import Counter
import json
from pathlib import Path


_POLICY_FIELDS = ('approval_policy', 'sandbox_policy', 'permission_profile',
                  'active_permission_profile', 'file_system_sandbox_policy')
_EVENTS = {'task_started', 'task_complete', 'turn_aborted'}
_CALLS = {'function_call', 'custom_tool_call', 'web_search_call', 'local_shell_call',
          'computer_call', 'mcp_call'}


def summarize_rollout(path, *, thread_id, turn_ids, expected_cwd, reference_turn_id=None):
    """Summarize only requested turns; never discover or scan other session files.

    Permission values are compared in memory with the explicit reference turn. The
    returned evidence contains no instructions, message text, arguments or filesystem
    grant paths. A matching reference is an observation, not a capability grant.
    """
    selected = tuple(dict.fromkeys(turn_ids))
    if not thread_id or not selected or any(not isinstance(value, str) or not value for value in selected):
        raise ValueError('An explicit thread and non-empty turn identifiers are required.')
    reference = reference_turn_id or selected[0]
    rows = {identifier: {'contexts': [], 'tools': Counter(), 'events': Counter()}
            for identifier in (*selected, reference)}
    with Path(path).open(encoding='utf-8') as stream:
        header = _record(next(stream, ''))
        _check_thread(header, thread_id)
        current = None
        for line in stream:
            record = _record(line)
            kind, body = record['type'], record['payload']
            if kind == 'session_meta':
                _check_thread(record, thread_id)
            elif kind == 'turn_context':
                current = body.get('turn_id')
                if current in rows:
                    rows[current]['contexts'].append(body)
            elif kind == 'event_msg' and body.get('type') in _EVENTS:
                current = body.get('turn_id', current)
                if current in rows:
                    rows[current]['events'][body['type']] += 1
                if body['type'] != 'task_started':
                    current = None
            elif kind == 'response_item':
                _record_tool(rows, body.get('turn_id', current), body)
    baseline = rows[reference]['contexts']
    return {'thread_id': thread_id, 'reference_turn_id': reference,
            'turns': {identifier: _summary(rows[identifier], baseline, expected_cwd)
                      for identifier in selected}, 'raw_content_retained': False}


def _record(line):
    try:
        row = json.loads(line)
    except (ValueError, TypeError):
        raise ValueError('Probe rollout contains invalid JSON.') from None
    if not isinstance(row, dict) or not isinstance(row.get('payload'), dict) or 'type' not in row:
        raise ValueError('Probe rollout record has an unsupported shape.')
    return row


def _check_thread(record, thread_id):
    if record['type'] != 'session_meta' or record['payload'].get('id') != thread_id:
        raise ValueError('Probe rollout does not belong to the selected thread.')


def _record_tool(rows, turn_id, body):
    if turn_id not in rows:
        return
    kind = body.get('type', '')
    if not isinstance(kind, str) or not kind.endswith('_call'):
        return
    # New tool kinds remain visible as opaque calls without retaining unknown payloads.
    name = body.get('name') if kind in _CALLS else None
    name = name if isinstance(name, str) else None
    rows[turn_id]['tools'][(kind if kind in _CALLS else 'unrecognized_tool_call', name)] += 1


def _policy(context):
    if any(context.get(key) is None for key in _POLICY_FIELDS):
        return None
    return {key: context[key] for key in _POLICY_FIELDS}


def _consistent(values):
    return bool(values) and all(value == values[0] for value in values)


def _choice(value, allowed):
    return value if value in allowed else None


def _summary(row, baseline, expected_cwd):
    contexts = row['contexts']
    policies, reference = [_policy(value) for value in contexts], [_policy(value) for value in baseline]
    known = bool(policies and reference and None not in policies and None not in reference)
    same = (_consistent(policies) and _consistent(reference) and policies[0] == reference[0]) if known else None
    context = contexts[0] if contexts else {}
    profile = context.get('permission_profile') or {}
    active = context.get('active_permission_profile') or {}
    sandbox = context.get('sandbox_policy') or {}
    cwd = [value.get('cwd') for value in contexts]
    cwd_matches = (all(isinstance(value, str) and Path(value).resolve() == Path(expected_cwd).resolve()
                       for value in cwd) if cwd else None)
    return {'context_observed': bool(contexts), 'context_count': len(contexts),
            'context_conflict': bool(contexts and not _consistent([
                (value.get('cwd'), _policy(value)) for value in contexts])),
            'cwd_matches': cwd_matches,
            'approval_policy': _choice(context.get('approval_policy'),
                                       ('never', 'untrusted', 'on-failure', 'on-request')),
            'active_profile_id': 'plumb' if active.get('id') == 'plumb' else None,
            'network_policy': _choice(profile.get('network'), ('restricted', 'enabled', 'disabled')),
            'sandbox_type': _choice(sandbox.get('type'), ('read-only', 'workspace-write',
                                                        'danger-full-access', 'external-sandbox')),
            'permissions_match_reference': same,
            'tools': [{'kind': kind, 'name': name, 'count': count}
                      for (kind, name), count in row['tools'].items()],
            'events': dict(row['events'])}
