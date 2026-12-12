"""Parse imported bytes in a bounded child; target code is never imported or executed."""

import base64
import json
import sys

from plumb.adapters.jar_analysis import analyze_jar
from plumb.adapters.source_analysis import analyze_source
from plumb.adapters.source_dynamic import _invoke, _require_success
from plumb.contracts.artifact import Finding


def analyze_bounded(content, kind, deadline, cancelled, lock_fd, on_spawn=None):
    args = [sys.executable, '-m', 'plumb.adapters.parser_worker', kind, str(lock_fd)]
    result, stopped = _invoke(args, deadline, cancelled, base64.b64encode(content).decode(),
                              lock_fd=lock_fd, on_spawn=on_spawn, output_limit=32 * 1024 * 1024)
    if stopped:
        raise RuntimeError(f'{kind} extraction stopped: {stopped}.')
    _require_success(result, f'{kind} extraction')
    body = json.loads(result.stdout)
    return tuple(Finding(**row) for row in body['findings']), tuple(body['limitations'])


def main():
    # Syntax trees and compressed archives are untrusted input, even though their bytes have
    # been authorized for reading. The original guardian enforces duration and process cleanup.
    kind = sys.argv[1]
    content = base64.b64decode(sys.stdin.buffer.read(96 * 1024 * 1024 + 1), validate=True)
    lock_fd = int(sys.argv[2])
    if kind == 'source':
        findings, limitations = analyze_source(content)
    elif kind == 'jar':
        findings, limitations = analyze_jar(content, lock_fd=lock_fd, inherited_group=True)
    else:
        from plumb.adapters.decompilers import decompile
        findings, limitations = decompile(content, kind, lock_fd=lock_fd)
    print(json.dumps({'findings': [row.as_dict() for row in findings],
                      'limitations': limitations}, ensure_ascii=False))


if __name__ == '__main__':
    main()
