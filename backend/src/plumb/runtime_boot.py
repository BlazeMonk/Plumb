"""Shared CLI/API configuration loading before constructing the execution service."""

import os

from plumb.runtime_config import apply_model_config, load_runtime_config


def configure_runtime(workspace, default_transport='exec'):
    config = load_runtime_config(workspace)
    apply_model_config(config)
    node = config.compute_node_public()
    has_tools = bool(node and node['dedicated'] and node['authorized'])
    has_tools = has_tools or bool(config.research.get('external_services'))
    if has_tools and os.environ.get('PLUMB_CODEX_TRANSPORT') == 'exec':
        raise ValueError('Configured lab/service tools require PLUMB_CODEX_TRANSPORT=app-server.')
    return config, 'app-server' if has_tools else default_transport


def terminal_defaults(workspace):
    from plumb.cli.terminal_settings import TerminalSettings

    config = load_runtime_config(workspace)
    if config.source != 'plumb.json':
        return None
    roots = config.research.get('read_roots', [])
    # An existing unified config is authoritative, including an empty local read scope.
    # Falling back here silently redirected remote tasks into stale terminal.json directories.
    scope = config.research.get('scope', 'Research within configured local paths and dedicated laboratory.')
    return TerminalSettings(scope, tuple(roots), lab_observation=config.research.get('lab_observation'))
