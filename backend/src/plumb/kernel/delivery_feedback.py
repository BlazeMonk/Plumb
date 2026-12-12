"""Project delivery feedback without turning large delivery ledgers into Lead bloat."""


def delivery_feedback(delivery, *, compact_reason=False):
    if delivery is None:
        return None

    checks = delivery.get('checks') or []
    reason = delivery.get('reason') or ''

    if not compact_reason:
        return {
            'delivery_id': delivery['delivery_id'],
            'work_order_id': delivery['work_order_id'],
            'session_id': delivery.get('session_id'),
            'attempt': delivery.get('attempt'),
            'disposition': delivery['disposition'],
            'reason': reason,
            'reason_compacted': False,
            'reason_original_character_count': len(reason),
            'reason_original_line_count': reason.count('\n') + 1,
            'reason_family_count': 0 if not reason else len(_reason_families(reason)),
            'gate_checks': checks,
            'gate_check_count': len(checks),
            'gate_check_compacted': False,
        }

    compacted_reason = _compact_reason(reason)
    compacted_checks = _compact_checks(checks)
    return {
        'delivery_id': delivery['delivery_id'],
        'work_order_id': delivery['work_order_id'],
        'session_id': delivery.get('session_id'),
        'attempt': delivery.get('attempt'),
        'disposition': delivery['disposition'],
        'reason': compacted_reason,
        'reason_compacted': True,
        'reason_original_character_count': len(reason),
        'reason_original_line_count': reason.count('\n') + 1,
        'reason_family_count': 0 if not reason else len(_reason_families(reason)),
        'reason_compact_size': len(compacted_reason),
        'gate_checks': compacted_checks,
        'gate_check_count': len(checks),
        'gate_check_compacted': True,
    }


def _reason_families(reason):
    families = {}
    for line in reason.splitlines():
        if not line.strip():
            continue
        family = line.split(':', 1)[0] or 'reason'
        entry = families.setdefault(family, {'count': 0, 'samples': []})
        entry['count'] += 1
        if line not in entry['samples'] and len(entry['samples']) < 3:
            entry['samples'].append(line)
    return families


def _short(value, limit):
    text = str(value)
    if len(text) <= limit:
        return text
    return text[:limit - 1] + '…'


def _compact_reason(reason):
    if not reason:
        return ''
    families = _reason_families(reason)
    projected = []
    for family, entry in families.items():
        projected.append({
            'family': _short(family, 128),
            'count': entry['count'],
            'samples': [_short(sample, 240) for sample in entry['samples']],
        })
        if len(projected) >= 48:
            break
    if len(projected) < len(families):
        remaining = sum(entry['count'] for entry in list(families.values())[len(projected):])
        projected.append({
            'family': '__remaining_families__',
            'count': remaining,
            'samples': [],
        })
    return '\n'.join(
        _short(item['family'], 128) + ': count=' + str(item['count'])
        + '; samples=' + _short(' | '.join(item['samples']), 900)
        for item in projected
    )


def _compact_checks(checks, *, max_groups=32):
    groups = {}
    for check in checks:
        if not isinstance(check, dict):
            # A malformed check is not evidence of a passing verdict. Keep the count and mark it unknown.
            check = {'gate_id': '__invalid_check__', 'verdict': 'unknown',
                     'check_kind': 'invalid', 'item_id': '',
                     'reason': 'Non-dict check was archived; no verdict inferred.'}
        key = (_short(check.get('gate_id', ''), 128), _short(check.get('verdict', ''), 128),
               _short(check.get('check_kind', ''), 128))
        groups.setdefault(key, []).append(check)

    summaries = []
    omitted_groups = 0
    omitted_checks = 0
    for (gate_id, verdict, check_kind), items in sorted(groups.items()):
        if len(summaries) >= max_groups:
            omitted_groups += 1
            omitted_checks += len(items)
            continue
        item_ids = []
        for item in items:
            item_id = _short(item.get('item_id', ''), 240)
            if item_id and item_id not in item_ids:
                item_ids.append(item_id)
            if len(item_ids) >= 8:
                break
        reasons = []
        for item in items:
            reason = _short(item.get('reason', ''), 240)
            if reason and reason not in reasons:
                reasons.append(reason)
            if len(reasons) >= 2:
                break
        summaries.append({
            'gate_id': gate_id,
            'verdict': verdict,
            'check_kind': check_kind,
            'count': len(items),
            'sample_item_ids': item_ids,
            'sample_reasons': reasons,
        })
    if omitted_groups:
        summaries.append({
            'gate_id': '__omitted_groups__',
            'verdict': 'unknown',
            'check_kind': 'aggregate',
            'count': omitted_checks,
            'omitted_group_count': omitted_groups,
            'sample_item_ids': [],
            'sample_reasons': [],
        })
    return summaries
