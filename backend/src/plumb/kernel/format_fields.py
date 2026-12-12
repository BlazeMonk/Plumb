"""Prove narrow wire-key spelling repairs from the host's original schema errors."""

from plumb.contracts.delivery import DELIVERY_OUTPUT_SCHEMA

TOP_LEVEL_WIRE_FIELDS = frozenset(DELIVERY_OUTPUT_SCHEMA['properties']) | {
    'usage', 'host_control_waits',
}


def diagnosed_wire_fields(value, diagnostics):
    if not isinstance(value, dict):
        return value
    output = diagnosed_top_level_fields(value, diagnostics)
    return diagnosed_coverage_fields(output, diagnostics)


def diagnosed_top_level_fields(value, diagnostics):
    if not isinstance(value, dict):
        return value
    errors = {(row.get('path'), row['code']) for row in diagnostics}
    unknown = {key for key in value if key not in TOP_LEVEL_WIRE_FIELDS
               and (f'$.{key}', 'unknown_field') in errors}
    renames = {}
    for source in unknown:
        targets = [name for name in TOP_LEVEL_WIRE_FIELDS if name not in value
                   and _single_character_edit(source, name)]
        if len(targets) > 1:
            raise ValueError('Ambiguous diagnosed top-level field spelling.')
        if len(targets) == 1 and targets[0] in renames.values():
            raise ValueError('Colliding diagnosed top-level field spellings.')
        if len(targets) == 1:
            renames[source] = targets[0]
    return {renames.get(key, key): item for key, item in value.items()}


def diagnosed_coverage_fields(value, diagnostics):
    if not isinstance(value, dict):
        return value
    errors = {(row.get('path'), row['code']) for row in diagnostics}
    output = dict(value)
    # These two objects are wire protocol. Never guess keys inside research data or files.
    for name in ('goal_coverage', 'exit_gate_coverage'):
        rows = value.get(name)
        if not isinstance(rows, list):
            continue
        fields = DELIVERY_OUTPUT_SCHEMA['properties'][name]['items']['properties']
        output[name] = [_diagnosed_row(row, f'$.{name}[{index}]', fields, errors)
                        for index, row in enumerate(rows)]
    return output


def _diagnosed_row(row, path, fields, errors):
    if not isinstance(row, dict):
        return row
    missing = {key for key in fields if key not in row and (f'{path}.{key}', 'required') in errors}
    unknown = {key for key in row if key not in fields and (f'{path}.{key}', 'unknown_field') in errors}
    renames = {}
    removable = set()
    for source in unknown:
        targets = [key for key in missing if _single_character_edit(source, key)]
        if len(targets) > 1:
            raise ValueError('Ambiguous diagnosed field spelling.')
        if not targets:
            if row[source] is None:
                # An unknown null key carries no substantive claim. It can be removed in this
                # bounded coverage object without changing verdict, evidence or SQL identity.
                removable.add(source)
            continue
        target, = targets
        if target in renames.values():
            raise ValueError('Colliding diagnosed field spellings.')
        renames[source] = target
    return {renames.get(key, key): item for key, item in row.items()
            if key not in removable}


def _single_character_edit(left, right):
    """One insertion, deletion or substitution; no similarity scores or value matching."""
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right)) == 1
    shorter, longer = sorted((left, right), key=len)
    if len(longer) != len(shorter) + 1:
        return False
    index = next((i for i, char in enumerate(shorter) if char != longer[i]), len(shorter))
    return shorter[index:] == longer[index + 1:]
