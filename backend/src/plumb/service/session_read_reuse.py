"""Reuse only this request's completed reads of unchanged, frozen Session material."""

from pathlib import Path

from plumb.contracts.session_resources import knowledge_documents, snapshot_files
from plumb.service.session_paths import resolve_session_path


class SessionReader:
    def __init__(self, host, request):
        self.host, self.request = host, request
        self.root = Path(request.session_dir).resolve()
        self.sources = {row['path']: {'source_evidence_id': row['evidence_id']}
                        for prefix in ('inputs', 'context/originals')
                        for row in snapshot_files(self.root, prefix)}
        self.sources.update({row['path']: {'document_id': row['doc_id']}
                             for row in knowledge_documents(self.root)})
        self.sources['AGENTS.md'] = {'session_file': 'AGENTS.md'}
        self.reads, self.pending = {}, {}

    def __call__(self, name, args, call_id):
        # Native children share their parent's callback but are independent readers.
        if name != 'plumb_session_read' or call_id.startswith('subagent:'):
            return self.host.call(self.request, name, args, call_id)
        try:
            result = self.host.call(self.request, name, args, call_id, reader=self)
        finally:
            selection = self.pending.pop(call_id, None)
        # A read is reusable only after its ordinary evidence/receipt commit succeeded.
        if selection and _has_content(result) and selection == self._selection(args):
            key, stamp = selection
            self.reads[key] = {'stamp': stamp, 'call_id': call_id,
                               'observation_id': result['host_observation_id']}
        return result

    def read(self, grant, args, call_id):
        selection = self._selection(args)
        if selection:
            key, stamp = selection
            previous = self.reads.get(key)
            if previous and previous['stamp'] == stamp and not args.get('reread', False):
                return self._receipt(args, key[0], previous)
        result = self.host._read_session(self.request, grant, args)
        if selection and _has_content(result):
            self.pending[call_id] = selection
        return result

    def _selection(self, args):
        if args.get('query'):
            return None  # Search pages are selections, not a successful full-content read.
        logical, source = resolve_session_path(self.root, args['path'],
            self.request.allowed_read_roots, self.request.denied_read_paths)
        logical = Path(logical).as_posix()
        if logical not in self.sources or not source.is_file():
            return None
        state = source.stat()
        key = (logical, args.get('pointer', ''), args.get('offset', 0), args.get('limit', 50))
        return key, (str(source), state.st_ino, state.st_size, state.st_mtime_ns)

    def _receipt(self, args, path, previous):
        return {'status': 'succeeded', 'path': path, 'pointer': args.get('pointer', ''),
                **self.sources[path], 'content_omitted': True,
                'reused_from_call_id': previous['call_id'],
                'previous_host_observation_id': previous['observation_id'],
                'reread_action': {'tool': 'plumb_session_read', 'arguments': {**args, 'reread': True}},
                'guidance': 'This exact content was already returned to this Session reader. '
                            'Its body is omitted here; use reread_action to return it in full again. '
                            'This receipt is navigation, not a new research observation. '
                            'Cite the assigned original rather than this retrieval receipt.',
                'executed_shell': False}


def _has_content(result):
    return (result.get('status') == 'succeeded' and not result.get('content_omitted')
            and not result.get('truncated') and result.get('next_offset') is None
            and bool(result.get('text') or result.get('value')))
