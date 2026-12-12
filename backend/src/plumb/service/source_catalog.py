"""Revocable acquisition and explicit version import, independent of model execution."""

import http.client
import os
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from plumb.contracts.source_permit import identifier, loopback_url, source_permit
from plumb.service.artifact_import import _files
from plumb.persistence.session_runtime import execution_lock

PERMITS = 'source_permits'
RECEIPTS = 'source_receipts'


class SourceCatalog:
    def __init__(self, service):
        self.store, self.ids = service._store, service._ids
        self.product = service._kernel._product_id
        self.root = self.store._repo.path.with_suffix('.sources')

    def _key(self, value):
        return f'{self.product}:{identifier(value)}'

    def list(self):
        return {name: [{**body, 'revision': revision} for _id, body, revision
                       in self.store._repo.list_collection(collection)
                       if body['product_id'] == self.product]
                for name, collection in (('permits', PERMITS), ('receipts', RECEIPTS),
                                         ('audit', 'source_audit'))}

    def authorize(self, spec, *, authorize_source=False):
        if authorize_source is not True:
            raise ValueError('Source access requires explicit authorize_source=true.')
        spec = source_permit(spec)
        body = {**spec, 'product_id': self.product, 'enabled': True, 'simulation': True}
        with self.store.transaction() as store:
            store._repo.save(PERMITS, self._key(spec['permit_id']), body, 0)
            self._audit(store, spec['permit_id'], 'authorized')
        return body

    def revoke(self, permit_id):
        with self.store.transaction() as store:
            body, revision = self._load(store, PERMITS, permit_id)
            body = {**body, 'enabled': False}
            store._repo.save(PERMITS, self._key(permit_id), body, revision)
            self._audit(store, permit_id, 'revoked')
        return body

    def download(self, permit_id, request_id):
        identifier(request_id)
        with self._request_lock(request_id):
            return self._download(permit_id, request_id)

    def _request_lock(self, request_id):
        return execution_lock(self.root / self.product / '.requests' / f'{identifier(request_id)}.lock')

    def recover(self, request_id):
        # Acquiring a dead owner's lock proves this read-only client has ended. Never replay its
        # GET or publish a possibly partial file merely because an invocation has disappeared.
        with self._request_lock(request_id):
            with self.store.transaction() as store:
                receipt, _ = self._load(store, RECEIPTS, request_id)
                if receipt['status'] != 'acquiring':
                    return receipt
                return self._failed_in(store, receipt, 'Interrupted source acquisition closed without replay.')

    def _download(self, permit_id, request_id):
        with self.store.transaction() as store:
            previous = store._repo.load(RECEIPTS, self._key(request_id))
            if previous:
                return self._previous(previous[0], permit_id)
            permit = self._current(store, permit_id)
            receipt = {'request_id': request_id, 'permit_id': permit_id,
                       'product_id': self.product, 'status': 'acquiring', 'simulation': True}
            store._repo.save(RECEIPTS, self._key(request_id), receipt, 0)
            self._audit(store, permit_id, 'acquisition_started', request_id=request_id)
        try:
            content = self._acquire(permit)
        except (OSError, ValueError, http.client.HTTPException) as error:
            return self._failed(receipt, str(error))
        return self._publish(permit, receipt, content)

    def _acquire(self, permit):
        deadline = time.monotonic() + permit['timeout_s']
        with _source_stream(permit) as (stream, expected):
            if expected is not None and expected > permit['max_bytes']:
                raise ValueError('Source exceeds the permitted byte limit.')
            chunks, count = [], 0
            while True:
                self._current(self.store, permit['permit_id'])
                if time.monotonic() >= deadline:
                    raise ValueError('Source acquisition timed out.')
                chunk = stream.read(min(65536, permit['max_bytes'] - count + 1))
                if not chunk:
                    break
                count += len(chunk)
                if count > permit['max_bytes']:
                    raise ValueError('Source exceeds the permitted byte limit.')
                chunks.append(chunk)
            if expected is not None and count != expected:
                raise ValueError('Source transfer is incomplete.')
        return b''.join(chunks)

    def _publish(self, permit, receipt, content):
        folder = self.root / self.product / receipt['request_id']
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / {'source': 'source.txt', 'jar': 'artifact.jar', 'elf': 'artifact.elf'}[
            permit['artifact_type']]
        with NamedTemporaryFile(dir=folder) as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            os.chmod(temporary.name, 0o444)
            with self.store.transaction() as store:
                try:
                    self._current(store, permit['permit_id'])
                except ValueError as error:
                    return self._failed_in(store, receipt, str(error))
                os.link(temporary.name, path)
                result = {**receipt, 'status': 'imported', 'path': str(path.resolve()),
                          'artifact_type': permit['artifact_type'], 'version': permit['version'],
                          'license': permit['license'], 'bytes': len(content)}
                store._repo.save(RECEIPTS, self._key(receipt['request_id']), result, 1)
                self._audit(store, permit['permit_id'], 'imported', request_id=receipt['request_id'])
        return result

    def selections(self, receipt_ids):
        if not isinstance(receipt_ids, list):
            raise ValueError('source_receipts must be a list of receipt identifiers.')
        selections = []
        for request_id in receipt_ids:
            body, _ = self._load(self.store, RECEIPTS, request_id)
            self._current(self.store, body['permit_id'])
            if body['status'] != 'imported':
                raise ValueError('Source acquisition is not complete.')
            selections.append({key: body[key] for key in ('path', 'artifact_type', 'version')})
        return selections

    def bind(self, store, task_id, receipt_ids):
        """Recheck acquisition permission atomically with the task's independent snapshot grant."""
        for request_id in receipt_ids:
            receipt, _ = self._load(store, RECEIPTS, request_id)
            permit = self._current(store, receipt['permit_id'])
            if receipt['status'] != 'imported':
                raise ValueError('Source acquisition is not complete.')
            store.append_event(self.ids.mint('evt'), {
                'task_id': task_id, 'kind': 'source_bound', 'simulation': True,
                'request_id': request_id, 'permit_id': receipt['permit_id'],
                'license': permit['license'], 'location': permit['location'],
                'version': receipt['version'], 'path': receipt['path'],
                'reason': 'Frozen bytes now follow this Task authorization; no further acquisition.'})

    def _current(self, store, permit_id):
        body, _revision = self._load(store, PERMITS, permit_id)
        if not body['enabled']:
            raise ValueError('Source permit is revoked.')
        if not body['not_before'] <= time.time() < body['expires_at']:
            raise ValueError('Source permit is outside its validity window.')
        return body

    def _load(self, store, collection, name):
        row = store._repo.load(collection, self._key(name))
        if row is None:
            raise ValueError('Unknown source permit or receipt.')
        return row

    def _previous(self, receipt, permit_id):
        if receipt['permit_id'] != permit_id:
            raise ValueError('Source request id already belongs to another permit.')
        if receipt['status'] == 'acquiring':
            raise ValueError('Original source acquisition is unresolved; it cannot be replayed.')
        return receipt

    def _failed(self, receipt, reason):
        with self.store.transaction() as store:
            return self._failed_in(store, receipt, reason)

    def _failed_in(self, store, receipt, reason):
        result = {**receipt, 'status': 'failed', 'reason': reason}
        store._repo.save(RECEIPTS, self._key(receipt['request_id']), result, 1)
        self._audit(store, receipt['permit_id'], 'failed', request_id=receipt['request_id'], reason=reason)
        return result

    def _audit(self, store, permit_id, action, **detail):
        store._repo.save('source_audit', self.ids.mint('source-audit'), {
            'product_id': self.product, 'permit_id': permit_id, 'action': action,
            'by': 'operator', 'simulation': True, **detail}, 0)


@contextmanager
def _source_stream(permit):
    location = permit['location']
    if not location.startswith('http://'):
        from io import BytesIO
        # The existing descriptor walk rejects links and nonregular files without executing data.
        files = _files(Path(location), max_bytes=permit['max_bytes'], directories=False)
        _path, content = next(files)
        if next(files, None) is not None:
            raise ValueError('Source permits select one file; directories use local artifact import.')
        with BytesIO(content) as stream:
            yield stream, len(content)
        return
    host, port, path = loopback_url(location)
    connection = http.client.HTTPConnection(host, port, timeout=permit['timeout_s'])
    try:
        connection.request('GET', path, headers={'Accept-Encoding': 'identity'})
        response = connection.getresponse()
        if response.status != 200 or response.getheader('Content-Encoding', 'identity') != 'identity':
            raise ValueError('Source HTTP status or encoding is not permitted; redirects are not followed.')
        size = response.getheader('Content-Length')
        yield response, int(size) if size is not None else None
    finally:
        connection.close()
