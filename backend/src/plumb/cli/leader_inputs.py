"""Project persisted Leader assessments without treating delivery as acceptance."""


DISPOSITIONS = {'accepted': '采纳', 'partial': '部分采纳', 'deferred': '暂缓', 'rejected': '未采纳'}
INPUT_STATES = {'queued': '已记录，等待 Leader 评估', 'recorded': '仅记录',
                'cancelled': '任务已停止，未处理的建议已取消'}


def leader_input_text(row, *, details=False):
    assessment = row.get('assessment')
    status = (DISPOSITIONS[assessment['disposition']] if row['status'] == 'assessed'
              else INPUT_STATES[row['status']])
    lines = [f'对你的补充 {row["input_id"]} · {status}']
    if details:
        lines.append('建议原文：' + row['text'])
    if row.get('reason'):
        lines.append('说明：' + row['reason'])
    if row['status'] == 'assessed':
        lines.extend(('理由：' + assessment['reason'], '下一步：' + assessment['next_step']))
    return '\n\n'.join(lines)


def project_leader_inputs(transcript, rows, now):
    for row in rows:
        identifier = 'leader-input:' + row['input_id']
        prior = transcript.get_entry(identifier)
        # Keep the first display position stable as durable assessment receipts arrive.
        created_at = prior.created_at if prior else now
        transcript.message({'message_id': identifier, 'role': 'assistant', 'kind': 'leader_input',
                            'text': leader_input_text(row), 'created_at': created_at,
                            'status': row['status']})
