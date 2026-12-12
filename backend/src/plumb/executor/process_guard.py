"""Launch only after the parent has persisted ownership and sent a complete handshake."""

import json
import os
import select
import signal
import subprocess
import sys
import time

POLL_SECONDS = 0.05
WRITE_CHUNK_BYTES = 64 * 1024


def main():
    # EOF before a complete message means the coordinator died before authorizing this launch.
    try:
        message = json.load(sys.stdin)
    except (ValueError, OSError):
        return 125
    descriptor = int(sys.argv[1])
    if os.getppid() != message['parent_pid']:
        return 125
    timeout = message['timeout_s']
    deadline = time.monotonic() + timeout if timeout is not None else None
    stopping = [False]
    signal.signal(signal.SIGTERM, lambda *_: stopping.__setitem__(0, True))
    try:
        process = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE, pass_fds=(descriptor,))
    except FileNotFoundError:
        return 127
    pending = message['prompt'].encode()
    if not _write_stdin(process, pending, deadline, stopping, message['parent_pid']):
        _terminate_owned_group()
    while process.poll() is None:
        if _stopped(deadline, stopping, message['parent_pid']):
            _terminate_owned_group()
        select.select((), (), (), POLL_SECONDS)
    # The parent may have disappeared between the last poll and the child's completion.
    if os.getppid() != message['parent_pid']:
        _terminate_owned_group()
    return process.returncode


def _write_stdin(process, pending, deadline, stopping, parent_pid):
    fd = process.stdin.fileno()
    os.set_blocking(fd, False)
    view = memoryview(pending)
    while view:
        if _stopped(deadline, stopping, parent_pid):
            return False
        _, writable, _ = select.select((), (fd,), (), POLL_SECONDS)
        if not writable:
            continue
        try:
            written = os.write(fd, view[:WRITE_CHUNK_BYTES])
        except BlockingIOError:
            continue
        except BrokenPipeError:
            break  # A child may intentionally finish without consuming the full prompt.
        view = view[written:]
    try:
        process.stdin.close()
    except BrokenPipeError:
        pass
    return True


def _stopped(deadline, stopping, parent_pid):
    return (stopping[0] or os.getppid() != parent_pid
            or (deadline is not None and time.monotonic() >= deadline))


def _terminate_owned_group():
    # This process created/owns its session group. Recovery never signals a persisted PID which
    # might have been reused; the original guardian performs the bounded orphan cleanup itself.
    os.killpg(os.getpgrp(), signal.SIGTERM)
    time.sleep(0.3)
    os.killpg(os.getpgrp(), signal.SIGKILL)


if __name__ == '__main__':
    raise SystemExit(main())
