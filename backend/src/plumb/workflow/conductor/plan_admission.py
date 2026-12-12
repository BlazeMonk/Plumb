"""Keep a proposal and its local obligations atomic inside the existing plan transaction."""

from dataclasses import replace
import json
import re

from plumb.kernel.environment_responsibility import responsibility_problems
from plumb.kernel.runtime_prerequisites import gap_assignment_problems
from plumb.workflow.conductor.gate import REJECTED


class PlanRelationProblem(ValueError):
    def __init__(self, errors):
        super().__init__('; '.join(row['reason'] for row in errors))
        self.diagnostics = tuple(item for row in errors for item in row['diagnostics'])


def isolate_actions(store, task_id, plan, verdicts, observed_results):
    errors = list(plan.action_errors)
    verdicts = _reject_units(verdicts, errors)
    for problem in (*responsibility_problems(store, task_id, plan, verdicts, observed_results),
                    *gap_assignment_problems(store, task_id, plan, verdicts, observed_results)):
        diagnostics = [_original_path(plan, row) for row in problem.diagnostics]
        indexes = sorted({index for row in diagnostics for index in row['proposal_indexes']})
        errors.append({'path': diagnostics[0]['path'], 'reason': str(problem),
                       'proposal_indexes': indexes, 'diagnostics': diagnostics})
    if any(_global_error(error, len(verdicts)) for error in errors):
        return plan, verdicts, PlanRelationProblem(errors)
    verdicts = _reject_units(verdicts, errors)
    rejected = {index for index, verdict in enumerate(verdicts) if verdict.disposition == REJECTED}
    changes = {name: _admitted_relations(plan, name, rejected, errors)
               for name in ('gap_assignments', 'environment_responsibilities')}
    return replace(plan, **changes, action_errors=tuple(errors),
                   stop_recommendation=plan.stop_recommendation and not errors and not rejected), verdicts, None


def _global_error(error, size):
    if re.match(r'\$\.(gap_assignments|environment_responsibilities)\[\d+\]', error['path']):
        return False
    return not error['proposal_indexes'] or any(not 0 <= index < size for index in error['proposal_indexes'])


def _reject_units(verdicts, errors):
    result = list(verdicts)
    for index, verdict in enumerate(result):
        reasons = [error['reason'] for error in errors if index in error['proposal_indexes']]
        if reasons:
            result[index] = replace(verdict, disposition=REJECTED, reason='; '.join(dict.fromkeys(reasons)))
    return result


def _original_path(plan, diagnostic):
    match = re.match(r'\$\.(gap_assignments|environment_responsibilities)\[(\d+)\]', diagnostic['path'])
    if match and match[1] in plan.relation_indexes:
        original = plan.relation_indexes[match[1]][int(match[2])]
        return {**diagnostic, 'path': diagnostic['path'].replace(match[0], f'$.{match[1]}[{original}]', 1)}
    return diagnostic


def _admitted_relations(plan, name, rejected, errors):
    invalid = set()
    for error in errors:
        for diagnostic in error['diagnostics']:
            match = re.match(r'\$\.' + name + r'\[(\d+)\]', diagnostic['path'])
            if match:
                invalid.add(int(match[1]))
    rows = getattr(plan, name)
    indexes = plan.relation_indexes.get(name, range(len(rows)))
    return tuple(row for index, row in zip(indexes, rows)
                 if index not in invalid and row['work_order_index'] not in rejected)


def rejection_errors(plan, verdicts, *, original_plan):
    """Preserve raw failed actions and all known diagnostics in one correction reply."""
    from plumb.workflow.conductor.plan_correction import _proposal_error

    errors = list(plan.action_errors)
    for index, verdict in enumerate(verdicts):
        if verdict.disposition == REJECTED and not any(index in row['proposal_indexes'] for row in errors):
            errors.append({**_proposal_error(index, verdict), 'proposal_indexes': [index]})
    for error in errors:
        affected = error.get('proposal_indexes', ())
        work_ids = {identifier for index in affected if index < len(verdicts)
                    for identifier in verdicts[index].proposal.depends_on}
        obligations = [(row['consumer_work_order_id'], row['gap_id'])
                       for row in error.get('gap_obligations', ())]
        work_ids.update(consumer for consumer, _gap in obligations)
        for row in original_plan.gap_assignments:
            if row['work_order_index'] in affected:
                work_ids.add(row['consumer_work_order_id'])
                obligations.append((row['consumer_work_order_id'], row['gap_id']))
        rows = original_plan.environment_responsibilities
        indexes = original_plan.relation_indexes.get('environment_responsibilities', range(len(rows)))
        for index, row in zip(indexes, rows):
            if (row['source_work_order_id'] and error['path'].startswith(
                    f'$.environment_responsibilities[{index}]')):
                work_ids.add(row['source_work_order_id'])
        error['related_work_order_ids'] = sorted(work_ids)
        error['port_inputs'] = [
            {'expert_id': verdicts[index].proposal.profile_id, 'bindings': verdicts[index].proposal.port_bindings}
            for index in affected if index < len(verdicts) and verdicts[index].field == 'port_bindings']
        error['unit_key'] = ('gaps:' + json.dumps(sorted(set(obligations))) if obligations
                             else _proposal_key(verdicts, affected, error))
    return errors


def _proposal_key(verdicts, indexes, error):
    profiles = sorted({verdicts[index].proposal.profile_id for index in indexes if index < len(verdicts)})
    return 'proposal:' + ','.join(profiles) if profiles else error['path'].split('[')[0]
