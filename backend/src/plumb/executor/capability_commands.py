"""Display explicit self-check commands without executing or interpreting their arguments."""

from pathlib import Path
import shlex
import sys


def executor_command(workspace, action, arguments=(), *, environment=()):
    launcher = Path(__file__).resolve().parents[4] / 'plumb'
    prefix = [str(launcher)] if launcher.is_file() else [sys.executable, '-m', 'plumb.cli.main']
    if environment:
        prefix = ['env', *environment, *prefix]
    return shlex.join([*prefix, '--workspace', str(workspace), 'executor', action, *arguments])
