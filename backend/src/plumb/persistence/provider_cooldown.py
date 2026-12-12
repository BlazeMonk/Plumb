"""Shared provider backpressure persistence, independent of kernel/workflow layers."""

COLLECTION = 'provider_cooldowns'
RECOVERY_SPACING_S = 5
RECOVERY_WINDOW_S = 60
DEFAULT_QUOTA_PROBE_WINDOW_S = 1800.0
_ACTIVE_DIALOGUE_STATUSES = frozenset({'running', 'cleanup_pending'})
_RUNNING_STATUS = 'running'


def record_cooldown(store, provider_id, now, delay, session_id):
    prior = store._repo.load(COLLECTION, provider_id)
    previous = prior[0] if prior else {}
    until = max(now + delay, previous.get('cooldown_until', 0))
    body = {**previous, 'provider_id': provider_id, 'cooldown_until': until,
            'pace_until': max(until + RECOVERY_WINDOW_S, previous.get('pace_until', 0)),
            'next_admission_at': max(until, previous.get('next_admission_at', 0)),
            'failure_session_id': session_id, 'updated_at': now}
    if delay:
        body['last_limit_at'] = now
        if 'adaptive_capacity' not in previous or now >= previous.get('cooldown_until', 0):
            body.update(_reduce_capacity(store, provider_id, previous, now))
    store._repo.save(COLLECTION, provider_id, body, prior[1] if prior else 0)
    return until


def record_quota_exhaustion(store, provider_id, *, now, until, reason):
    """Persist a provider-wide daily/account quota circuit-breaker."""
    prior = store._repo.load(COLLECTION, provider_id)
    previous = prior[0] if prior else {}
    target_until = (
        float(until) if until is not None else float(now) + DEFAULT_QUOTA_PROBE_WINDOW_S
    )
    effective_until = max(target_until, float(previous.get('quota_exhausted_until') or 0))
    body = {
        'cooldown_until': 0,
        'pace_until': 0,
        'next_admission_at': 0,
        **previous,
        'provider_id': provider_id,
        'quota_exhausted_until': effective_until,
        'quota_reason': str(reason or ''),
        'quota_recorded_at': float(now),
        'updated_at': float(now),
    }
    store._repo.save(COLLECTION, provider_id, body, prior[1] if prior else 0)
    return effective_until


def quota_circuit_status(store, provider_id, now) -> dict | None:
    """Return active quota circuit-breaker metadata when ``until > now``, else ``None``."""
    stored = store._repo.load(COLLECTION, provider_id)
    if stored is None:
        return None
    state = stored[0]
    until = state.get('quota_exhausted_until')
    if not isinstance(until, (int, float)) or until <= now:
        return None
    return {
        'provider_id': provider_id,
        'quota_exhausted_until': float(until),
        'quota_reason': str(state.get('quota_reason') or ''),
        'recorded_at': state.get('quota_recorded_at'),
        'remaining_s': max(0.0, float(until) - float(now)),
    }


def clear_quota_circuit(store, provider_id) -> bool:
    """Clear any persisted quota circuit-breaker (on explicit /continue or successful turn)."""
    stored = store._repo.load(COLLECTION, provider_id)
    if stored is None:
        return False
    state, revision = stored
    if not state.get('quota_exhausted_until') and not state.get('quota_reason'):
        return False
    store._repo.save(
        COLLECTION,
        provider_id,
        {**state, 'quota_exhausted_until': 0, 'quota_reason': ''},
        revision,
    )
    return True


def admission_reason(store, provider_id, now):
    if circuit := quota_circuit_status(store, provider_id, now):
        detail = f"（{circuit['quota_reason'][:160]}）" if circuit['quota_reason'] else ''
        return (
            f"模型服务商 {provider_id} 配额已耗尽，熔断至 {circuit['quota_exhausted_until']} 后继续{detail}。"
        )
    stored = store._repo.load(COLLECTION, provider_id)
    if stored is None:
        return None
    state = stored[0]
    if state.get('cooldown_until', 0) > now:
        return f"模型服务商 {provider_id} 限流，冷却至 {state['cooldown_until']} 后继续。"
    if state.get('pace_until', 0) > now and state.get('next_admission_at', 0) > now:
        return '模型服务商限流恢复中，等待错峰启动。' if not provider_id else f'模型服务商 {provider_id} 限流恢复中，等待错峰启动。'
    return None


def record_admission(store, provider_id, now, *, capacity=None):
    stored = store._repo.load(COLLECTION, provider_id)
    if stored is None and capacity is None:
        return
    state, revision = stored if stored else ({'provider_id': provider_id, 'cooldown_until': 0,
                                             'pace_until': 0, 'next_admission_at': 0}, 0)
    state = {**state, 'admitted_peak': max(state.get('admitted_peak', 0),
                                          _inflight_count(store, provider_id))}
    if capacity is not None:
        state['configured_capacity'] = capacity
    if state.get('pace_until', 0) > now:
        state['next_admission_at'] = now + RECOVERY_SPACING_S
    store._repo.save(COLLECTION, provider_id, state, revision)


def capacity_limit(store, policy):
    ceiling = min(policy.max_inflight, policy.provider_max_inflight or policy.max_inflight)
    stored = store._repo.load(COLLECTION, policy.provider_id)
    return min(ceiling, stored[0].get('adaptive_capacity', ceiling)) if stored else ceiling


def _inflight_count(store, provider_id):
    active_dialogues = [
        body for _, body, _ in store._repo.list_collection('dialogue_runtimes')
        if body.get('status') in _ACTIVE_DIALOGUE_STATUSES
    ]
    return (sum(row.record.provider_id in (provider_id, 'default', 'unknown')
                for row in store.list_inflight_sessions())
            + sum(row.get('provider_id') in (provider_id, 'default', 'unknown') for row in active_dialogues))


def _reduce_capacity(store, provider_id, previous, now):
    reference = previous.get('adaptive_capacity') or previous.get('admitted_peak')
    reference = reference or previous.get('configured_capacity') or max(1, _inflight_count(store, provider_id))
    reference = min(reference, previous.get('configured_capacity', reference))
    return {'adaptive_capacity': max(1, reference // 2), 'wave_capacity': reference,
            'wave_started_at': now}


def record_success(store, session, now):
    """Called only after a valid accepted result, not just a normally terminated model turn."""
    if (session.status != _RUNNING_STATUS
            or store.load_task(session.task_id).record.status != _RUNNING_STATUS):
        return
    stored = store._repo.load(COLLECTION, session.provider_id)
    if not stored:
        return
    state, revision = stored
    updated = dict(state)
    changed = False
    if updated.get('quota_exhausted_until') or updated.get('quota_reason'):
        updated['quota_exhausted_until'] = 0
        updated['quota_reason'] = ''
        changed = True
    if 'adaptive_capacity' in updated:
        quiet_since = max(updated.get('last_limit_at', 0), updated.get('last_capacity_increase_at', 0))
        if now >= max(updated.get('cooldown_until', 0), quiet_since + RECOVERY_WINDOW_S):
            capacity = updated['adaptive_capacity']
            ceiling = updated.get('configured_capacity', capacity)
            if capacity < ceiling:
                updated['adaptive_capacity'] = capacity + 1
                updated['last_capacity_increase_at'] = now
                changed = True
    if changed:
        store._repo.save(COLLECTION, session.provider_id, updated, revision)
