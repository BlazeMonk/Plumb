"""Executor abstraction (docs/03 §1) — the only interface the kernel depends on.

The kernel never imports Codex; it imports ``Executor`` and calls ``run``. Codex is
verified implementation #1 (docs/03 stance), not a binding. A controlled fake executor
(tests) satisfies this same interface, which is what makes the P1 scheduling loop unit-
testable without a real model (docs/02 §3 / docs/06 §6).
"""

from abc import ABC, abstractmethod
from dataclasses import replace

from plumb.contracts import SessionRequest, SessionResult


class ExecutorError(RuntimeError):
    """Execution failed; cleanup certainty tells the kernel whether its slot can be released."""

    def __init__(self, message: str, *, cleanup_confirmed: bool = True,
                 partial_result: SessionResult | None = None, raw_stdout: str | None = None,
                 diagnostics: dict | None = None):
        super().__init__(message)
        self.cleanup_confirmed = cleanup_confirmed
        # Failure observations can charge a lower bound, never authorize an output or claim
        # complete metering of a process that did not finish its protocol successfully.
        self.partial_result = (replace(partial_result, output=None, stop_reason='executor_error',
                                       usage=replace(partial_result.usage, complete=False))
                               if partial_result is not None else None)
        self.raw_stdout = raw_stdout
        self.diagnostics = {} if diagnostics is None else diagnostics


class Executor(ABC):
    @abstractmethod
    def run(self, request: SessionRequest) -> SessionResult:
        """Run within the request's boundaries, or return a stop reason without acceptable output.

        Time and cancellation are runtime controls; token/cost thresholds use reported usage.
        Cancellation/timeout returns only after execution has stopped, with partial usage kept.
        """
        raise NotImplementedError
