"""Explain saved self-check failures without retaining tool argument values."""

from plumb.executor.tool_contracts import required_checks

_VALUE_TYPES = frozenset(('string', 'object', 'array', 'integer', 'boolean', 'number', 'null'))


def tool_argument_problem(diagnostics, tools):
    if diagnostics.get('error_kind') != 'repeated_invalid_tool_arguments':
        return None
    spec = next((tool for tool in tools if tool['name'] == diagnostics.get('tool')), None)
    if spec is None or 'validation' not in diagnostics:
        return None
    validation = diagnostics['validation']
    properties = spec['inputSchema']['properties']
    field = validation['field']
    expected = 'object' if field == '$' else properties.get(field, {}).get('type')
    types = expected if isinstance(expected, list) else [expected]
    actual = validation.get('actual')
    # Enum values and unrecognized field names can contain caller data. Keep only
    # declared parameter names, JSON types, and the number of unexpected fields.
    return {'tool': spec['name'], 'field': field if field in properties or field == '$' else None,
            'expected_types': [value for value in types if isinstance(value, str) and value in _VALUE_TYPES],
            'actual_type': actual if isinstance(actual, str) and actual in _VALUE_TYPES else None,
            'missing_fields': [name for name in validation.get('missing', ()) if name in properties],
            'unexpected_field_count': len(validation.get('extra', ())),
            'unchanged_arguments_repeated': True}


def receipt_diagnostics(receipt):
    tools = [{'name': name} for name in receipt.get('declared_tool_shapes', {})]
    passed = {row['check'] for row in receipt.get('local_checks', ()) if row['status'] == 'succeeded'}
    missing = sorted(set(required_checks(receipt.get('profile'), tools)) - passed)
    failed = sorted({row['check'] for row in receipt.get('local_checks', ()) if row['status'] != 'succeeded'})
    return {'probe_profile': receipt.get('profile'),
            'probe_documentation_search': receipt.get('documentation_search', False),
            'probe_failure_category': _failure_category(receipt, missing, failed),
            'probe_missing_checks': missing, 'probe_failed_checks': failed,
            **({'probe_tool_argument_error': receipt['tool_argument_error']}
               if receipt.get('tool_argument_error') else {})}


def _failure_category(receipt, missing, failed):
    if not receipt.get('cleanup_confirmed'):
        return 'cleanup_unconfirmed'
    if receipt.get('status') == 'verified':
        return None
    code = receipt.get('failure_code')
    if code == 'repeated_invalid_tool_arguments':
        return 'tool_arguments'
    if code == 'capability_observer_unavailable':
        return 'environment'
    if code == 'observation_window_elapsed':
        return 'observation_incomplete'
    if receipt.get('catalog_observation_problem'):
        return 'catalog_observation'
    if code:
        return 'executor_failure'
    if missing or failed or not receipt.get('probe_completed'):
        return 'observation_incomplete'
    return 'verification_incomplete'


def saved_receipt_description(receipt):
    docs = '开启' if receipt.get('documentation_search') else '关闭'
    return (f'已有自检回执未通过（时间：{receipt.get("recorded_at", "未记录")}；'
            f'profile：{receipt.get("profile", "未记录")}；文档检索：{docs}）。'
            '本次仅核对已有回执，未执行新的模型自检')
