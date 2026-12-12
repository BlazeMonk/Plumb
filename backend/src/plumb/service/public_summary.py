"""User-facing research records, read from delivery verdicts and host checkpoints."""

from collections import Counter

from plumb.contracts.environment import environment_for, work_purpose
from plumb.contracts.deployment_policy import lead_managed, policy_for
from plumb.kernel import statuses
from plumb.service.progress import _work_stage, delivery_observations
from plumb.service.work_status import current_delivery, outstanding_work, unresolved_delivery, helper_facts_available
from plumb.kernel.work_replacement import replacements
from plumb.service.execution_progress import execution_progress
from plumb.service.readiness_result import verification_summary
from plumb.service.research_start import research_start_summary
from plumb.service.work_execution import work_execution_context


def research_summary(store, task_id, *, execution=None):
    execution = execution or work_execution_context(store, task_id)
    task = execution['task']
    latest = store.latest_deliveries_for_task(task_id)
    results, unresolved, outstanding = [], [], []
    environment_deliveries = []
    adaptive = lead_managed({'deployment_policy': policy_for(store, task_id)})
    work_orders, historical_reviews = _current_work(store, task_id, latest)
    successors = replacements(store, task_id)
    failures = {row['work_order_id']: row for row in execution['failures']
                if row['retry_state'] not in ('resolved', 'superseded')}
    for stored in work_orders:
        work = stored.record
        delivery = current_delivery(work, latest.get(work.work_order_id))
        observed = delivery_observations(delivery)
        preparation = work_purpose(work) == 'environment' and not adaptive
        if not preparation and observed.get('observations'):
            results.append({'work_order_id': work.work_order_id, 'expert_id': work.expert_id,
                            'findings': observed['observations'], 'evidence_ids': observed['evidence_ids']})
        if not preparation and work.work_order_id not in successors:
            unresolved.extend(unresolved_delivery(work, delivery))
        elif (preparation and delivery and work.work_order_id not in successors
              and not helper_facts_available(store, work)):
            environment_deliveries.append((work, delivery))
        if work.status in ('pending', 'waiting', 'paused', 'blocked', 'running'):
            outstanding.append(outstanding_work(store, work, delivery, stage=_work_stage(work),
                failure=failures.get(work.work_order_id), successor=successors.get(work.work_order_id), execution=execution))
    environment = _environment(store, task_id, environment_deliveries, unresolved)
    if failures:
        unresolved = [reason for reason in unresolved if not (
            reason.startswith('Task is ') and reason.endswith('; execution is stopped.'))]
    from plumb.workflow.constrained_state import blocking_state

    blocking = blocking_state(store, task_id)
    constrained_summary = _constrained_summary(store, task_id, task, blocking)
    return {'objective': task.goal, 'task_status': task.status, 'results': results,
            'research_start': research_start_summary(store, task_id),
            'execution_progress': execution_progress(store, task_id, states=execution['operation_states']),
            'unresolved': list(dict.fromkeys(unresolved)), 'outstanding': outstanding, 'environment': environment,
            'historical_reviews': historical_reviews,
            'current_blockers': blocking['current_blockers'], 'continuation': blocking['continuation'],
            'report_publication': blocking['report_publication'],
            'work_order_counts': dict(Counter(row.record.status for row in work_orders)),
            'blockers': [row for row in outstanding if row['phase'] in ('blocked', 'failed', 'format_blocked')],
            **({'constrained_report': constrained_summary} if constrained_summary else {})}


def _current_work(store, task_id, latest):
    from plumb.workflow.constrained_state import current_work

    return current_work(store, task_id, latest)


def _constrained_summary(store, task_id, task, blocking):
    if task.status not in (statuses.BLOCKED, statuses.PAUSED, statuses.CANCELLED):
        return None
    snapshot = None
    for event in store.list_events(task_id, kinds=('constrained_report_published', 'recovery')):
        if event['kind'] == 'recovery' and event.get('resumed') is True:
            snapshot = None
        elif event['kind'] == 'constrained_report_published':
            snapshot = event
    if snapshot is None:
        return None
    keys = ('report_path', 'coverage_limits_path', 'continuation_contract_path', 'completed_ports',
            'report_kind', 'acceptance_effect', 'formal_report_review_status', 'original_goal_achieved',
            'formal_report_writer_delivery_id', 'cleanup')
    return {**{key: snapshot[key] for key in keys if key in snapshot}, **blocking,
            'report_kind': 'host_constrained_snapshot', 'acceptance_effect': 'none',
            'artifact_snapshot_current': snapshot.get('state_basis') == blocking}


def _environment(store, task_id, deliveries, unresolved):
    environment = environment_for(store, task_id)
    if not environment:
        return None
    if lead_managed(environment) and environment['status'] == 'unobserved':
        return None
    unresolved.extend(environment.get('blockers', []))
    ready = environment['status'] == 'ready'
    if not ready and deliveries:
        latest = max(deliveries, key=lambda row: int(row[1]['delivery_id'].removeprefix('del-')))
        unresolved.extend(unresolved_delivery(*latest))
    return {**{key: environment[key] for key in ('stage', 'status', 'blockers')},
            'material_ready': environment['material_ready'], 'service_ready': ready,
            **({'lead_managed': True} if lead_managed(environment) else {}),
            **verification_summary(environment), **_deployment(environment)}


def _deployment(environment):
    policy = environment.get('deployment_policy')
    if not policy:
        return {}
    # Lead-managed plan details follow the original expert contract, not a host blueprint schema.
    blueprint = {} if lead_managed(environment) else (environment.get('plan') or {}).get('isolation_blueprint', {})
    return {'deployment': {'allowed_modes': policy['allowed_modes'],
                          'research_order': policy['research_order'],
                          **({'orchestration': 'lead'} if lead_managed(environment) else {}),
                          'selected_carrier': blueprint.get('carrier'),
                          'selected_machine_ref': blueprint.get('selected_machine_ref'),
                          'spec_recorded': bool(environment.get('deployment_spec'))}}
