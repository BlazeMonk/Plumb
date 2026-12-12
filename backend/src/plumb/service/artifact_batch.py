"""Receive an author batch before publishing its immutable staged outputs."""

import json
import tempfile
import time
from pathlib import Path

from plumb.contracts.artifact_source import default_media_type, validate_batch_plan
from plumb.contracts.tool_errors import ToolArgumentError
from plumb.kernel.artifact_staging import stage_artifact_batch


def read_batch_plan(host, request, source):
    data, _receipt = host.lab.receive_batch_plan(
        request.task_id, source, context=host._owner(request), cancelled=request.is_cancelled)
    try:
        plan = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ToolArgumentError('Artifact batch plan is not valid UTF-8 JSON: ' + str(error),
                                field='source.path') from error
    plan = validate_batch_plan(plan, source['source_ref'])
    return [{**item, 'media_type': item.get('media_type') or default_media_type(item['relative_path'])}
            for item in plan['items']]


def receive_and_stage_batch(host, request, args, call_id, items):
    with tempfile.TemporaryDirectory(prefix='plumb-artifact-batch-') as directory:
        root, prepared = Path(directory), []

        def receive(receipt, data):
            path = root / f'{receipt["index"]}.blob'
            path.write_bytes(data)
            prepared.append({'path': items[receipt['index']]['path'],
                             'relative_path': receipt['relative_path'],
                             'media_type': receipt['media_type'],
                             'data_loader': (lambda source=path: source.read_bytes())})

        transfer_started = time.monotonic()
        transfer = host.lab.receive_batch_files(
            request.task_id, args['source'], items, receiver=receive,
            context=host._owner(request), cancelled=request.is_cancelled)
        transfer_s = time.monotonic() - transfer_started
        if transfer.get('status') != 'succeeded':
            return {**transfer, 'artifact_refs': [], 'count': 0, 'bytes': 0,
                    'staging_status': 'not_staged', 'transfer_s': transfer_s}
        # The temporary bytes stay alive until the existing atomic batch publication
        # finishes. Partial transfers never enter the staging ledger.
        started = time.monotonic()
        result = stage_artifact_batch(host.store, host.evidence, host.ids,
                                      host._session(request), args, call_id, prepared)
        staging_s = time.monotonic() - started
        return {**result, 'transfer_s': round(transfer_s, 3), 'staging_s': round(staging_s, 3),
                'elapsed_s': round(transfer_s + staging_s, 3)}
