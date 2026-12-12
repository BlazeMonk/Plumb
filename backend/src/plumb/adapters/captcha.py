"""YesCaptcha create/result protocol; authorization comes from the host task broker.

https://docs.yescaptcha.com/en/api/create-task/
https://docs.yescaptcha.com/en/api/get-task-result/
"""

import re
from dataclasses import dataclass, field
from plumb.contracts.web_origin import web_origin

from plumb.adapters.external_http import (
    ExternalServiceError, endpoint, json_request, require_service,
)


@dataclass(frozen=True, slots=True)
class CaptchaReply:
    task_id: str
    status: str
    solution: dict | None = field(default=None, repr=False)
    poll_after_seconds: int = 5

    def public(self):
        return {'provider': 'yescaptcha', 'task_id': self.task_id, 'status': self.status,
                'poll_after_seconds': self.poll_after_seconds if self.status == 'processing' else 0}


class YesCaptcha:
    def __init__(self, config, *, transport=json_request):
        self.config, self.transport = config, transport

    def create_task(self, task, *, authorized=False, allowed_origins=()):
        service = require_service(self.config, 'yescaptcha', authorized)
        if not isinstance(task, dict) or not isinstance(task.get('type'), str) or not task['type']:
            raise ExternalServiceError('Captcha task requires its documented type and parameters.')
        if 'websiteURL' in task:
            _require_origin(task['websiteURL'], allowed_origins)
        reply = self._request(service, 'createTask', {'task': task})
        return _reply(reply)

    def get_task_result(self, task_id, *, authorized=False):
        service = require_service(self.config, 'yescaptcha', authorized)
        if not isinstance(task_id, str) or not task_id.strip():
            raise ExternalServiceError('Captcha result requires a task ID.')
        reply = self._request(service, 'getTaskResult', {'taskId': task_id})
        return _reply(reply, task_id)

    def _request(self, service, method, fields):
        base = endpoint(service.options, 'https://api.yescaptcha.com',
                        ('https://api.yescaptcha.com', 'https://cn.yescaptcha.com'))
        result = self.transport('POST', base + '/' + method,
                                body={'clientKey': service.api_key(), **fields})
        if type(result.get('errorId')) is not int or result['errorId'] != 0:
            code = result.get('errorCode', '')
            code = code if isinstance(code, str) and re.fullmatch(r'ERROR_[A-Z_]+', code) else 'ERROR_SERVICE'
            raise ExternalServiceError(f'YesCaptcha returned {code}.')
        return result


def _reply(value, task_id=None):
    identifier = value.get('taskId', task_id)
    status = value.get('status', 'processing')
    if task_id is not None and ('status' not in value or identifier != task_id):
        raise ExternalServiceError('YesCaptcha result is missing its task status or binding.')
    if not isinstance(identifier, str) or not identifier:
        raise ExternalServiceError('YesCaptcha response lacks a task ID.')
    if status not in ('processing', 'ready'):
        raise ExternalServiceError('YesCaptcha returned an unknown task status.')
    solution = value.get('solution')
    if status == 'ready' and not isinstance(solution, dict):
        raise ExternalServiceError('YesCaptcha ready response lacks its solution.')
    return CaptchaReply(identifier, status, solution if status == 'ready' else None)


def _require_origin(value, allowed):
    try:
        origin = web_origin(value)
    except ValueError:
        raise ExternalServiceError('Captcha websiteURL must be an authorized web URL.') from None
    if origin not in allowed:
        raise ExternalServiceError('Captcha website origin is outside this task authorization.')
