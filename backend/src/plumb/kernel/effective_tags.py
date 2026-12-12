"""Deterministic scheduling dependency tags for work orders and proposals."""

from dataclasses import replace

from plumb.contracts.io_registry import EXPERT_IO_REGISTRY
from plumb.kernel.target_lanes import (
    EXCLUSIVE_RESET_EXPERTS,
    MUTATING_PROBE_EXPERTS,
    SHARED_READ_EXPERTS,
)

ENVIRONMENT_CHANGING = 'environment_changing'
RUNTIME_DEPENDENT = 'runtime_dependent'
STATIC_MATERIAL_DEPENDENT = 'static_material_dependent'
PUBLIC_INTELLIGENCE_ONLY = 'public_intelligence_only'

RUNTIME_ENVIRONMENT_TAGS = frozenset((ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT))


ENVIRONMENT_CHANGING_EXPERTS = frozenset((
    'deployment_engineer',
    'env_doctor',
    'env_restorer',
))
RUNTIME_EXPERTS = frozenset(
    (SHARED_READ_EXPERTS | MUTATING_PROBE_EXPERTS | EXCLUSIVE_RESET_EXPERTS)
    - ENVIRONMENT_CHANGING_EXPERTS
)
PUBLIC_INTELLIGENCE_EXPERTS = frozenset()
STATIC_EXPERTS = frozenset(EXPERT_IO_REGISTRY) - (
    ENVIRONMENT_CHANGING_EXPERTS | RUNTIME_EXPERTS | PUBLIC_INTELLIGENCE_EXPERTS
)


def effective_tags_for(work):
    """Resolve the deterministic dependency class across the full 68-expert roster.

    Host writes normalize records through ``with_effective_tags``. Environment-changing and
    live-runtime roles take precedence over a static-looking stage so an accidental stage
    label can never make deployment, surface mapping, or dynamic probing schedulable beside
    an active environment change. All registered static analysis / extraction / restoration /
    reporting / review experts default to ``STATIC_MATERIAL_DEPENDENT`` when no dynamic or
    environment stage/purpose is requested, while unknown custom experts stay conservative
    (``RUNTIME_DEPENDENT``) unless given an explicit static stage/purpose.
    """
    from plumb.kernel.goal_review import is_goal_review

    if is_goal_review(work):
        return ()  # Frozen local evidence does not acquire a dependency on live target changes.
    stage = getattr(work, 'research_stage', '') or ''
    expert = getattr(work, 'expert_id', '') or getattr(work, 'profile_id', '') or ''
    purpose = getattr(work, 'purpose', '') or ''

    if expert in ENVIRONMENT_CHANGING_EXPERTS:
        return (ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT)
    if expert in RUNTIME_EXPERTS:
        return (RUNTIME_DEPENDENT,)
    if (stage.startswith('lab:environment') or stage.endswith('environment')
            or purpose == 'environment'):
        return (ENVIRONMENT_CHANGING, RUNTIME_DEPENDENT)
    if (stage.startswith('lab:dynamic') or stage.endswith('dynamic_analysis')
            or purpose == 'dynamic'):
        return (RUNTIME_DEPENDENT,)
    if expert in PUBLIC_INTELLIGENCE_EXPERTS:
        return (PUBLIC_INTELLIGENCE_ONLY,)
    if expert in STATIC_EXPERTS:
        return (STATIC_MATERIAL_DEPENDENT,)
    if (stage.startswith('lab:static') or stage.endswith('static_analysis')
            or purpose == 'static'):
        return (STATIC_MATERIAL_DEPENDENT,)
    return (RUNTIME_DEPENDENT,)


def is_environment_changing(work):
    """Return True iff ``work`` carries environment-changing authority."""
    tags = set(effective_tags_for(work))
    tags.update(getattr(work, 'effective_tags', ()) or ())
    return ENVIRONMENT_CHANGING in tags


def runtime_environment_sensitive(work):
    # Sensitive identity is intentionally monotonic. A current runtime expert/stage OR a
    # persisted host tag is enough to stay held; a static-looking label cannot downgrade it.
    tags = set(effective_tags_for(work))
    tags.update(getattr(work, 'effective_tags', ()) or ())
    return bool(RUNTIME_ENVIRONMENT_TAGS & tags)


def with_effective_tags(work):
    # Host writes may refine a vanilla static record, but they must never downgrade a
    # persisted runtime/env dependency. Keep all current tags and retain stored sensitive tags.
    tags = list(dict.fromkeys(effective_tags_for(work)))
    tags.extend(dict.fromkeys(tag for tag in getattr(work, 'effective_tags', ()) or ()
                             if tag in RUNTIME_ENVIRONMENT_TAGS and tag not in tags))
    return replace(work, effective_tags=tuple(tags))
