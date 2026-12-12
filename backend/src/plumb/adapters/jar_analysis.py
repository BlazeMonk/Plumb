"""Real JAR bytecode analysis via the JDK's ``javap`` (reproduces experiment C's JAR layer).

Experiment C proved Plumb can statically research a JAR without running it. The rewrite does this with
the already-installed JDK's ``javap`` — a real tool, no FernFlower download needed (docs/00 §4: Plumb
does not build its own decompiler, and we do not pull one in). ``javap -p`` reads a class's bytecode
symbol table and prints its declared class / fields / methods; we enumerate the archive's classes with
the stdlib ``zipfile`` and surface each symbol as a ``Finding``. This is the real thing (code +
integration layers), not a mock (docs/06 §6 不以假充真): the symbols come from the actual bytecode.

What it is NOT (the honest limitations carried on every result): *symbols only*. ``javap -p`` lists
signatures — it does not decompile method bodies, so there is no control/data flow, no call graph, no
line numbers, and no vulnerability confirmation. For that depth a real decompiler (FernFlower/IDA)
would be registered on the tool axis; here the symbol table is what the installed JDK gives, honestly.

This is the ``jar`` tool binding on the tool axis (docs/04 §8), the external-tool counterpart of the
in-process ``source`` binding — both live here in ``plumb.adapters`` (the tool axis), consumed by the
Regime-A pipeline. The bytes are data — read by ``javap``, never loaded or executed.
"""

import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from plumb.contracts.artifact import Finding

LIMITATIONS = (
    'Bytecode symbols only (javap -p): declared class/method/field signatures, not source.',
    'No decompiled bodies, no line numbers, no call graph, no vulnerability confirmation.',
)


def analyze_jar(content: bytes, *, deadline=None, cancelled=None, lock_fd=None, inherited_group=False):
    """Read ``content`` as a JAR and return ``(findings, limitations)`` from its bytecode symbols.

    A non-JAR or an unreadable archive yields no findings (with the limitations still attached, plus a
    note) rather than raising — an artifact that is not a valid JAR is a real, reportable static
    outcome, not a dispatch failure (mirrors ``analyze_source`` on a syntax error).
    """
    with tempfile.TemporaryDirectory() as workdir:
        jar_path = Path(workdir) / 'artifact.jar'
        jar_path.write_bytes(content)
        try:
            class_names = _class_names(jar_path)
        except zipfile.BadZipFile:
            return (), LIMITATIONS + ('Artifact is not a valid JAR/zip; no bytecode symbols read.',)
        findings: list[Finding] = []
        for class_name in class_names:
            if (cancelled and cancelled()) or (deadline is not None and time.monotonic() >= deadline):
                return tuple(findings), LIMITATIONS + ('Extraction stopped by task budget or cancellation.',)
            timeout = min(30, max(0.001, deadline - time.monotonic())) if deadline else 30
            try:
                findings.extend(_symbols(jar_path, class_name, timeout, cancelled, lock_fd, inherited_group))
            except subprocess.TimeoutExpired:
                return tuple(findings), LIMITATIONS + (f'javap timed out while reading {class_name}.',)
        return tuple(findings), LIMITATIONS


def _class_names(jar_path: Path) -> tuple[str, ...]:
    # Enumerate compiled classes by archive entry (``a/b/C.class`` → ``a.b.C``). META-INF is packaging
    # metadata (manifests, signatures), not analysable bytecode, so it is skipped.
    with zipfile.ZipFile(jar_path) as archive:
        return tuple(
            entry[: -len('.class')].replace('/', '.')
            for entry in archive.namelist()
            if entry.endswith('.class') and not entry.startswith('META-INF/')
        )


def _symbols(jar_path: Path, class_name: str, timeout=30, cancelled=None, lock_fd=None, inherited_group=False):
    # ``javap -p`` prints every member incl. private ones from the symbol table — no class is loaded or
    # run. A class javap cannot read (e.g. a newer classfile version) is skipped, not fatal: the other
    # classes still yield their symbols, and the honest limitations already say this is symbols-only.
    args = ['javap', '-p', '-classpath', str(jar_path), class_name]
    result = _invoke_symbols(args, timeout, cancelled, lock_fd, inherited_group)
    if result.returncode != 0:
        return ()
    return tuple(_parse(class_name, result.stdout))


def _invoke_symbols(args, timeout, cancelled, lock_fd, inherited_group=False):
    if lock_fd is None or inherited_group:
        return subprocess.run(args, capture_output=True, text=True, check=False, timeout=timeout,
                              pass_fds=(lock_fd,) if lock_fd is not None else ())
    from plumb.adapters.source_dynamic import _invoke

    result, stopped = _invoke(args, time.monotonic() + timeout, cancelled, lock_fd=lock_fd)
    if stopped:
        raise subprocess.TimeoutExpired(args, timeout)
    return result


def _parse(class_name: str, output: str) -> list[Finding]:
    # One ``javap`` run describes one class: a declaration line ending in '{', then member lines. A
    # member with '(' is a method, otherwise a field. Members are scoped by class name so two classes'
    # same-named members stay distinct subjects downstream. Bytecode carries no source line → line 0.
    findings: list[Finding] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith('Compiled from') or line == '}':
            continue
        if line.endswith('{'):
            findings.append(Finding('class', class_name, 0, detail=line.rstrip(' {')))
            continue
        member = line.rstrip(';')
        if member.endswith('}'):  # a static initializer block ('static {}') is not a named member
            continue
        if '(' in member:
            name = member.split('(', 1)[0].split()[-1]
            findings.append(Finding('method', f'{class_name}#{name}', 0, detail=member))
        else:
            findings.append(Finding('field', f'{class_name}#{member.split()[-1]}', 0, detail=member))
    return findings
