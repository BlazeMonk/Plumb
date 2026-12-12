"""One boundary for the deployment_spec shape used by environment registration."""

from plumb.contracts.lab_verify import validation
from plumb.contracts.tool_errors import ToolArgumentError, value_type

EXAMPLE = {'runtime': 'http', 'readiness': {'service': {'kind': 'docker', 'name': 'actual-container'},
           'ports': [8080], 'http': {'url': 'http://127.0.0.1:8080/', 'status': 200}}}


def runtime_spec(details):
    if not isinstance(details, dict):
        raise ToolArgumentError('details must contain runtime and readiness directly.', field='details',
                                expected=EXAMPLE, actual=value_type(details))
    keys = {'runtime', 'readiness'}
    if set(details) != keys:
        raise ToolArgumentError('For deployment_spec, put only runtime and readiness in details; '
                                'put explanations in summary.', field='details', expected=EXAMPLE,
                                missing=sorted(keys - set(details)), extra=sorted(set(details) - keys))
    if details['runtime'] not in ('http', 'tcp'):
        raise ToolArgumentError('Choose runtime=http or tcp.', field='details.runtime',
                                expected=['http', 'tcp'], actual=details['runtime'])
    try:
        readiness = validation(details['readiness'])
    except ValueError as error:
        raise ToolArgumentError(str(error), field='details.readiness', expected=EXAMPLE['readiness']) from error
    if details['runtime'] == 'http' and 'http' not in readiness:
        raise ToolArgumentError('HTTP readiness needs the actual application endpoint.',
                                field='details.readiness.http', expected=EXAMPLE['readiness']['http'])
    return {'runtime': details['runtime'], 'readiness': readiness}
