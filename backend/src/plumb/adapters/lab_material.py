"""Identify remote installation materials without executing or extracting their contents."""

import bz2
from contextlib import contextmanager
import contextvars
import gzip
import io
from pathlib import PurePosixPath
import shlex
import stat
import tarfile
import time
import zipfile

from plumb.adapters.lab_material_progress import MaterialProgress

CAPTURE_BYTES = 65536
ARCHIVE_BYTES = 16 * 1024 * 1024
FULL_ARCHIVE_BYTES = 64 * 1024 * 1024
SFTP_INLINE_TAR_BYTES = 2 * 1024 * 1024
SFTP_ARCHIVE_MAX_SECONDS = 30.0
MAX_CANDIDATE_SCAN_NAMES = 50000
MAX_CANDIDATE_MEMBERS = 20
CANCEL_CHECK_INTERVAL_SECONDS = 0.25
LIST_ENTRIES = 200
_ACTIVE_SCAN_PROFILE = contextvars.ContextVar('lab_material_scan_profile', default=None)
_MACHINES = {3: 'x86', 8: 'mips', 20: 'powerpc', 21: 'powerpc64', 40: 'arm',
             62: 'x86_64', 183: 'aarch64', 243: 'riscv'}


@contextmanager
def material_scan_profile(scan_profile):
    token = _ACTIVE_SCAN_PROFILE.set(scan_profile)
    try:
        yield
    finally:
        _ACTIVE_SCAN_PROFILE.reset(token)


def archive_read_limit_bytes(scan_profile=None):
    if scan_profile is None or scan_profile == 'bounded':
        return ARCHIVE_BYTES
    if scan_profile == 'full':
        return FULL_ARCHIVE_BYTES
    raise ValueError('Archive scan profile must be bounded or full.')


class _ThrottledCancel:
    def __init__(self, cancelled, interval=None):
        self._cancelled = cancelled
        self._interval = CANCEL_CHECK_INTERVAL_SECONDS if interval is None else interval
        self._last_checked = None
        self._is_cancelled = False

    def __call__(self, *, force=False):
        if self._cancelled is None:
            return False
        if self._is_cancelled:
            return True
        now = time.monotonic()
        if (not force and self._last_checked is not None
                and now - self._last_checked < self._interval):
            return False
        self._last_checked = now
        if self._cancelled():
            self._is_cancelled = True
            return True
        return False


class _ReadLimit(ValueError):
    def __init__(self, scope, limit=None, *, message=None):
        self.scope = scope
        self.limit = ARCHIVE_BYTES if limit is None else limit
        if message is not None:
            super().__init__(message)
            return
        label = (f'{self.limit // (1024 * 1024)} MiB'
                 if self.limit % (1024 * 1024) == 0 else f'{self.limit} bytes')
        super().__init__(f'Archive inspection reached its {label} {scope} read limit.')


class _Reader:
    def __init__(self, stream, cancelled, limit=None, *, scope='input', file_size=None,
                 on_read=None):
        resolved_limit = ARCHIVE_BYTES if limit is None else limit
        self.stream, self.cancelled, self.limit, self.used = stream, cancelled, resolved_limit, 0
        self._throttled_cancelled = (cancelled if isinstance(cancelled, _ThrottledCancel)
                                     else _ThrottledCancel(cancelled))
        self.scope, self.file_size = scope, file_size
        self.on_read = on_read

    def read(self, size=-1):
        _check_cancelled(self._throttled_cancelled)
        remaining = self.limit - self.used
        requested = remaining + 1 if size < 0 else min(size, remaining + 1)
        chunks, captured = [], 0
        while captured < requested:
            _check_cancelled(self._throttled_cancelled)
            batch = 0
            for data in self._packets(requested - captured):
                _check_cancelled(self._throttled_cancelled)
                batch += len(data)
                self.used += len(data)
                if data and self.on_read:
                    self.on_read(len(data))
                if self.used > self.limit:
                    raise _ReadLimit(self.scope, self.limit)
                chunks.append(data)
            if not batch:
                break
            captured += batch
        return b''.join(chunks)

    def _packets(self, requested):
        readv = getattr(self.stream, 'readv', None)
        if readv is None or self.file_size is None or requested <= 32768:
            yield self.stream.read(min(32768, requested))
            return
        start = self.stream.tell()
        size = min(requested, 4 * 32768, max(0, self.file_size - start))
        blocks = [(start + offset, min(32768, size - offset)) for offset in range(0, size, 32768)]
        if not blocks:
            return
        # Pipeline only this bounded request, not the whole archive. Cancellation may leave
        # these already-sent packets in flight, but cannot schedule another batch.
        batch = 0
        try:
            for data in readv(blocks, max_concurrent_prefetch_requests=4):
                _check_cancelled(self._throttled_cancelled)
                if not data:
                    break
                batch += len(data)
                yield data
        finally:
            if batch:
                self.stream.seek(start + batch)

    def seek(self, *args):
        _check_cancelled(self._throttled_cancelled)
        return self.stream.seek(*args)

    def tell(self):
        return self.stream.tell()

    def seekable(self):
        return True


def inspect_material(sftp, path, *, member=None, offset=0, query=None, scan_profile=None, request=None,
                     cancelled=None, on_output=None):
    """Read one material and fixed platform facts; all paths remain on the remote host."""
    if (type(offset) is not int or offset < 0
            or (member is not None and not isinstance(member, str))
            or (query is not None and not isinstance(query, str))):
        raise ValueError('Material offset must be a nonnegative integer and member/query must be text.')
    if isinstance(query, str) and not query:
        query = None
    effective_profile = scan_profile
    if effective_profile is None and isinstance(request, dict):
        effective_profile = request.get('scan_profile')
    if effective_profile is None:
        effective_profile = _ACTIVE_SCAN_PROFILE.get()
    read_limit = archive_read_limit_bytes(effective_profile)
    throttled = cancelled if isinstance(cancelled, _ThrottledCancel) else _ThrottledCancel(cancelled)
    _check_cancelled(throttled, force=True)
    progress = MaterialProgress(on_output)
    progress.enter('stat')
    attributes = sftp.stat(path)
    if not stat.S_ISREG(attributes.st_mode):
        raise ValueError('Material inspection requires a regular file; inspect directories separately.')
    progress.enter('identify')
    with sftp.open(path, 'rb') as remote:
        source = _Reader(remote, throttled, limit=read_limit, file_size=attributes.st_size,
                         on_read=progress.input_read)
        header = source.read(512)
        kind, metadata = _identify(header, path)
        progress.enter('platform')
        result = {'path': path, 'format': kind, 'bytes': attributes.st_size,
                  'metadata': metadata, 'limitations': [], 'platform': _platform(sftp, throttled)}
        source.seek(0)
        if kind in ('zip', 'jar', 'tar', 'gzip', 'bzip2', 'xz'):
            progress.enter('archive')
            _archive(source, result, member, offset, throttled, progress, query=query)
        elif kind in ('script', 'text'):
            progress.enter('text')
            result['metadata'].update(_text(source, attributes.st_size))
        else:
            result['limitations'].append('Only the file header was identified; internal contents were not unpacked.')
    if member is not None and 'member' not in result and 'selection_error' not in result:
        result['limitations'].append('The requested member was not captured; use official installation documentation.')
    _check_cancelled(throttled, force=True)
    progress.enter('finished')
    return result


def _identify(header, path):
    if header.startswith(b'\x7fELF'):
        return 'elf', _elf(header)
    if header.startswith((b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')):
        return ('jar' if PurePosixPath(path).suffix.lower() == '.jar' else 'zip'), {}
    if header.startswith(b'!<arch>\n'):
        return ('deb' if header[8:24].rstrip(b'/ ') == b'debian-binary' else 'ar'), {}
    if header.startswith(b'\xed\xab\xee\xdb'):
        return 'rpm', {}
    if header[257:262] == b'ustar':
        return 'tar', {}
    for magic, kind in ((b'\x1f\x8b', 'gzip'), (b'BZh', 'bzip2'), (b'\xfd7zXZ\x00', 'xz'),
                        (b'hsqs', 'squashfs'), (b'sqsh', 'squashfs'), (b'UBI#', 'ubi'),
                        (b'\x27\x05\x19\x56', 'uimage')):
        if header.startswith(magic):
            return kind, {}
    if header.startswith(b'#!'):
        return 'script', {'interpreter': header.splitlines()[0].decode('utf-8', errors='replace')}
    try:
        header.decode('utf-8')
    except UnicodeError:
        return 'unknown', {}
    return ('text' if b'\0' not in header else 'unknown'), {}


def _elf(header):
    if len(header) < 20 or header[4] not in (1, 2) or header[5] not in (1, 2):
        return {'architecture': 'unknown', 'limitation': 'ELF header is incomplete or unsupported.'}
    endian = 'little' if header[5] == 1 else 'big'
    machine = int.from_bytes(header[18:20], endian)
    return {'architecture': _MACHINES.get(machine, 'unknown'), 'machine': machine,
            'bits': 32 if header[4] == 1 else 64, 'endianness': endian}


def _archive(source, result, member, offset, cancelled, progress, *, query=None):
    if result['format'] == 'xz':
        _incomplete(result, 'unsupported', 'archive_compression_unsupported',
                    'XZ was identified but not unpacked: bounded-memory decoding is not available.')
        return
    try:
        if result['format'] in ('zip', 'jar'):
            _zip(source, result, member, offset, cancelled, progress, query=query)
        else:
            _tar(source, result, member, offset, cancelled, progress, query=query)
    except _ReadLimit as error:
        _incomplete(result, 'limited', 'archive_read_limit', str(error), limit_bytes=error.limit)
        result['inspection_issue']['read_limit_scope'] = error.scope
        result['inspection_issue']['action'] = 'use_authorized_remote_archive_listing'
        read_args = {'path': result['path'], 'indexed': True}
        if query:
            read_args['query'] = query
        result['inspection_issue']['read_action'] = {
            'tool': 'plumb_lab_material', 'arguments': read_args}
        result['inspection_issue']['guidance'] = (
            'Only the returned entries were inspected. A null next_offset does not mean the archive '
            'is complete. Repeating this bounded reader cannot finish the listing; use an authorized '
            'metadata scan with indexed=true (and optional query) on the lab node if setup is authorized, '
            'or use read-only plumb_lab_run (tar -tf / tar -xOf). Reuse its index_id '
            'for later pages, and cite that separate receipt. Its own resource limits remain explicit.')
    except (tarfile.TarError, zipfile.BadZipFile, EOFError):
        _incomplete(result, 'invalid', 'archive_metadata_invalid',
                    'Archive metadata is invalid or this compression format is unsupported.')
    result.setdefault('inspection_status', 'complete')


def _incomplete(result, status, code, message, *, limit_bytes=None):
    result['limitations'].append(message)
    result.update(inspection_status=status, inspection_complete=False, next_offset=None, truncated=True,
                  inspection_issue={'code': code, 'message': message, 'retryable_with_offset': False})
    if code == 'archive_read_limit':
        result['inspection_issue']['read_limit_bytes'] = (
            ARCHIVE_BYTES if limit_bytes is None else limit_bytes
        )


def _zip(source, result, member, offset, cancelled, progress, *, query=None):
    with zipfile.ZipFile(source) as archive:
        rows = archive.infolist()
        progress.scanned(len(rows))
        needle = query.lower() if query else None
        filtered = [item for item in rows if needle in item.filename.lower()] if needle else rows
        selected = []
        for item in filtered[offset:offset + LIST_ENTRIES]:
            _check_cancelled(cancelled)
            selected.append({'name': item.filename, 'bytes': item.file_size,
                             'kind': _zip_kind(item)})
        result.update(entries=selected, offset=offset, total_entries=len(rows),
                      next_offset=offset + len(selected) if offset + len(selected) < len(filtered) else None,
                      truncated=offset + len(selected) < len(filtered), inspection_complete=True)
        if needle is not None:
            result.update(query=query, matched_entries=len(filtered))
        if any(item.filename.upper() == 'META-INF/MANIFEST.MF' for item in rows):
            result['format'] = 'jar'
        if member is None:
            return
        matches = [item for item in rows if item.filename == member]
        if len(matches) != 1:
            result['selection_error'] = _member_error(
                member, [item.filename for item in rows], len(matches), path=result.get('path'))
            return
        item = matches[0]
        if _zip_kind(item) != 'file':
            raise ValueError('Only regular archive members can be read; links and directories are refused.')
        if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2):
            method = 'LZMA' if item.compress_type == zipfile.ZIP_LZMA else str(item.compress_type)
            _incomplete(result, 'unsupported', 'archive_compression_unsupported',
                        f'ZIP compression {method} is not decoded: bounded-memory support is unavailable.')
            return
        progress.enter('member')
        with archive.open(item) as content:
            result['member'] = {'name': member, **_text(_Reader(content, cancelled), item.file_size)}


def _zip_kind(item):
    mode = item.external_attr >> 16
    if stat.S_ISLNK(mode):
        return 'symlink'
    if item.is_dir():
        return 'directory'
    if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
        return 'special'
    return 'file'


def _tar(source, result, member, offset, cancelled, progress, *, query=None):
    compression = result['format']
    decoded = _decompress(source, compression)
    # Small uncompressed TARs can be fetched in one pipelined readv batch instead of
    # paying one synchronous SFTP round-trip per 512-byte tar header.
    inlined = None
    if (decoded is source and source.file_size is not None
            and 0 < source.file_size <= SFTP_INLINE_TAR_BYTES
            and source.used + source.file_size <= source.limit):
        inlined = io.BytesIO(source.read(source.file_size))
        stream = inlined
        mode = 'r:'
    else:
        stream = (_Reader(decoded, cancelled, limit=source.limit, scope='decoded',
                          on_read=progress.decoded_read)
                  if decoded is not source else source)
        mode = 'r|' if decoded is not source else 'r:'
    result.update(entries=[], offset=offset, next_offset=None, truncated=False, inspection_complete=False)
    try:
        with tarfile.open(fileobj=stream, mode=mode) as archive:
            result['format'] = 'tar'
            result['metadata']['compression'] = None if compression == 'tar' else compression
            _tar_entries(archive, result, member, offset, cancelled, progress,
                         query=query, deadline=(None if inlined is not None
                                                else time.monotonic() + SFTP_ARCHIVE_MAX_SECONDS),
                         read_limit=source.limit)
    finally:
        if inlined is not None:
            inlined.close()
        if decoded is not source:
            decoded.close()


def _decompress(source, kind):
    if kind == 'gzip':
        return gzip.GzipFile(fileobj=source)
    if kind == 'bzip2':
        return bz2.BZ2File(source)
    return source


def _tar_entries(archive, result, member, offset, cancelled, progress, *,
                 query=None, deadline=None, read_limit=None):
    count = 0
    matched = 0
    needle = query.lower() if query else None
    seen_names = []
    candidate_overflow = []
    member_norm = _normalize_member_path(member) if member is not None else ''
    member_base = PurePosixPath(member_norm).name.lower() if member_norm else ''
    for index, item in enumerate(archive):
        count = index + 1
        _check_cancelled(cancelled)
        if deadline is not None and time.monotonic() > deadline:
            raise _ReadLimit(
                'sftp-scan-time',
                read_limit,
                message=(f'SFTP TAR scan exceeded its {SFTP_ARCHIVE_MAX_SECONDS:g}s time guard '
                         f'after {count} entries; use indexed=true on the lab node or '
                         'read-only plumb_lab_run (tar -tf / tar -xOf).'),
            )
        progress.scanned(count)
        if member is not None:
            if item.name == member:
                _tar_member(archive, item, result, cancelled, progress)
                return
            if len(seen_names) < MAX_CANDIDATE_SCAN_NAMES:
                seen_names.append(item.name)
            elif len(candidate_overflow) < MAX_CANDIDATE_MEMBERS * 4:
                item_norm = _normalize_member_path(item.name)
                if (item_norm == member_norm
                        or (member_norm and item_norm.endswith('/' + member_norm))
                        or (member_base and PurePosixPath(item_norm).name.lower() == member_base)):
                    candidate_overflow.append(item.name)
            continue
        if needle is not None:
            if needle not in item.name.lower():
                continue
            if matched < offset:
                matched += 1
                continue
            if len(result['entries']) < LIST_ENTRIES:
                kind = 'file' if item.isfile() else 'directory' if item.isdir() else 'link_or_special'
                result['entries'].append({'name': item.name, 'bytes': item.size, 'kind': kind})
            matched += 1
            continue
        if index < offset:
            continue
        if len(result['entries']) == LIST_ENTRIES:
            result.update(next_offset=index, truncated=True, inspection_complete=True)
            return
        kind = 'file' if item.isfile() else 'directory' if item.isdir() else 'link_or_special'
        result['entries'].append({'name': item.name, 'bytes': item.size, 'kind': kind})
    if member is not None:
        result['selection_error'] = _member_error(
            member, [*seen_names, *candidate_overflow], 0, path=result.get('path'))
    if needle is not None:
        more = offset + len(result['entries']) < matched
        result.update(query=query, matched_entries=matched,
                      next_offset=offset + len(result['entries']) if more else None,
                      truncated=more)
    result.update(total_entries=count, inspection_complete=True)


def _normalize_member_path(name):
    value = str(name or '').strip()
    while value.startswith('./'):
        value = value[2:]
    return value.lstrip('/')


def rank_member_candidates(member, names, *, limit=MAX_CANDIDATE_MEMBERS):
    """Return bounded ranked archive member candidates for a missed lookup."""
    member_norm = _normalize_member_path(member)
    member_norm_lower = member_norm.lower()
    member_base = PurePosixPath(member_norm).name if member_norm else PurePosixPath(member).name
    member_base_lower = member_base.lower()
    tiers = ([], [], [], [])
    seen = set()
    for name in names:
        if not isinstance(name, str) or name in seen:
            continue
        item_norm = _normalize_member_path(name)
        item_norm_lower = item_norm.lower()
        item_base = PurePosixPath(item_norm).name if item_norm else PurePosixPath(name).name
        if member_norm and item_norm == member_norm:
            tiers[0].append(name)
            seen.add(name)
        elif member_norm and (item_norm.endswith('/' + member_norm)
                              or item_norm_lower.endswith('/' + member_norm_lower)):
            tiers[1].append(name)
            seen.add(name)
        elif member_base and item_base == member_base:
            tiers[2].append(name)
            seen.add(name)
        elif member_base_lower and (item_base.lower() == member_base_lower
                                    or member_base_lower in item_norm_lower):
            tiers[3].append(name)
            seen.add(name)
    ranked = []
    for bucket in tiers:
        for name in bucket:
            ranked.append(name)
            if len(ranked) >= limit:
                return ranked
    return ranked


def _member_error(member, names, count, *, path=None):
    missing = count == 0
    candidates = ([member] if not missing else rank_member_candidates(member, names))
    message = (f'Archive member {member!r} was not found (0 exact matches).'
               if missing else f'Archive member {member!r} is ambiguous ({count} exact matches).')
    guidance_parts = [
        'Use an exact member from the archive listing or candidate_members; follow next_offset or '
        'pass query="<substring>" to search without guessing. No member content was read. '
        'Duplicate names cannot be selected safely by name.',
    ]
    if missing and isinstance(member, str) and member.startswith('/'):
        guidance_parts.insert(
            0,
            'TAR/ZIP member names are relative paths without a leading "/" '
            '(for example "opt/..." instead of "/opt/...").',
        )
    error = {
        'code': 'member_not_found' if missing else 'member_ambiguous',
        'message': message,
        'member': member,
        'match_count': count,
        'candidate_members': candidates,
        'action': 'select_listed_member' if missing else 'inspect_duplicate_members',
        'guidance': ' '.join(guidance_parts),
    }
    if missing and path:
        if len(candidates) == 1:
            error['read_action'] = {
                'tool': 'plumb_lab_material',
                'arguments': {'path': path, 'member': candidates[0]},
            }
        basename = PurePosixPath(_normalize_member_path(member) or member).name
        if basename:
            error['search_action'] = {
                'tool': 'plumb_lab_material',
                'arguments': {'path': path, 'query': basename},
            }
        error['list_action'] = {
            'tool': 'plumb_lab_material',
            'arguments': {'path': path, 'offset': 0},
        }
    return error


def _tar_member(archive, item, result, cancelled, progress):
    if not item.isfile():
        raise ValueError('Only regular archive members can be read; links and directories are refused.')
    progress.enter('member')
    with archive.extractfile(item) as content:
        result['member'] = {'name': item.name, **_text(_Reader(content, cancelled), item.size)}
    result['member']['selection'] = 'first matching TAR entry'
    result['limitations'].append('Later TAR entries with the same name were not checked; '
                                 'this text may differ from what full extraction would leave on disk.')
    result['inspection_complete'] = True


def _text(source, size):
    content = source.read(CAPTURE_BYTES)
    if b'\0' in content:
        return {'bytes': size, 'captured_bytes': len(content), 'text': None,
                'limitation': 'The selected content is binary; it was not decoded or executed.'}
    return {'bytes': size, 'captured_bytes': len(content), 'text': content.decode('utf-8', errors='replace'),
            'encoding': 'utf-8; replacement on invalid bytes', 'truncated': size > len(content),
            'limitation': 'Text capture is limited to the first 64 KiB; no content was executed.'}


def _platform(sftp, cancelled):
    result = {'os_release': {}, 'architecture': 'unknown', 'limitations': []}
    for path in ('/etc/os-release', '/proc/self/exe'):
        _check_cancelled(cancelled)
        try:
            with sftp.open(path, 'rb') as source:
                content = _Reader(source, cancelled).read(CAPTURE_BYTES if path.endswith('os-release') else 64)
        except InterruptedError:
            raise
        except OSError:
            result['limitations'].append(f'Could not read {path}; its platform fact remains unknown.')
            continue
        if path.endswith('os-release'):
            result['os_release'] = _os_release(content)
            if len(content) == CAPTURE_BYTES:
                result['limitations'].append('os-release capture is limited to the first 64 KiB.')
        elif content.startswith(b'\x7fELF'):
            result.update(_elf(content), architecture_source='/proc/self/exe ELF header (SFTP process)')
        else:
            result['limitations'].append('/proc/self/exe has no recognized ELF header; architecture is unknown.')
    return result


def _os_release(content):
    fields = {}
    for line in content.decode('utf-8', errors='replace').splitlines():
        name, separator, value = line.partition('=')
        if separator and name in ('ID', 'ID_LIKE', 'NAME', 'PRETTY_NAME', 'VERSION_ID'):
            try:
                fields[name] = ' '.join(shlex.split(value))
            except ValueError:
                fields[name] = value
    return fields


def _check_cancelled(cancelled, *, force=False):
    if cancelled is None:
        return
    triggered = cancelled(force=force) if isinstance(cancelled, _ThrottledCancel) else cancelled()
    if triggered:
        raise InterruptedError('Remote material inspection was cancelled.')
