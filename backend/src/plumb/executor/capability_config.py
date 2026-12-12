"""Match home-bound configuration observations without reinterpreting old receipts."""

from pathlib import Path


SYSTEM_CONFIG_PATH = Path('/etc/codex/config.toml')


def ignored_user_layer(path, codex_home):
    # Codex skips a project .codex directory that is the same as CODEX_HOME. A file
    # symlink in a different directory is still a project layer, so resolve only its parent.
    path = Path(path)
    # A shared file still loads through its system role when the user layer is ignored.
    if path == SYSTEM_CONFIG_PATH:
        return False
    return path.name == 'config.toml' and path.parent.resolve() == Path(codex_home)


def _full_identity(identity):
    return (isinstance(identity, dict) and type(identity.get('version')) is int
            and identity['version'] == 2 and identity.get('home_contract') == 'plumb_host_cwd/v1'
            and identity.get('scope') == 'all_config_files')


def receipt_config_identity(identity, transport):
    if not _full_identity(identity):
        raise ValueError('Current configuration identity must use the host-home v2 envelope.')
    if transport != 'exec':
        return identity
    return {**identity, 'scope': 'exec_without_user_config',
            'files': [row for row in identity['files']
                      if not ignored_user_layer(row['path'], identity['codex_home'])]}


def config_identity_matches(recorded, current, transport):
    # Lists and v1 cannot prove which home the old child actually loaded. Preserve
    # those observations, but never upgrade them into the new host-home contract.
    if (not _full_identity(current) or not isinstance(recorded, dict)
            or type(recorded.get('version')) is not int or recorded['version'] != 2):
        return False
    return recorded == receipt_config_identity(current, transport)
