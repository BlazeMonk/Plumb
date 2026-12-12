"""Localize request associations that contradict the author's unchanged assessment."""

from plumb.contracts.delivery import (
    COMPLETE_EXIT_GATE_VERDICTS,
    INCOMPLETE_EXIT_GATE_VERDICTS,
)
from plumb.kernel.external_input import requests_allowed
from plumb.kernel.runtime_prerequisites import runtime_gaps_allowed


def request_diagnostics(work, session, output):
    if (output.get('status') not in ('partial', 'blocked')
            or output.get('material_dependencies')):
        return ()
    sections = []
    if requests_allowed(work):
        sections.append('external_input_requests')
    if runtime_gaps_allowed(work):
        sections.append('runtime_prerequisite_gaps')
    requests = [(section, index, row) for section in sections
                for index, row in enumerate(output.get(section, ()))]
    if not requests or any(not row['evidence_refs'] for _, _, row in requests):
        return ()
    criteria = ([row['id'] for row in session.acceptance_items]
                if session.delivery_contract_version >= 2 else list(work.acceptance))
    coverage = output.get('goal_coverage', ())
    if len(coverage) != len(criteria) or {row.get('criterion_id') for row in coverage} != set(criteria):
        return ()
    exits = {row['id'] for row in (work.expert_exit_gate or {}).get('items', ())}
    exit_rows = output.get('exit_gate_coverage', ())
    reported = [row.get('item_id') for row in exit_rows]
    if len(reported) != len(set(reported)) or set(reported) != exits:
        return ()
    assessments = {
        'criterion_ids': _assessments(coverage, 'criterion_id', 'goal_coverage'),
        'exit_gate_item_ids': _assessments(exit_rows, 'item_id', 'exit_gate_coverage'),
    }
    return tuple(error for section, index, request in requests
                 for error in _request_diagnostics(section, index, request, assessments))


def _assessments(rows, identity, section):
    return {row[identity]: {'id': row[identity], 'verdict': row['verdict'],
                           'path': f'$.{section}[{index}].verdict'}
            for index, row in enumerate(rows)}


def _request_diagnostics(section, index, request, assessments):
    # Removing a contradictory association is local only while the same request
    # still has an original unmet check. Never invent a different reason to wait.
    if any(identifier not in assessments[field]
           for field in assessments for identifier in request[field]):
        return ()
    retained = {field: [identifier for identifier in request[field]
                       if assessments[field][identifier]['verdict'] in INCOMPLETE_EXIT_GATE_VERDICTS]
                for field in assessments}
    if not any(retained.values()):
        return ()
    code = ('external_input_met_association' if section == 'external_input_requests'
            else 'runtime_prerequisite_met_association')
    return tuple({'path': f'$.{section}[{index}].{field}',
                  'code': code, 'retained': retained[field],
                  'basis': [assessments[field][identifier] for identifier in request[field]
                            if assessments[field][identifier]['verdict'] in COMPLETE_EXIT_GATE_VERDICTS],
                  'message': 'This request names checks the same author marked met or not_applicable. '
                             'Explicitly retain only its original unmet/unresolved/partial associations; '
                             'do not change any assessment, request text or evidence.'}
                 for field in assessments if request[field] != retained[field])


def request_correction_problem(original, candidate, choices):
    for path, retained in choices.items():
        section, slot = path.removeprefix('$.').split('[', 1)
        index, field = slot.split('].')
        before = original[section][int(index)][field]
        after = candidate[section][int(index)].get(field)
        # An unchanged bad value remains available to the ordinary rejection and
        # shared repair counter; a local correction cannot reassign other checks.
        if after != before and after != retained:
            return 'Author request correction must preserve its frozen unmet associations.'
    return None
