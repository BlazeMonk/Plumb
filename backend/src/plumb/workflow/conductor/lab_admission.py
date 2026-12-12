"""Tell Lead about existing node fences without inventing a mandatory lab workflow."""

import json

from plumb.contracts.deployment_policy import policy_for
from plumb.kernel.lab_admission import admission_blockers, block_idle_task, record_blockers
from plumb.kernel.lab_blockers import blocker_summary
from plumb.workflow.conductor.lead_format import latest_lead_format


def before_planning(conductor, task_id, *, review_only=False, immutable_inputs=False):
    with conductor._store.transaction() as store:
        rows = admission_blockers(store, task_id)
        if not rows:
            return ''
        record_blockers(store, conductor._ids, task_id, rows)
        if review_only or immutable_inputs:
            return ''
        repair = latest_lead_format(store, task_id)
        if repair and repair['state'] in ('pending', 'running'):
            return ''
        policy = policy_for(store, task_id) or {}
        required = policy.get('research_order') == 'deployment_first'
        return block_idle_task(store, conductor._ids, task_id, required=required,
                               evidence=conductor._kernel._evidence)


def planning_brief(store, task_id):
    rows = admission_blockers(store, task_id)
    if not rows:
        return ''
    return ('\nExisting laboratory execution dependency: ' + json.dumps(rows, ensure_ascii=False)
            + '\n' + blocker_summary(rows, store=store)
            + '\nThe listed operations retain node ownership. Active operations are not cleanup '
              'failures; wait for their receipts without asking to recover their healthy owners. '
              'Do not replace or repeat conflicting node-dependent work. Existing local evidence, '
              'independent assigned-evidence review and unrelated local work may continue. '
              'Report the owning task/session/operation and the blocked dependency; do not claim '
              'cleanup, execute recovery or weaken the original acceptance.\n')
