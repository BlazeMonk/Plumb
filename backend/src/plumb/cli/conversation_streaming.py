"""Distinguish observed text from a reply that can be committed to native history."""


def temporary_entry(entry):
    if entry.kind == 'tool':
        return False
    if entry.streaming:
        return True
    # Native answer items are absorbed by the durable reply. Publishing them first
    # would force an append-only terminal to repeat the eventual multi-item answer.
    return (entry.response_format == 'native_text_v2' and bool(entry.reply_id)
            and entry.message_phase not in ('commentary', 'partial_answer')
            and entry.stream_outcome not in ('failed', 'interrupted', 'not_in_final'))


def temporary_label(entry):
    if not entry.streaming:
        return '已观察正文，等待最终回复记录'
    return '已观察正文，尚未收到结束回执'
