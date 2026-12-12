"""Field diagnostics for deterministic errors at the host-tool input boundary."""


class ToolArgumentError(ValueError):
    def __init__(self, message, *, field, expected=None, actual=None, missing=(), extra=()):
        super().__init__(message)
        self.validation = {'field': field, 'expected': expected, 'actual': actual,
                           'missing': list(missing), 'extra': list(extra)}

    def result(self):
        return {'status': 'failed', 'code': 'invalid_tool_arguments', 'error': str(self),
                'deterministic': True, 'validation': self.validation,
                'guidance': self._guidance()}

    def _guidance(self):
        instructions = []
        if self.validation['extra']:
            instructions.append('Remove unexpected keys ' + repr(self.validation['extra'])
                + ' entirely from the named object; empty strings or null values still leave the keys present.')
        if self.validation['missing']:
            instructions.append('Supply required keys ' + repr(self.validation['missing'])
                + ' using the declared tool schema.')
        if not instructions:
            instructions.append('Correct the named field to the declared type and allowed values.')
        return ' '.join(instructions) + (' Do not change unrelated valid fields or add tool-description '
            'metadata. Retry only after correcting the named fields; repeated invalid calls, '
            'including unchanged arguments under another call ID, can stop this attempt.')


def value_type(value):
    return {str: 'string', dict: 'object', list: 'array', int: 'integer', float: 'number',
            bool: 'boolean', type(None): 'null'}.get(type(value), type(value).__name__)


class ArtifactValidationError(ValueError):
    def __init__(self, diagnostic):
        super().__init__(diagnostic['message'])
        self.diagnostic = diagnostic

    def result(self):
        return {
            'status': 'failed',
            'code': 'artifact_validation_failed',
            'error': str(self),
            'deterministic': True,
            'staging_status': 'not_staged',
            'validation': self.diagnostic,
            'guidance': (
                'Tool arguments were accepted; artifact content failed validation. '
                'Regenerate the named file from structured records, validate it, '
                'then submit the corrected bytes. Do not repeat unchanged content.'
            ),
        }
