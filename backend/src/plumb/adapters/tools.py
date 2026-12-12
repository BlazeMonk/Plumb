"""Artifact tool axis: Python AST, JDK symbols, configured FernFlower or licensed Hex-Rays.

No tool creates a methodology identity. Explicitly configured deeper tools never silently fall
back to symbols on failure; missing tools and licensing remain visible blockers.
"""

import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from typing import Callable

from plumb.adapters.decompilers import configuration
from plumb.adapters.jar_analysis import analyze_jar
from plumb.adapters.source_analysis import analyze_source
from plumb.adapters.parser_worker import analyze_bounded
from plumb.contracts.artifact import ELF, JAR, SOURCE, Finding

Analyze = Callable[[bytes], tuple[tuple[Finding, ...], tuple[str, ...]]]


@dataclass(frozen=True, slots=True)
class ToolBinding:
    name: str
    available: bool
    analyze: Analyze | None = None
    unavailable_reason: str | None = None


class ToolShelf:
    def __init__(self, bindings=None, *, deadline=None, cancelled=None, lock_fd=None, on_spawn=None):
        self._bindings = bindings if bindings is not None else _default_bindings(
            deadline, cancelled, lock_fd, on_spawn)

    def binding(self, artifact_type: str) -> ToolBinding:
        return self._bindings[artifact_type]


def _default_bindings(deadline=None, cancelled=None, lock_fd=None, on_spawn=None):
    jar = _decompiler('jar_decompile', deadline, cancelled, lock_fd, on_spawn) if os.environ.get(
        'PLUMB_FERNFLOWER_JAR') else _symbols(deadline, cancelled, lock_fd, on_spawn)
    source = (lambda content: analyze_bounded(content, SOURCE, deadline, cancelled, lock_fd, on_spawn)) \
        if lock_fd is not None else analyze_source
    return {SOURCE: ToolBinding('python-ast', True, source), JAR: jar,
            ELF: _decompiler('elf_decompile', deadline, cancelled, lock_fd, on_spawn)}


def _symbols(deadline, cancelled, lock_fd, on_spawn):
    if shutil.which('javap') is None:
        return ToolBinding('jdk-javap', False, unavailable_reason='JAR analysis requires JDK javap on PATH.')
    analyze = (lambda content: analyze_bounded(content, JAR, deadline, cancelled, lock_fd, on_spawn)) \
        if lock_fd is not None else analyze_jar
    return ToolBinding('jdk-javap', True, analyze)


def _decompiler(kind, deadline, cancelled, lock_fd, on_spawn):
    config, reason = configuration(kind)
    if config is None:
        return ToolBinding(kind, False, unavailable_reason=reason)

    def analyze(content):
        end = deadline if deadline is not None else time.monotonic() + 300
        if lock_fd is not None:
            return analyze_bounded(content, kind, end, cancelled, lock_fd, on_spawn)
        # Standalone dispatch has no kernel session; its bounded child still inherits an owner fd.
        with tempfile.TemporaryFile() as ownership:
            return analyze_bounded(content, kind, end, cancelled, ownership.fileno(), on_spawn)

    return ToolBinding(kind, True, analyze)
