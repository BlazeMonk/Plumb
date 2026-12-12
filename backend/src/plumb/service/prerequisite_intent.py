"""Pure fixed-action admission before any shared-environment cancellation."""

from plumb.contracts.lab import LabAuthorization
from plumb.contracts.prerequisite import COLLECTION, DIAGNOSTICS
from plumb.kernel.delivery_identity import normalize_criterion_ids
from plumb.service.prerequisite_admission import admit
from plumb.service.prerequisites import _owns_request


def request_spec(work, session, args):
    spec = args['spec']
    criteria = normalize_criterion_ids(spec.get('criterion_ids'), session, path='spec', acceptance=work.acceptance)
    return {**spec, 'criterion_ids': criteria}


def fixed_diagnostic(service, store, evidence, work, session, name, args):
    if name == 'plumb_prerequisite_request':
        spec, grant = admit(store, evidence, work.task_id, work, request_spec(work, session, args))
        # Replacement validity is also pure. A bad replacement must not cancel peers
        # before request() reaches the same check inside its resource window.
        service._replacement(store, work, spec, grant)
        return spec['action_kind'] in DIAGNOSTICS
    if name != 'plumb_prerequisite_execute':
        return False
    loaded = store._repo.load(COLLECTION, args['request_id'])
    if not _owns_request(loaded, work.task_id, work, False):
        raise ValueError('Only the assigned preparation worker can execute this request.')
    grant = store._repo.load('lab_authorizations', work.task_id)
    if grant is None or not LabAuthorization.from_dict(grant[0]).allow_setup:
        raise ValueError('unauthorized: fixed preparation requires setup authorization.')
    return loaded[0]['action_kind'] in DIAGNOSTICS
