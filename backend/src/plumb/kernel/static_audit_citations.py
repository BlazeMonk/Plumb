"""Resolve document citations only within this Task and its frozen accepted materials."""

from plumb.kernel.static_audit_contract import read_static_material_index
from plumb.kernel.static_audit_shared import _is_list, _problem


def validate_citations(work, state, evidence, task_id, produced_evidence):
    problems = []
    try:
        sources = _material_sources(work, evidence)
    except InterruptedError:
        raise
    except (OSError, ValueError, UnicodeError) as error:
        sources = {}
        problems.append(_problem('evidence.material_sources', 'host:evidence', '$',
                                 str(error), 'input'))
    pending = set(produced_evidence)
    for number, row in enumerate(state.matrix, 2):
        problems.extend(_citation_problems(row.values['evidence_refs'], 'coverage_matrix.csv',
            f'line:{number}/evidence_refs', sources, evidence, task_id, pending))
    for point_id, point in state.points.items():
        problems.extend(_citation_problems(point.get('evidence_refs'),
            f'points/{point_id}/point.json', '/evidence_refs', sources, evidence, task_id, pending))
    return problems


def _material_sources(work, evidence):
    config = work.artifact_contract['static_audit']
    if not config.get('materials_index_ref'):
        return {}  # The existing input gate reports old contracts without a frozen index.
    document, _ = read_static_material_index(work, evidence)
    sources = {}
    for entry in document['entries']:
        if entry['status'] != 'available':
            continue
        source = entry['source']
        refs = [*entry['evidence_refs']]
        if source.get('artifact_ref'):
            refs.append(source['artifact_ref'])
        for reference in refs:
            sources.setdefault(reference, set()).add(source['task_id'])
    return sources


def _citation_problems(refs, artifact, pointer, sources, evidence, task_id, pending):
    if not _is_list(refs) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
        return [_problem('evidence.reference_type', artifact, pointer,
                         'Evidence references must be an array of nonempty evidence ID strings.', 'format')]
    problems = []
    for index, reference in enumerate(refs):
        # Expert documents also use ev:<id>. It is a citation marker, never a path or Task selector.
        identifier = reference.removeprefix('ev:')
        if identifier in pending or evidence.exists(task_id, identifier):
            continue
        if any(evidence.exists(source_task, identifier) for source_task in sources.get(identifier, ())):
            continue
        problems.append(_problem('evidence.reference_missing', artifact, f'{pointer}/{index}',
            f'Evidence {reference!r} is absent from this Task and its frozen accepted material references.',
            'content', related_ids=[reference]))
    return problems
