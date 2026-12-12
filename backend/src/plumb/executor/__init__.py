"""Executor plane (docs/03): the Executor contract + Codex implementation #1."""

from plumb.executor.base import Executor
from plumb.executor.codex import CodexError, CodexExecutor

__all__ = ['Executor', 'CodexExecutor', 'CodexError']
