"""Poll process pipes while retaining input offsets and one cumulative output owner."""

import os
import select

WRITE_CHUNK_BYTES = 64 * 1024
READ_CHUNK_BYTES = 64 * 1024


def communicate_bounded(process, *, input_bytes, stopped_reason, poll_s=0.05,
                        output_limit=None, on_stdout_chunk=None, captured=None):
    """Append consumed bytes to ``captured`` before invoking a fallible publisher.

    Reusing this state during cleanup drains only unread pipe bytes. No Popen output
    cache participates, and an interrupted stdin is closed without resending its prefix.
    """
    if captured is None:
        captured = {}
    captured.setdefault('stdout', bytearray())
    captured.setdefault('stderr', bytearray())
    pending, sent = memoryview(input_bytes), 0
    for stream in (process.stdin, process.stdout, process.stderr):
        if _is_open(stream):
            os.set_blocking(stream.fileno(), False)
    if not pending:
        _close_stdin(process)
    while True:
        stopped = stopped_reason()
        if stopped is not None:
            return _result(captured, stopped)
        if output_limit is not None and sum(len(captured[key]) for key in ('stdout', 'stderr')) > output_limit:
            return _result(captured, 'output_limit')
        readers = _open_fds((process.stdout, process.stderr))
        writers = _open_fds((process.stdin,)) if sent < len(pending) else []
        ready_read, ready_write, _ = select.select(readers, writers, (), poll_s)
        if ready_write:
            sent = _write_ready(process, pending, sent)
        _read_ready(process, ready_read, captured, on_stdout_chunk)
        if (process.poll() is not None and not _is_open(process.stdin)
                and not _open_fds((process.stdout, process.stderr))):
            return _result(captured, None)


def _write_ready(process, pending, sent):
    try:
        sent += os.write(process.stdin.fileno(), pending[sent:sent + WRITE_CHUNK_BYTES])
    except BlockingIOError:
        return sent
    except BrokenPipeError:
        sent = len(pending)
    if sent == len(pending):
        _close_stdin(process)
    return sent


def _read_ready(process, ready, captured, publish):
    stdout_changed = False
    for name in ('stdout', 'stderr'):
        stream = getattr(process, name)
        if not _is_open(stream) or stream.fileno() not in ready:
            continue
        try:
            chunk = os.read(stream.fileno(), READ_CHUNK_BYTES)
        except BlockingIOError:
            continue
        if not chunk:
            stream.close()
            continue
        captured[name].extend(chunk)
        stdout_changed |= name == 'stdout'
    # A reporting failure must not discard stderr that was ready in the same read batch.
    if stdout_changed and publish is not None:
        publish(bytes(captured['stdout']))


def _result(captured, stopped):
    return bytes(captured['stdout']), bytes(captured['stderr']), stopped


def _open_fds(streams):
    return [stream.fileno() for stream in streams if _is_open(stream)]


def _is_open(stream):
    return stream is not None and not stream.closed


def _close_stdin(process):
    if not _is_open(process.stdin):
        return
    try:
        process.stdin.close()
    except BrokenPipeError:
        pass
