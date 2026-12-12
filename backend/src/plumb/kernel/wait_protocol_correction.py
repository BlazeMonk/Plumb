"""Keep incompatible wait protocols out of the research retry path."""

CHANNELS = ('material_dependencies', 'runtime_prerequisite_gaps')


def mixed_wait_diagnostics(output):
    if output.get('status') not in ('partial', 'blocked') or not all(output.get(key) for key in CHANNELS):
        return ()
    message = (
        'material_dependencies hands off unavailable upstream files; runtime_prerequisite_gaps '
        'waits for target runtime conditions. They cannot settle together. '
        'The host cannot infer that either request is redundant, even if their criterion IDs match. '
        'Lead must resolve the conflicting handoff or arrange separate responsible work. '
        'Both original request arrays and all assessments remain in this rejected Delivery; '
        'do not repeat research or remove a required condition merely to pass the gate.')
    return tuple({'path': '$.' + key, 'code': 'mixed_wait_protocol',
                  'request_count': len(output[key]), 'message': message,
                  'gate_id': 'delivery_wait_protocol', 'item_id': key, 'verdict': 'unmet',
                  'reason': message, 'check_kind': 'schema', 'semantic_review_required': False}
                 for key in CHANNELS)
