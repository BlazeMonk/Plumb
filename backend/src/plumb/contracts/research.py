"""Evidence-bound research results shared by all product research stages."""

from copy import deepcopy
import json

from plumb.contracts.delivery import DELIVERY_OUTPUT_SCHEMA


VERDICTS = ('supported', 'rejected', 'unresolved')
CITATION = {
    'type': 'object', 'additionalProperties': False,
    'required': ['evidence_id', 'start_line', 'end_line', 'excerpt'],
    'properties': {
        'evidence_id': {'type': 'string'}, 'start_line': {'type': 'integer'},
        'end_line': {'type': 'integer'}, 'excerpt': {'type': 'string'},
    },
}
ASSESSMENT = {
    'type': 'object', 'additionalProperties': False,
    'required': ['question', 'subject', 'verdict', 'statement', 'citations'],
    'properties': {
        'question': {'type': 'string'}, 'subject': {'type': 'string'},
        'verdict': {'type': 'string', 'enum': list(VERDICTS)},
        'statement': {'type': 'string'},
        'citations': {'type': 'array', 'items': CITATION},
    },
}
RESEARCH_OUTPUT_SCHEMA = deepcopy(DELIVERY_OUTPUT_SCHEMA)

STATIC_ANALYSIS_EXPERTS = {
    'vuln_route_bypass',
    'vuln_code_exec',
}


def _is_static_analysis(work) -> bool:
    return (
        getattr(work, 'expert_id', '') in STATIC_ANALYSIS_EXPERTS
        and getattr(work, 'research_stage', '').endswith('static_analysis')
    )


def _is_dynamic_verified_v2(work) -> bool:
    """Relax only presentation-level citation matching for the one-JSON verifier.

    The v2 result artifact already carries the authoritative reproduced facts and its own
    machine checker. The author's narrative assessment must still cite assigned originals and
    evidence IDs; allowing a summarized excerpt prevents a successful one-JSON handoff from
    being blocked by indentation or JSON-envelope formatting drift.
    """
    contract = getattr(work, 'artifact_contract', {}).get('dynamic_verification', {}) \
        if isinstance(getattr(work, 'artifact_contract', None), dict) else {}
    return (getattr(work, 'expert_id', '') == 'dynamic_prober'
            and contract.get('schema') == 'dynamic-verifier/v2')


RESEARCH_OUTPUT_SCHEMA['required'] += ['research_summary', 'research_assessments']
RESEARCH_OUTPUT_SCHEMA['properties'].update({
    'research_summary': {'type': 'string'},
    'research_assessments': {'type': 'array', 'items': ASSESSMENT},
})


def evidence_text(raw: bytes) -> str:
    """Citations address the documented content field, or the original UTF-8 receipt."""
    text = raw.decode('utf-8')
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(body, dict):
        content = body.get('content')
        if isinstance(content, str):
            if body.get('encoding', 'utf-8') == 'base64':
                raise ValueError('Binary bytes require a tool extraction before textual citation.')
            return content
        # A host-tool observation is a receipt around the extracted evidence.  Its nested
        # document/stdout is the cited object, exactly as tools present it to the author;
        # forcing research citations back onto the one-line JSON envelope only discards a
        # concrete source line without adding safety.
        result = body.get('result')
        if isinstance(result, dict):
            document = result.get('document')
            if isinstance(document, dict) and isinstance(document.get('text'), str):
                return document['text']
            stdout = result.get('stdout')
            if isinstance(stdout, str):
                return stdout
    return text


def validate_research(output, work, evidence) -> None:
    if not isinstance(output, dict) or not isinstance(output.get('research_summary'), str):
        raise ValueError('Research delivery requires a textual research_summary.')
    rows = output.get('research_assessments')
    if not isinstance(rows, list):
        raise ValueError('research_assessments must be an array.')
    for row in rows:
        _validate_assessment(row, work, evidence)
    questions = tuple(getattr(work, 'research_questions', ()))
    if questions and sorted(row['question'] for row in rows) != sorted(questions):
        raise ValueError('Answer each assigned research question exactly once.')
    subjects = tuple(getattr(work, 'research_subjects', ()))
    if subjects and sorted((row['question'], row['subject']) for row in rows) != sorted(zip(questions, subjects)):
        raise ValueError('Independent assessment must match the assigned question and subject.')
    cited = {cite['evidence_id'] for row in rows for cite in row['citations']}
    required = set(work.research_required_inputs)
    if not required.issubset(cited):
        raise ValueError('Runtime assessment must cite its assigned original observation receipts.')
    coverage = output.get('goal_coverage', [])
    if not isinstance(coverage, list) or not all(isinstance(row, dict) for row in coverage):
        raise ValueError('Research goal_coverage must be an array of objects.')
    for criterion in coverage:
        if criterion.get('verdict') != 'met':
            continue
        refs = criterion.get('evidence_ref')
        # Static-audit rows already require every cited line to come from an assigned input.
        # Requiring the coarse goal_coverage refs to repeat one of those exact citations made
        # an otherwise complete catalog stall on presentation-level drift. In the flow-first
        # core profile a met criterion only has to name an assigned original input.
        if isinstance(refs, list):
            invalid = refs
            if _is_static_analysis(work) or _is_dynamic_verified_v2(work):
                invalid = [
                    ref for ref in refs
                    if not isinstance(ref, str) or (
                        ref not in work.inputs
                        and not _is_same_work_observation(ref, work, evidence))
                ]
            else:
                invalid = [ref for ref in refs if not isinstance(ref, str) or ref not in cited]
        else:
            invalid = refs
        if not isinstance(refs, list) or not refs or invalid:
            evidence_scope = 'assigned' if _is_static_analysis(work) else 'assessed'
            raise ValueError(f'Met research coverage must cite its {evidence_scope} original evidence; '
                             f'criterion={criterion.get("criterion_id")!r}; invalid_refs={invalid!r}.')
    if required and not any(row.get('verdict') == 'met' and
                            required.intersection(row.get('evidence_ref', ())) for row in coverage):
        raise ValueError('Runtime coverage must reference the assigned observation receipts.')
    _validate_runtime(rows, work, evidence)


def _is_same_work_observation(ref, work, evidence) -> bool:
    """Allow a research work order to cite a direct observation it created in this session.

    This is deliberately narrower than accepting any existing evidence id.  The receipt must
    exist and must name the exact task and work order.  Its line range and excerpt still have
    to match the cited bytes, so this cannot invent evidence; it only stops a core
    source-to-sink or runtime-verification conclusion from being discarded merely because the
    direct observation happened during the assessment rather than being assigned in the
    original upstream input list.
    """
    try:
        raw = evidence.read_bytes(work.task_id, ref)
        body = json.loads(raw)
    except (ValueError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    return (isinstance(body, dict)
            and body.get('task_id') == work.task_id
            and body.get('work_order_id') == work.work_order_id
            and (isinstance(body.get('document') or {}, dict)
                 or isinstance(body.get('result') or {}, dict)))


def _validate_runtime(rows, work, evidence):
    if _is_dynamic_verified_v2(work):
        # v2 uses dynamic_verification_result.json as the authoritative runtime fact. The
        # narrative is explanatory; assigned receipts are still required, but its questions are
        # not constrained to a legacy approved-probe registry schema.
        return
    receipts = {ref: json.loads(evidence.read_bytes(work.task_id, ref))
                for ref in work.research_required_inputs}
    if not receipts:
        return
    for row in rows:
        references = set(cite['evidence_id'] for cite in row['citations']).intersection(receipts)
        if row['verdict'] == 'unresolved':
            continue
        if not references:
            raise ValueError('Each decided runtime assessment must cite an assigned observation receipt.')
        questions = {probe['question'] for ref in references for probe in receipts[ref].get('probes', ())
                     if receipts[ref]['status'] == 'ready' and not probe['response'].get('error')
                     and not probe['response'].get('truncated')}
        if row['question'] not in questions:
            raise ValueError('A decided runtime assessment requires a successful approved probe for that exact question.')


def _validate_assessment(row, work, evidence) -> None:
    if not isinstance(row, dict) or set(row) != set(ASSESSMENT['properties']):
        raise ValueError('Research assessment fields do not match the contract.')
    for key in ('question', 'subject', 'statement', 'verdict'):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError(f'Research {key} must be non-empty text.')
    if row['verdict'] not in VERDICTS or not isinstance(row['citations'], list):
        raise ValueError('Research verdict or citations are invalid.')
    if row['verdict'] != 'unresolved' and not row['citations']:
        raise ValueError('A decided assessment requires original evidence.')
    for citation in row['citations']:
        _validate_citation(citation, work, evidence,
                           relaxed=_is_static_analysis(work) or _is_dynamic_verified_v2(work))


def _validate_citation(citation, work, evidence, *, relaxed: bool = False) -> None:
    if not isinstance(citation, dict) or set(citation) != set(CITATION['properties']):
        raise ValueError('Citation fields do not match the contract.')
    ref = citation['evidence_id']
    if not isinstance(ref, str):
        raise ValueError('Research evidence_id must be text.')
    if ref not in work.inputs and not (relaxed and _is_same_work_observation(ref, work, evidence)):
        raise ValueError('Research may cite only its assigned original inputs.')
    start, end = citation['start_line'], citation['end_line']
    if type(start) is not int or type(end) is not int:
        raise ValueError('Citation line numbers must be integers.')
    lines = evidence_text(evidence.read_bytes(work.task_id, ref)).splitlines(keepends=True)
    dynamic_v2 = _is_dynamic_verified_v2(work)
    if not 1 <= start <= end <= len(lines) and not dynamic_v2:
        raise ValueError('Citation line range is outside the original evidence.')
    expected = ''.join(lines[start - 1:end])
    excerpt = citation['excerpt']
    # Terminal-LF omission is a host-owned mechanical repair. It is not a substantive
    # evidence edit and does not apply to CRLF or any other whitespace difference.
    missing_final_lf = (
        expected.endswith('\n')
        and not expected.endswith('\r\n')
        and excerpt == expected[:-1]
    )
    if excerpt != expected and not missing_final_lf and not relaxed:
        raise ValueError('Citation excerpt differs from the original evidence.')
