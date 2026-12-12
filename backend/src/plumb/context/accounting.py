"""Observe input size without treating bytes as a model context window or execution budget."""

import json
from collections import defaultdict


def input_accounting(prompt, schema, dynamic_tools=()):
    prompt_bytes = len(prompt.encode('utf-8'))
    schema_bytes = len(json.dumps(schema).encode('utf-8')) if schema is not None else 0
    tools_bytes = len(json.dumps(list(dynamic_tools), ensure_ascii=False).encode('utf-8')) if dynamic_tools else 0
    return {'unit': 'utf8_bytes', 'enforcement': 'none', 'prompt_bytes': prompt_bytes,
            'schema_bytes': schema_bytes, 'tool_definitions_bytes': tools_bytes,
            'total_bytes': prompt_bytes + schema_bytes + tools_bytes,
            'scope': 'Host prompt including verbatim profile, plus output schema; '
                     'includes host dynamic tool definitions. Excludes provider wrappers/native tools, '
                     'subsequent tool reads and output. Bytes are not tokens or billed usage.'}


MAX_PROVIDER_INPUT_UTF8_BYTES = 1_048_576


def provider_input_precheck(prompt, schema, dynamic_tools=()):
    """Fail before transport when a host-serialized input cannot possibly fit the provider."""
    result = input_accounting(prompt, schema, dynamic_tools)
    result['limit_bytes'] = MAX_PROVIDER_INPUT_UTF8_BYTES
    result['within_limit'] = result['total_bytes'] <= MAX_PROVIDER_INPUT_UTF8_BYTES
    return result


def tool_result_accounting(original, model_view):
    raw_bytes = len(json.dumps(original, ensure_ascii=False).encode('utf-8'))
    model_bytes = len(json.dumps(model_view, ensure_ascii=False).encode('utf-8'))
    return {'unit': 'utf8_bytes', 'raw_result_bytes': raw_bytes, 'model_result_bytes': model_bytes,
            'saved_bytes': raw_bytes - model_bytes,
            'projection': model_view.get('model_projection'),
            'scope': 'This host tool result only; excludes protocol wrappers. Not token or usage accounting.'}


def prompt_breakdown(request_prompt, components, *, taskpack_text=''):
    """Partition the bytes actually assembled; observe repeated projections without removing them."""
    parts = {**components, 'request_prompt_bytes': _bytes(request_prompt)}
    result = {'components': parts, 'scope': 'Components partition prompt_bytes only. '
              'Schema/tool transport bytes remain separate; no provider or token estimate.'}
    if not taskpack_text or not request_prompt.startswith(taskpack_text):
        return result
    taskpack = json.loads(taskpack_text)
    inputs = taskpack.get('inputs', [])
    sizes = defaultdict(int)
    for line in inputs:
        sizes[_input_category(line)] += _bytes(json.dumps(line, ensure_ascii=False))
    parts.pop('request_prompt_bytes')
    parts.update(sizes)
    parts['taskpack_contract_and_json_bytes'] = _bytes(taskpack_text) - sum(sizes.values())
    parts['lead_supplement_bytes'] = _bytes(request_prompt) - _bytes(taskpack_text)
    result.update(exact_repeated_projections=_repeated_projections(taskpack),
                  supplement_scope='Lead supplement includes required knowledge, correction feedback, '
                                   'fixed-input instructions and turn messages; their contents are unchanged.')
    return result


def _bytes(text):
    return len(text.encode('utf-8'))


def _input_category(line):
    prefix = line.partition(':')[0]
    if prefix in ('history_context', 'history_overview'):
        return 'taskpack_history_bytes'
    if prefix in ('current_work', 'external_input_waits', 'runtime_prerequisite_waits', 'current_product_phase'):
        return 'taskpack_current_work_bytes'
    if prefix in ('expert', 'expert_role', 'expert_roles'):
        return 'taskpack_expert_roles_bytes'
    if prefix in ('operator_note', 'leader_inputs'):
        return 'taskpack_operator_input_bytes'
    if prefix in ('material_catalog', 'environment_state', 'host_capabilities'):
        return 'taskpack_environment_material_bytes'
    if prefix in ('task_goal', 'target_ref', 'authorization_scope', 'mode', 'authorized_read_roots', 'goal_contract'):
        return 'taskpack_goal_authorization_bytes'
    if prefix.endswith(('_contract', '_policy')) or prefix in ('budget_control', 'public_response'):
        return 'taskpack_protocol_bytes'
    return 'taskpack_other_inputs_bytes'


def _repeated_projections(taskpack):
    inputs = taskpack.get('inputs', [])
    positions = defaultdict(list)
    for index, line in enumerate(inputs):
        positions[line].append(index)
    repeated = [{'input_indexes': indexes, 'duplicate_bytes':
                 (len(indexes) - 1) * _bytes(json.dumps(line, ensure_ascii=False))}
                for line, indexes in positions.items() if len(indexes) > 1]
    contract = {}
    for name, value in (('task_goal', taskpack.get('goal', '')),
                        ('authorization_scope', taskpack.get('authorization', {}).get('scope', ''))):
        if value and f'{name}: {value}' in positions:
            contract[name] = _bytes(json.dumps(value, ensure_ascii=False)[1:-1])
    return {'duplicate_bytes': sum(row['duplicate_bytes'] for row in repeated) + sum(contract.values()),
            'repeated_input_lines': repeated, 'repeated_contract_value_bytes': contract,
            'scope': 'Lower bound within this TaskPack: extra identical serialized input strings, '
                     'plus goal/scope payload repeated once from top-level contract into inputs. '
                     'Already included in prompt_bytes, not added cost. No semantic similarity '
                     'or cross-turn duplication estimate; repeated content is retained.'}
