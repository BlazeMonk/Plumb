"""Project observed executor metering facts without changing accounting decisions."""

from plumb.executor.app_server_protocol import TOKEN_FIELDS


def usage_diagnostics(state, usage, stopped=False, *, native_goal=False):
    facts = _observations(state, stopped)
    if native_goal:
        facts.update(_native_observations(state))
    reasons = _incomplete_reasons(facts) if not usage.complete else []
    if not usage.complete and not reasons:
        reasons = ['unattributed_incomplete']
    return {'schema': 'usage-diagnostics/v1', 'scope': 'executor_result',
            'mode': 'native_goal' if native_goal else 'single_turn',
            'complete': usage.complete, **facts, 'reason_codes': reasons}


def _observations(state, stopped):
    comparable = state.total is not None and state.baseline is not None
    completed = state.completed or {}
    return {'total_available': state.total is not None,
            'baseline_available': state.baseline is not None,
            'baseline_source': state.baseline_source,
            'child_usage_uncovered': state.child_usage_incomplete,
            'stopped': bool(stopped),
            'counter_comparison_available': comparable,
            'counter_below_baseline': comparable and any(
                state.total[key] < state.baseline[key] for key in TOKEN_FIELDS),
            'completion_observed': bool(state.turn_id and completed.get('id') == state.turn_id
                                        and completed.get('status') == 'completed'),
            'finalization_observed': state.usage_finalization_observed,
            'forced_shutdown_observed': state.usage_forced_shutdown,
            'forced_shutdown_invalidated_usage': state.usage_forced_shutdown_invalidated}


def _native_observations(state):
    known = set(state.turns)
    # Per-turn child observations are facts, but the existing session accounting flag
    # alone controls completeness. Do not turn an ignored observation into a new rule.
    return {'known_turn_count': len(known),
            'usage_covered_turn_count': len(known & state.usage_turns),
            'missing_turn_usage_count': len(known - state.usage_turns),
            'known_turns_with_child_usage_uncovered': sum(
                turn.child_usage_incomplete for turn in state.turns.values()),
            'all_known_turns_completed': bool(known) and all(
                turn.completed and turn.completed.get('id') == identifier
                and turn.completed.get('status') == 'completed'
                for identifier, turn in state.turns.items()),
            'observed_counter_decrease': not state.counters_consistent}


def _incomplete_reasons(facts):
    observations = (
        ('missing_total', not facts['total_available']),
        ('missing_baseline', not facts['baseline_available']),
        ('baseline_unknown', facts['baseline_source'] == 'last_usage_derived'),
        ('child_usage_uncovered', facts['child_usage_uncovered']),
        ('stopped', facts['stopped']),
        ('counter_below_baseline', facts['counter_below_baseline']),
        ('observed_counter_decrease', facts.get('observed_counter_decrease', False)),
        ('missing_turn_usage', facts.get('missing_turn_usage_count', 0) > 0),
        ('forced_shutdown_invalidation', facts['forced_shutdown_invalidated_usage']),
    )
    return [code for code, observed in observations if observed]
