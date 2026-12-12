"""Compact public timing, using the same source projection as the detailed trace."""


def research_start_summary(store, task_id):
    from plumb.service.research_timing import timing_projection

    timing = timing_projection(store, task_id)
    if not timing['enabled']:
        return None
    keys = ('submitted_at', 'material', 'research', 'result', 'research_delay_s',
            'result_delay_s', 'material_wait_s', 'qualification', 'note')
    return {key: timing[key] for key in keys}
