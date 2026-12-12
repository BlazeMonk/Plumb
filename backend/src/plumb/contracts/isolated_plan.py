"""The planner hands off intentions; the deployment expert later binds runtime probes."""


def _object(properties, required=None, *, additional=False):
    return {'type': 'object', 'properties': properties,
            'required': list(properties) if required is None else required, 'additionalProperties': additional}


def handoff_fields():
    text = {'type': 'string', 'minLength': 1}
    planned = {'type': 'string', 'enum': ['planned']}
    health = _object({'kind': {'type': 'string', 'enum': ['process', 'tcp', 'http']},
                      'state': planned, 'source_ref': text})
    return {'steps': {'type': 'array', 'items': text, 'minItems': 1},
            'service_identity': _object({'plan': text, 'source_ref': text}),
            'health_checks': {'type': 'array', 'items': health, 'minItems': 1},
            'teardown': _object({'scope': text, 'state': planned}),
            'isolation_blueprint': blueprint_schema()}


def blueprint_schema():
    text = {'type': 'string', 'minLength': 1}
    base = _object({key: {'type': ['string', 'null']} for key in
                    ('name', 'version', 'arch', 'format', 'source_ref', 'evidence_ref')})
    gap = _object({'tool': {'type': 'string', 'enum': ['docker', 'qemu', 'qemu-img', 'podman']},
                   'gap_owner': {'type': 'string', 'enum': ['env_doctor']},
                   'install_source': text, 'recheck': text})
    return _object({'selected_machine_ref': text,
                    'carrier': {'type': 'string', 'enum': ['container', 'qemu_vm', 'dedicated_vm', 'isolated_rootfs']},
                    'rationale': text, 'primary_base_os': base,
                    'capability_gaps': {'type': 'array', 'items': gap}}, additional=True)
