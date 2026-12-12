"""Adapters for operator-provisioned FernFlower and licensed offline Hex-Rays tools.

These programs interpret frozen artifact bytes; they never execute the target. Missing tools,
licenses or OS isolation remain explicit blockers. No download, installation or checksum policy.
"""

import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import zipfile
from itertools import islice
from pathlib import Path

from plumb.contracts.artifact import Finding

MAX_OUTPUT = 16 * 1024 * 1024
MAX_SCRATCH_FSIZE = 2 * 1024 * 1024 * 1024
MAX_ENTRIES = 4096


def configuration(kind):
    variable = 'PLUMB_FERNFLOWER_JAR' if kind == 'jar_decompile' else 'PLUMB_IDA_EXECUTABLE'
    selected = os.environ.get(variable)
    if not selected or not Path(selected).is_absolute() or not Path(selected).is_file():
        return None, f'{kind} requires an existing absolute {variable} path; no tool is downloaded.'
    if kind == 'elf_decompile' and os.environ.get('PLUMB_IDA_LICENSED') != '1':
        return None, 'ELF decompilation requires explicit PLUMB_IDA_LICENSED=1 and an offline license.'
    executable = shutil.which('java') if kind == 'jar_decompile' else shutil.which(selected)
    sandbox = shutil.which('sandbox-exec' if sys.platform == 'darwin' else 'bwrap')
    if executable is None or sandbox is None:
        return None, 'Static decompilation requires its executable and OS network/write sandbox.'
    try:
        roots = _configured_reads()
    except ValueError as error:
        return None, str(error)
    return {'kind': kind, 'tool': str(Path(selected).resolve()), 'read_roots': roots,
            'executable': str(Path(executable).resolve()), 'sandbox': sandbox}, None


def _configured_reads():
    values = json.loads(os.environ.get('PLUMB_STATIC_TOOL_READ_ROOTS', '[]'))
    if not isinstance(values, list):
        raise ValueError('PLUMB_STATIC_TOOL_READ_ROOTS must be a JSON array of explicit local paths.')
    for value in values:
        if not isinstance(value, str) or not Path(value).is_absolute() or not Path(value).exists():
            raise ValueError('Static tool read roots must be existing absolute local paths.')
    return [str(Path(value).resolve()) for value in values]


def decompile(content, kind, *, lock_fd):
    config, reason = configuration(kind)
    if config is None:
        raise ValueError(reason)
    with tempfile.TemporaryDirectory(prefix='plumb-decompile-') as temporary:
        root = Path(temporary).resolve()
        source = root / ('input.jar' if kind == 'jar_decompile' else 'input.elf')
        source.write_bytes(content)
        source.chmod(0o444)
        destination = root / 'output'
        destination.mkdir()
        command = _command(config, source, destination)
        # The outer parser guardian enforces the remaining task deadline and persists this
        # process group. Keeping the lock in this child also covers ordinary JVM/IDA execution.
        _execute(config, root, command, lock_fd)
        findings = _java_output(destination) if kind == 'jar_decompile' else _ida_output(destination)
        if not findings:
            raise RuntimeError(f'{kind} produced no reconstructed source; no analysis is claimed.')
        limits = ('Reconstructed source from an external tool, not original source or runtime proof.',
                  'Only emitted functions/classes are covered; omitted or failed bodies remain unexamined.',
                  f'Tool: {config["tool"]}; no tool version or license validation is inferred from output.')
        return tuple(findings), limits


def _execute(config, root, command, lock_fd):
    # This adapter runs inside the dedicated parser child, so the inherited file-size cap
    # cannot change the coordinator's limits. Allow multi-hundred-MiB decompiler scratch/IDB
    # files while _read_output/_count still cap returned evidence at MAX_OUTPUT (16 MiB).
    _soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    fsize_limit = (MAX_SCRATCH_FSIZE if hard in (resource.RLIM_INFINITY, -1)
                   else min(MAX_SCRATCH_FSIZE, hard))
    resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_limit, fsize_limit))
    (root / 'home').mkdir()
    (root / 'tmp').mkdir()
    environment = {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'HOME': str(root / 'home'),
                   'TMPDIR': str(root / 'tmp'), 'TVHEADLESS': '1'}
    with (root / 'tool.log').open('wb') as log:
        result = subprocess.run(_sandbox(config, root, command, lock_fd), cwd=root, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, pass_fds=(lock_fd,),
                                timeout=300, check=False, env=environment)
    if result.returncode:
        with (root / 'tool.log').open('rb') as log:
            detail = log.read(4096).decode('utf-8', 'replace')
        raise RuntimeError(f'{config["kind"]} failed ({result.returncode}): {detail}')


def _command(config, source, destination):
    if config['kind'] == 'jar_decompile':
        return [config['executable'], '-Xmx512m', '-jar', config['tool'], str(source), str(destination)]
    # Official batch interface; omit -errs/-lumina, which would enable external transfers.
    return [config['executable'], '-A', f'-Ohexrays:-nosave:{destination / "pseudocode.c"}:ALL',
            str(source)]


def _sandbox(config, root, command, lock_fd):
    reads = _system_reads() + [config['tool'], config['executable'], *config.get('read_roots', ()), str(root)]
    if sys.platform == 'darwin':
        read_rules = ''.join(f'(subpath {json.dumps(path)})' for path in reads)
        profile = ('(version 1)(allow default)(deny network*)(deny file-write*)(deny file-read-data)'
                   f'(allow file-read-data {read_rules})'
                   f'(allow file-write* (subpath {json.dumps(str(root))}))(allow file-write* '
                   '(literal "/dev/null"))')
        return [config['sandbox'], '-p', profile, *command]
    mounts = [argument for path in dict.fromkeys(reads) if path != str(root)
              for argument in ('--ro-bind', path, path)]
    return [config['sandbox'], '--die-with-parent', '--unshare-net', '--unshare-pid',
            '--sync-fd', str(lock_fd), '--tmpfs', '/', *mounts,
            '--bind', str(root), str(root), '--dev', '/dev', '--proc', '/proc', '--dir', '/run',
            '--chdir', str(root), '--', *command]


def _system_reads():
    paths = ['/usr/bin', '/usr/lib', '/usr/lib64', '/usr/libexec', '/usr/share/java',
             '/usr/share/zoneinfo', '/bin', '/lib', '/lib64', '/sbin', '/etc/ld.so.cache', '/etc/localtime',
             '/dev/null', '/dev/random', '/dev/urandom']
    if sys.platform == 'darwin':
        paths += ['/System/Library', '/Library/Java/JavaVirtualMachines',
                  '/private/etc/localtime', '/private/etc/hosts']
    return [path for path in paths if Path(path).exists()]


def _java_output(destination):
    findings, total = [], 0
    entries = list(islice(destination.rglob('*'), MAX_ENTRIES + 1))
    if len(entries) > MAX_ENTRIES:
        raise ValueError('Decompiler output exceeds 4096 filesystem entries.')
    for path in sorted(entries):
        if path.is_symlink():
            raise ValueError('Decompiler output cannot contain symbolic links.')
        for name, raw in _java_records(path, destination):
            total = _count(total, len(raw))
            _append_java(findings, name, raw)
    return findings


def _java_records(path, destination):
    if path.suffix == '.java':
        yield str(path.relative_to(destination)), _read_output(path)
        return
    if path.suffix not in ('.jar', '.zip'):
        return
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > MAX_ENTRIES:
            raise ValueError('Decompiler output exceeds 4096 archive entries.')
        for item in archive.infolist():
            if not item.filename.endswith('.java'):
                continue
            _count(0, item.file_size)
            if len(item.filename) > 4096:
                raise ValueError('Decompiler output exceeds the source name limit.')
            # Archive names are labels only; no entry is ever extracted to the host.
            yield item.filename, archive.read(item)


def _append_java(findings, name, raw):
    if len(findings) >= MAX_ENTRIES or len(name) > 4096:
        raise ValueError('Decompiler output exceeds the source entry or name limit.')
    text = raw.decode('utf-8')
    if text.strip():
        findings.append(Finding('reconstructed_source', name, 1, text))


def _ida_output(destination):
    path = destination / 'pseudocode.c'
    if not path.is_file() or path.is_symlink():
        return []
    text = _read_output(path).decode('utf-8')
    return [Finding('reconstructed_source', 'pseudocode.c', 1, text)] if text.strip() else []


def _read_output(path):
    with path.open('rb') as stream:
        raw = stream.read(MAX_OUTPUT + 1)
    _count(0, len(raw))
    return raw


def _count(previous, size):
    if previous + size > MAX_OUTPUT:
        raise ValueError('Decompiler output exceeds the 16 MiB evidence limit.')
    return previous + size
