"""Select an authoritative answer without treating commentary as a final response."""

import re


_REPORT_MARKER = re.compile(r'\s*\[plumb-phase-report:[^\]\r\n]+\]')


def _is_phase_report(item):
    text = item.get('text')
    return isinstance(text, str) and bool(_REPORT_MARKER.match(text))


def select_final_text(item, final_text, fallback_text, *, item_type='agentMessage', interim=False):
    if item.get('type') != item_type:
        return final_text, fallback_text
    if _is_phase_report(item):
        # A phase report is control traffic even if a provider marks it final_answer.
        # It cannot replace, preserve, or become the substantive result.
        return final_text, None
    if interim:
        # A later control reply cannot expose earlier unphased progress as the answer.
        # An explicitly final answer remains authoritative if one already exists.
        return final_text, None
    if item.get('phase') == 'final_answer':
        return item.get('text'), fallback_text
    if item.get('phase') not in ('commentary', 'partial_answer'):
        return final_text, item.get('text')
    return final_text, fallback_text
