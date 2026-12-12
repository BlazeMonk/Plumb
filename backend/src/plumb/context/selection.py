"""Order historical context by relevance with bounded prompt budget."""

import json
import re

MAX_SELECTED_RECORDS = 4
MAX_SELECTED_BYTES = 2048
MAX_SUMMARY_CHARS = 400
MAX_LIST_ITEMS = 5


def select_records(records, query, *, expert_id='', max_records=MAX_SELECTED_RECORDS,
                   max_bytes=MAX_SELECTED_BYTES):
    """Return bounded, relevance-ranked context projections; full archives stay on disk."""
    terms = _terms(query)
    ranked = sorted(enumerate(records), key=lambda item: _rank(item, terms, expert_id), reverse=True)
    selected = []
    excerpted_count = 0
    used_bytes = 0
    for _, record in ranked:
        if len(selected) >= max_records:
            break
        proj, was_excerpted = _bounded_projection(record)
        item = {**proj, 'excerpt': was_excerpted, 'truncation': {'bounded': True} if was_excerpted else {}}
        encoded_len = len(json.dumps(item, ensure_ascii=False).encode('utf-8'))
        if selected and used_bytes + encoded_len > max_bytes:
            break
        selected.append(item)
        used_bytes += encoded_len
        if was_excerpted:
            excerpted_count += 1
    omitted = max(0, len(records) - len(selected))
    return {
        'context_only': True,
        'selected': selected,
        'counts': {
            'total': len(records),
            'selected': len(selected),
            'omitted': omitted,
            'excerpted': excerpted_count,
        },
    }


def _rank(item, query, expert_id):
    index, record = item
    fields = ((record.get('goal', ''), 4), (' '.join(record.get('acceptance', ())), 3),
              (' '.join(record.get('targets', ())), 3), (record.get('expert_id', ''), 1),
              (_research_text(record), 1))
    relevance = sum(weight * len(query & _terms(text)) for text, weight in fields)
    unresolved = (bool(record.get('open_items'))
                  or any(row['verdict'] != 'met' for row in record.get('goal_coverage', ()))
                  or any(row['verdict'] == 'unresolved' for row in record.get('assessments', ())))
    return (bool(record.get('priority')), relevance,
            bool(expert_id and record.get('expert_id') == expert_id), unresolved, index)


def _research_text(record):
    statements = [row.get(key, '') for row in record.get('assessments', ())
                  for key in ('question', 'subject', 'statement')]
    return ' '.join((record.get('summary', ''), *record.get('open_items', ()), *statements))


def _terms(text):
    words = re.findall(r'[a-z0-9_]+|[\u3400-\u9fff]+', text.casefold())
    terms = set()
    for word in words:
        if '\u3400' <= word[0] <= '\u9fff' and len(word) > 1:
            terms.update(word[index:index + 2] for index in range(len(word) - 1))
        else:
            terms.add(word)
    return terms


def _bounded_projection(record):
    projected = {key: value for key, value in record.items() if key != 'output'}
    excerpted = False
    for text_key in ('summary', 'goal', 'reason'):
        val = projected.get(text_key)
        if isinstance(val, str) and len(val) > MAX_SUMMARY_CHARS:
            projected[text_key] = val[:MAX_SUMMARY_CHARS] + '...[truncated]'
            excerpted = True
    for list_key in ('findings', 'open_items'):
        val = projected.get(list_key)
        if isinstance(val, (list, tuple)) and len(val) > MAX_LIST_ITEMS:
            projected[list_key] = [
                (s[:300] + '...[truncated]' if isinstance(s, str) and len(s) > 300 else s)
                for s in val[:MAX_LIST_ITEMS]
            ]
            excerpted = True
    if 'artifacts' in projected:
        projected['artifacts'] = [dict(artifact) for artifact in projected['artifacts'][:24]]
    if 'assessments' in projected:
        projected['assessments'] = [_assessment(row) for row in projected['assessments'][:MAX_LIST_ITEMS]]
    return projected, excerpted


def _assessment(row):
    projected = {key: value for key, value in row.items() if key != 'excerpt'}
    if 'citations' in projected:
        projected['citations'] = [{key: value for key, value in citation.items() if key != 'excerpt'}
                                  for citation in row['citations']]
    return projected
