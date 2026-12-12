"""Name invalid citation slots for the same author's bounded protocol correction."""

from plumb.kernel.external_input import requests_allowed


def citation_slots(output):
    for section, field in (('goal_coverage', 'evidence_ref'), ('exit_gate_coverage', 'evidence_refs'),
                           ('external_input_requests', 'evidence_refs'),
                           ('runtime_prerequisite_gaps', 'evidence_refs')):
        for row_index, row in enumerate(output.get(section, ())):
            for ref_index, reference in enumerate(row.get(field, ())):
                yield f'$.{section}[{row_index}].{field}[{ref_index}]', reference


def citation_inventory(evidence, session, output, artifacts, *, store=None, work=None):
    cited = {reference for _, reference in citation_slots(output)}
    cited.update(reference for row in artifacts for reference in row['evidence_refs'])
    cited.update(reference for row in output.get('artifacts', ()) for reference in row['evidence_refs'])
    if work is not None:
        for ref in getattr(work, 'inputs', ()) or ():
            if isinstance(ref, str) and ref:
                cited.add(ref)
        for ref in getattr(work, 'dependency_inputs', ()) or ():
            if isinstance(ref, str) and ref:
                cited.add(ref)
    if store is not None and getattr(session, 'work_order_id', None):
        try:
            events = store.list_events(session.task_id, kinds=('host_tool', 'lab_finished'))
        except Exception:
            events = ()
        for row in events:
            if not isinstance(row, dict) or row.get('work_order_id') != session.work_order_id:
                continue
            if row.get('tool') in ('plumb_session_read', 'plumb_observations'):
                continue
            if row.get('status') in ('failed', 'blocked', 'cancelled'):
                continue
            ev_id = row.get('evidence_id')
            if isinstance(ev_id, str) and ev_id:
                cited.add(ev_id)
    return sorted(ref for ref in cited if isinstance(ref, str) and ref and evidence.exists(session.task_id, ref))


def evidence_diagnostics(evidence, work, session, output, artifacts, *, available=None):
    # Independent reviews and fixed-input workflows keep their original citation boundary.
    if not requests_allowed(work):
        return ()
    available = citation_inventory(evidence, session, output, artifacts) if available is None else available
    if not available:
        return ()
    produced = {row['evidence_id'] for row in output.get('evidence_produced', ())}
    slots = list(citation_slots(output))
    return tuple({'path': path, 'code': 'missing_evidence_reference', 'invalid': reference,
                  'available': sorted(set(available) - _other_citations(slots, path)),
                  'message': 'Correct only this missing ID using an existing citation from this submission. '
                             'Do not change the claim or create an observation.'}
                 for path, reference in slots
                 if reference not in produced and not evidence.exists(session.task_id, reference))


def _other_citations(slots, path):
    parent = path.rsplit('[', 1)[0]
    return {reference for other, reference in slots
            if other != path and other.rsplit('[', 1)[0] == parent}


def citation_correction_problem(original, candidate, choices, *, unique_selections=False):
    before = dict(citation_slots(original))
    after = dict(citation_slots(candidate))
    for path, available in choices.items():
        if after.get(path) != before[path] and after.get(path) not in available:
            return 'Author citation correction must select an existing reference from its frozen inventory.'
        if (unique_selections and after.get(path) != before[path]
                and after.get(path) in _other_citations(after.items(), path)):
            return 'Author citation correction cannot introduce a duplicate within the same reference array.'
    return None
