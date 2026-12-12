"""Keep completed host mutations attached to a rate-limited attempt's recovery chain."""

MUTATING_TOOLS = frozenset({'plumb_lab_run', 'plumb_lab_upload', 'plumb_lab_prepare',
                           'plumb_lab_process',
                           'plumb_environment_record', 'plumb_captcha_create',
                           'plumb_lab_stage_capability'})


def mutation_receipts(store, task_id, work_order_id, sessions):
    return [row for _, row, _ in store._repo.list_collection(
                'host_tool_calls', task_id=task_id, work_order_id=work_order_id)
            if row['work_order_id'] == work_order_id
            and row['session_id'] in sessions and row['name'] in MUTATING_TOOLS
            and not (row['name'] == 'plumb_lab_run'
                     and row.get('operation_effect', {}).get('version') == 1
                     and row.get('operation_effect', {}).get('classification') == 'source_read')]


def recovery_blocker(store, task_id, work_order_id, sessions):
    for receipt in mutation_receipts(store, task_id, work_order_id, sessions):
        result = receipt.get('result', {})
        if receipt['status'] != 'finished' or result.get('cleanup_confirmed') is False:
            if _recovered_lab_run_receipt(store, task_id, work_order_id, receipt):
                continue
            return ('Previous host operation has no confirmed completion receipt: '
                    f"{receipt['session_id']} / {receipt['call_id']}; inspect its outcome before resuming.")
    return None


def _recovered_lab_run_receipt(store, task_id, work_order_id, receipt):
    """Accept a lab-run recovery receipt for its interrupted host-tool call.

    A takeover can terminate and clean the remote command before the host-tool adapter writes a
    finalized result.  When the persisted lab operation belongs to the same work/session and the
    exact command, is explicitly recovered, and confirms process cleanup, that receipt removes
    the stale host-call blocker without guessing the command's outcome.
    """
    if receipt.get('name') != 'plumb_lab_run':
        return False
    command = (receipt.get('arguments') or {}).get('command')
    if not isinstance(command, str):
        return False
    for _, row, _ in store._repo.list_collection(
            'lab_operations', task_id=task_id, work_order_id=work_order_id):
        request = row.get('request') or {}
        if (row.get('work_order_id') != work_order_id
                or row.get('session_id') != receipt.get('session_id')
                or row.get('operation') != 'run'
                or request.get('command') != command
                or row.get('status') != 'recovered'
                or row.get('cleanup_confirmed') is not True):
            continue
        return True
    return False
