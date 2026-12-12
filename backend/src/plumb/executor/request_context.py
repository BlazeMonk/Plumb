"""Copy host-owned process constraints without resolving credentials or attaching tools."""

from dataclasses import replace


def host_constraint_fields(config):
    return {'denied_read_paths': tuple(config.secret_paths()),
            'secret_env_names': tuple(config.secret_env_names())}


def project_host_constraints(request, config):
    # Run-only executors and hosts without runtime configuration retain their injection seam.
    return replace(request, **host_constraint_fields(config)) if config is not None else request
