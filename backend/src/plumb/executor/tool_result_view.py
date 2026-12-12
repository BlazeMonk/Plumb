"""Remove only a host reader's byte-for-byte JSON serialization of its structured value."""

import json


def model_result(tool, output, projection):
    if not isinstance(tool, str):
        return output  # The tool boundary already returned the malformed-call error.
    field = {'plumb_lab_material': 'material', 'plumb_lab_inspect': 'inspection'}.get(tool)
    if (projection != 'structured_read_v1' or field not in output or not output.get('host_observation_id')
            or output.get('status') != 'succeeded' or output.get('error') or output.get('stderr')
            or output.get('warnings')):
        return output
    # These two adapters emit this exact serialization. Do not parse arbitrary stdout:
    # duplicate JSON keys, differing number types or extra diagnostic text could be lost.
    if output.get('stdout') != json.dumps(output[field], ensure_ascii=False):
        return output
    return {**{key: value for key, value in output.items() if key != 'stdout'},
            'model_projection': {'version': projection, 'omitted_duplicate': {'stdout': field},
                                 'original_receipt': output['host_observation_id']}}
