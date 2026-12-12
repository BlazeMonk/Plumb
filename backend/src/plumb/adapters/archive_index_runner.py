"""One fixed node-local archive scan; later pages and member reads reuse its completed metadata."""

import bz2
import gzip
import json
from pathlib import Path, PurePosixPath
import shlex
import sqlite3
import stat
import sys
import tarfile
import zipfile

PAGE_SIZE = 200
CAPTURE_BYTES = 65536
MAX_ENTRIES = 100000
MAX_INDEX_BYTES = 64 * 1024 * 1024
MAX_SCAN_BYTES = 512 * 1024 * 1024
MAX_FULL_SCAN_BYTES = 32 * 1024 * 1024 * 1024
MAX_CANDIDATE_MEMBERS = 20
_MACHINES = {3: 'x86', 8: 'mips', 20: 'powerpc', 21: 'powerpc64', 40: 'arm',
             62: 'x86_64', 183: 'aarch64', 243: 'riscv'}


def identity(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('Archive indexing requires a regular file.')
    return {key: getattr(info, key) for key in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')}


class ScanReader:
    def __init__(self, stream, limit=MAX_SCAN_BYTES):
        self.stream, self.limit, self.used = stream, limit, 0

    def read(self, count):
        data = self.stream.read(min(count, self.limit - self.used + 1))
        self.used += len(data)
        if self.used > self.limit:
            raise ValueError('Node-local archive scan exceeded its explicit decoded-read protection.')
        return data


def scan_limit(profile):
    if profile == 'full':
        return MAX_FULL_SCAN_BYTES
    if profile == 'bounded':
        return MAX_SCAN_BYTES
    raise ValueError('Archive scan profile must be bounded or full.')


def identify_archive(path):
    with path.open('rb') as source:
        header = source.read(512)
    if header.startswith((b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')):
        kind = 'jar' if path.suffix.lower() == '.jar' else 'zip'
        return kind, None
    if len(header) >= 262 and header[257:262] == b'ustar':
        return 'tar', None
    if header.startswith(b'\x1f\x8b'):
        return 'tar', 'gzip'
    if header.startswith(b'BZh'):
        return 'tar', 'bzip2'
    if header.startswith(b'\xfd7zXZ\x00'):
        return 'xz', 'xz'
    # Legacy v7/old-GNU tar files may lack ustar magic; validate cheaply via tarfile.
    try:
        if tarfile.is_tarfile(path):
            return 'tar', None
    except OSError:
        pass
    return 'other', None


def tar_rows(path, limit=MAX_SCAN_BYTES, compression=None):
    if compression == 'xz':
        raise ValueError('XZ metadata indexing is not supported by the bounded decoder.')
    if compression is None:
        with path.open('rb') as source:
            magic = source.read(6)
        if magic.startswith(b'\x1f\x8b'):
            compression = 'gzip'
        elif magic.startswith(b'BZh'):
            compression = 'bzip2'
        elif magic.startswith(b'\xfd7zXZ\x00'):
            raise ValueError('XZ metadata indexing is not supported by the bounded decoder.')
    if compression is None:
        # Uncompressed TAR: seek locally over file payloads in O(headers) time and capture
        # exact payload offsets so subsequent member reads are O(1).
        with tarfile.open(path, mode='r:') as archive:
            while True:
                item = archive.next()
                if item is None:
                    break
                kind = 'file' if item.isfile() else 'directory' if item.isdir() else 'link_or_special'
                yield item.name, item.size, kind, (item.offset_data if item.isfile() else None)
                archive.members.clear()
        return
    with path.open('rb') as source:
        decoded = gzip.GzipFile(fileobj=source) if compression == 'gzip' else bz2.BZ2File(source)
        try:
            yield from tar_metadata(decoded, limit)
        finally:
            decoded.close()


def tar_metadata(decoded, limit=MAX_SCAN_BYTES):
    with tarfile.open(fileobj=ScanReader(decoded, limit), mode='r|') as archive:
        for item in archive:
            kind = 'file' if item.isfile() else 'directory' if item.isdir() else 'link_or_special'
            yield item.name, item.size, kind, None
            # Streaming TarFile otherwise retains every preceding TarInfo in memory.
            archive.members.clear()


def zip_rows(path):
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            mode = stat.S_IFMT(item.external_attr >> 16)
            kind = ('directory' if item.is_dir() else 'file'
                    if mode in (0, stat.S_IFREG) else 'link_or_special')
            yield item.filename, item.file_size, kind, None


def populate(connection, path, kind, limit, *, compression=None):
    rows = zip_rows(path) if kind in ('zip', 'jar') else tar_rows(path, limit, compression=compression)
    count, metadata_bytes = 0, 0
    is_jar = kind == 'jar'
    for count, row in enumerate(rows, 1):
        name, size, member_kind, offset_data = row
        if kind == 'zip' and name.upper() == 'META-INF/MANIFEST.MF':
            is_jar = True
        metadata_bytes += len(name.encode('utf-8')) + 128
        if count > MAX_ENTRIES or metadata_bytes > MAX_INDEX_BYTES or len(name) > 4096:
            raise ValueError('Archive directory exceeds the metadata count/name/storage protection.')
        connection.execute(
            'INSERT INTO entries VALUES (?, ?, ?, ?, ?)',
            (count - 1, name, size, member_kind, offset_data),
        )
    return count, ('jar' if is_jar else kind)


def _init_schema(connection):
    connection.execute('PRAGMA max_page_count = 16384')
    connection.execute(
        'CREATE TABLE entries (ordinal INTEGER PRIMARY KEY, name TEXT, bytes INTEGER, '
        'kind TEXT, offset_data INTEGER)'
    )
    connection.execute('CREATE INDEX idx_entries_name ON entries (name)')
    connection.execute('CREATE TABLE metadata (body TEXT)')


def build_into(connection, path, source_identity, profile='bounded', *, kind=None, compression=None):
    limit = scan_limit(profile)
    if kind is None:
        detected_kind, detected_comp = identify_archive(path)
        kind = 'zip' if detected_kind in ('zip', 'jar') else 'tar'
        if detected_kind == 'jar':
            kind = 'jar'
        compression = detected_comp if compression is None else compression
    _init_schema(connection)
    count, resolved_kind = populate(connection, path, kind, limit, compression=compression)
    if identity(path) != source_identity:
        raise ValueError('Archive source changed during indexing; no complete index was published.')
    metadata = {
        'path': str(path), 'identity': source_identity, 'format': resolved_kind,
        'compression': compression if resolved_kind == 'tar' else None,
        'total_entries': count, 'scan_profile': profile, 'scan_limit': limit,
    }
    connection.execute('INSERT INTO metadata VALUES (?)', (json.dumps(metadata),))
    connection.commit()
    return metadata


def build(path, destination, source_identity, profile='bounded', *, kind=None, compression=None):
    if destination.exists():
        raise ValueError('Index destination already exists; use its original index_id.')
    temporary = destination.with_suffix('.partial')
    with temporary.open('xb'):
        pass
    connection = sqlite3.connect(temporary)
    try:
        build_into(connection, path, source_identity, profile=profile, kind=kind, compression=compression)
    finally:
        connection.close()
    temporary.replace(destination)


def _has_offset_column(connection):
    cols = {row[1] for row in connection.execute('PRAGMA table_info(entries)').fetchall()}
    return 'offset_data' in cols


def _normalize_member_path(name):
    value = str(name or '').strip()
    while value.startswith('./'):
        value = value[2:]
    return value.lstrip('/')


def rank_member_candidates(member, names, *, limit=MAX_CANDIDATE_MEMBERS):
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


def _query_candidates(connection, member):
    member_norm = _normalize_member_path(member)
    base = PurePosixPath(member_norm).name if member_norm else PurePosixPath(member).name
    names = []
    if member_norm:
        exact_variants = tuple(dict.fromkeys((member_norm, './' + member_norm, '/' + member_norm)))
        placeholders = ','.join('?' for _ in exact_variants)
        rows = connection.execute(
            f'SELECT name FROM entries WHERE name IN ({placeholders}) ORDER BY ordinal LIMIT 64',
            exact_variants,
        ).fetchall()
        names.extend(row[0] for row in rows)
    if base:
        rows = connection.execute(
            'SELECT name FROM entries WHERE instr(lower(name), lower(?)) > 0 ORDER BY ordinal LIMIT 2000',
            (base,),
        ).fetchall()
        names.extend(row[0] for row in rows)
    elif member_norm:
        rows = connection.execute(
            'SELECT name FROM entries WHERE instr(lower(name), lower(?)) > 0 ORDER BY ordinal LIMIT 2000',
            (member_norm,),
        ).fetchall()
        names.extend(row[0] for row in rows)
    return rank_member_candidates(member, names)


def _member_error(member, candidates, count, *, path=None):
    missing = count == 0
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
        'candidate_members': candidates if missing else [member],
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


def _decode_text(content, size):
    if b'\0' in content:
        return {'bytes': size, 'captured_bytes': len(content), 'text': None,
                'limitation': 'The selected content is binary; it was not decoded or executed.'}
    return {'bytes': size, 'captured_bytes': len(content), 'text': content.decode('utf-8', errors='replace'),
            'encoding': 'utf-8; replacement on invalid bytes', 'truncated': size > len(content),
            'limitation': 'Text capture is limited to the first 64 KiB; no content was executed.'}


def _read_member_bytes(path, metadata, ordinal, name, size, offset_data):
    fmt = metadata['format']
    if fmt in ('zip', 'jar'):
        with zipfile.ZipFile(path) as archive:
            matches = [item for item in archive.infolist() if item.filename == name]
            if len(matches) != 1:
                raise ValueError('Archive member changed during read.')
            item = matches[0]
            if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2):
                method = 'LZMA' if item.compress_type == zipfile.ZIP_LZMA else str(item.compress_type)
                return None, ('unsupported', 'archive_compression_unsupported',
                              f'ZIP compression {method} is not decoded: bounded-memory support is unavailable.')
            with archive.open(item) as content:
                return content.read(CAPTURE_BYTES), None
    compression = metadata.get('compression')
    if compression is None and isinstance(offset_data, int) and offset_data >= 0:
        with path.open('rb') as stream:
            stream.seek(offset_data)
            return stream.read(min(size, CAPTURE_BYTES)), None
    limit = metadata.get('scan_limit', MAX_FULL_SCAN_BYTES)
    with path.open('rb') as source:
        if compression == 'gzip':
            decoded = gzip.GzipFile(fileobj=source)
        elif compression == 'bzip2':
            decoded = bz2.BZ2File(source)
        else:
            decoded = source
        try:
            mode = 'r:' if decoded is source else 'r|'
            reader = source if decoded is source else ScanReader(decoded, limit)
            with tarfile.open(fileobj=reader, mode=mode) as archive:
                for index, item in enumerate(archive):
                    if index == ordinal and item.name == name:
                        with archive.extractfile(item) as content:
                            return content.read(CAPTURE_BYTES), None
                    archive.members.clear()
        finally:
            if decoded is not source:
                decoded.close()
    raise ValueError('Archive member could not be read from its indexed position.')


def _platform_local():
    result = {'os_release': {}, 'architecture': 'unknown', 'limitations': []}
    for target in ('/etc/os-release', '/proc/self/exe'):
        try:
            with open(target, 'rb') as source:
                content = source.read(CAPTURE_BYTES if target.endswith('os-release') else 64)
        except OSError:
            result['limitations'].append(f'Could not read {target}; its platform fact remains unknown.')
            continue
        if target.endswith('os-release'):
            fields = {}
            for line in content.decode('utf-8', errors='replace').splitlines():
                key, sep, value = line.partition('=')
                if sep and key in ('ID', 'ID_LIKE', 'NAME', 'PRETTY_NAME', 'VERSION_ID'):
                    try:
                        fields[key] = ' '.join(shlex.split(value))
                    except ValueError:
                        fields[key] = value
            result['os_release'] = fields
        elif content.startswith(b'\x7fELF') and len(content) >= 20 and content[4] in (1, 2) and content[5] in (1, 2):
            endian = 'little' if content[5] == 1 else 'big'
            machine = int.from_bytes(content[18:20], endian)
            result.update(
                architecture=_MACHINES.get(machine, 'unknown'),
                machine=machine,
                bits=32 if content[4] == 1 else 64,
                endianness=endian,
                architecture_source='/proc/self/exe ELF header (node process)',
            )
    return result


def query_connection(connection, path, offset, member, *, query=None, read_member=False,
                     include_platform=False):
    metadata = json.loads(connection.execute('SELECT body FROM metadata').fetchone()[0])
    if metadata['path'] != str(path) or identity(path) != metadata['identity']:
        raise ValueError('Archive source changed; create a fresh index instead of using old pages.')
    if isinstance(query, str) and not query:
        query = None
    has_offset = _has_offset_column(connection)
    base_meta = {'compression': metadata.get('compression')} if metadata['format'] == 'tar' else {}
    common = {
        'path': str(path), 'format': metadata['format'], 'bytes': metadata['identity']['st_size'],
        'metadata': base_meta, 'total_entries': metadata['total_entries'],
        'inspection_status': 'complete', 'inspection_complete': True,
        'source_identity': metadata['identity'],
        'resource_limits': {
            'entries': MAX_ENTRIES, 'metadata_bytes': MAX_INDEX_BYTES,
            'scan_profile': metadata.get('scan_profile', 'bounded'),
            'scan_bytes': metadata.get('scan_limit', MAX_SCAN_BYTES),
        },
        'limitations': [],
    }
    if include_platform:
        common['platform'] = _platform_local()

    if read_member and member is not None:
        cols = 'ordinal, name, bytes, kind, offset_data' if has_offset else 'ordinal, name, bytes, kind, NULL'
        matches = connection.execute(
            f'SELECT {cols} FROM entries WHERE name = ? ORDER BY ordinal', (member,)
        ).fetchall()
        if len(matches) != 1:
            candidates = _query_candidates(connection, member) if len(matches) == 0 else [member]
            selection_error = _member_error(member, candidates, len(matches), path=str(path))
            material = {
                **common,
                'entries': [], 'offset': offset, 'next_offset': None, 'truncated': False,
                'selection_error': selection_error,
            }
            if identity(path) != metadata['identity']:
                raise ValueError('Archive source changed while querying the archive index.')
            return {
                'status': 'failed',
                'code': selection_error['code'],
                'deterministic': True,
                'error': selection_error['message'],
                'validation': selection_error,
                'material': material,
            }
        ordinal, name, size, kind, offset_data = matches[0]
        if kind != 'file':
            raise ValueError('Only regular archive members can be read; links and directories are refused.')
        raw, unsupported = _read_member_bytes(path, metadata, ordinal, name, size, offset_data)
        if identity(path) != metadata['identity']:
            raise ValueError('Archive source changed while reading the archive member.')
        material = {
            **common,
            'entries': [], 'offset': offset, 'next_offset': None, 'truncated': False,
        }
        if unsupported is not None:
            status_val, code_val, msg_val = unsupported
            material['limitations'].append(msg_val)
            material.update(
                inspection_status=status_val, inspection_complete=False, truncated=True,
                inspection_issue={'code': code_val, 'message': msg_val, 'retryable_with_offset': False},
            )
            return {'status': 'succeeded', 'material': material}
        material['member'] = {'name': name, **_decode_text(raw, size)}
        return {'status': 'succeeded', 'material': material}

    if query is not None and member is None:
        matched_total = connection.execute(
            'SELECT count(*) FROM entries WHERE instr(lower(name), lower(?)) > 0', (query,)
        ).fetchone()[0]
        rows = connection.execute(
            'SELECT ordinal, name, bytes, kind FROM entries '
            'WHERE instr(lower(name), lower(?)) > 0 ORDER BY ordinal LIMIT ? OFFSET ?',
            (query, PAGE_SIZE + 1, offset),
        ).fetchall()
        entries = [{'name': name, 'bytes': size, 'kind': kind} for _, name, size, kind in rows[:PAGE_SIZE]]
        has_more = len(rows) > PAGE_SIZE
        result = {
            **common,
            'entries': entries, 'offset': offset, 'query': query,
            'matched_entries': matched_total,
            'next_offset': offset + len(entries) if has_more else None,
            'truncated': has_more,
            'selection': None,
            'limitations': (
                [] if include_platform else
                ['Metadata only; compressed entries may be decoded to reach later headers. '
                 'Member contents were not returned, analyzed or executed.']
            ),
        }
        if identity(path) != metadata['identity']:
            raise ValueError('Archive source changed while reading the index page.')
        return {'status': 'succeeded', 'material': result}

    sql = 'SELECT ordinal, name, bytes, kind FROM entries WHERE ordinal >= ?'
    parameters = [offset]
    if member is not None:
        sql += ' AND name = ?'
        parameters.append(member)
    rows = connection.execute(sql + ' ORDER BY ordinal LIMIT ?', (*parameters, PAGE_SIZE + 1)).fetchall()
    entries = [{'name': name, 'bytes': size, 'kind': kind} for _, name, size, kind in rows[:PAGE_SIZE]]
    selection = None
    if member:
        match_count = connection.execute(
            'SELECT count(*) FROM entries WHERE name = ?', (member,)
        ).fetchone()[0]
        selection = {'member': member, 'match_count': match_count}
        if match_count == 0:
            candidates = _query_candidates(connection, member)
            selection['candidate_members'] = candidates
            if isinstance(member, str) and member.startswith('/'):
                selection['guidance'] = (
                    'TAR/ZIP member names are relative paths without a leading "/" '
                    '(for example "opt/..." instead of "/opt/...").'
                )
    result = {
        **common,
        'entries': entries, 'offset': offset,
        'next_offset': rows[PAGE_SIZE][0] if len(rows) > PAGE_SIZE else None,
        'truncated': len(rows) > PAGE_SIZE,
        'selection': selection,
        'limitations': (
            [] if include_platform else
            ['Metadata only; compressed entries may be decoded to reach later headers. '
             'Member contents were not returned, analyzed or executed.']
        ),
    }
    if identity(path) != metadata['identity']:
        raise ValueError('Archive source changed while reading the index page.')
    return {'status': 'succeeded', 'material': result}


def page(path, destination, offset, member, *, query=None, read_member=False, include_platform=False):
    connection = sqlite3.connect(destination.as_uri() + '?mode=ro', uri=True)
    try:
        return query_connection(
            connection, path, offset, member,
            query=query, read_member=read_member, include_platform=include_platform,
        )
    finally:
        connection.close()


def index_path(request):
    root, destination = Path(request['workspace_root']), Path(request['index_path'])
    if not destination.is_relative_to(root) or '..' in destination.parts:
        raise ValueError('Index path is outside the task workspace.')
    for part in (destination, *destination.parents):
        if part.is_symlink():
            raise ValueError('Index storage cannot traverse symlinks.')
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    return destination


def execute(request):
    path = Path(request['path'])
    profile = request.get('scan_profile', 'full')
    auto = bool(request.get('auto'))
    read_member = bool(request.get('read_member'))
    query = request.get('query')
    destination = None
    try:
        source_identity = identity(path)
        kind, compression = identify_archive(path)
        if auto and kind not in ('zip', 'jar', 'tar'):
            return {'status': 'unsupported_format', 'format': kind}
        if kind == 'xz':
            raise ValueError('XZ metadata indexing is not supported by the bounded decoder.')
        try:
            destination = index_path(request)
            if request['create']:
                build(path, destination, source_identity, profile=profile,
                      kind=kind, compression=compression)
            reply = page(
                path, destination, request['offset'], request.get('member'),
                query=query, read_member=read_member, include_platform=auto,
            )
            return reply
        except PermissionError:
            if not auto:
                raise
            # Workspace directory may not be prepared yet; still run fast node-local scan
            # strictly in memory without writing outside workspace_root.
            connection = sqlite3.connect(':memory:')
            try:
                build_into(connection, path, source_identity, profile=profile,
                           kind=kind, compression=compression)
                reply = query_connection(
                    connection, path, request['offset'], request.get('member'),
                    query=query, read_member=read_member, include_platform=True,
                )
                reply['ephemeral_index'] = True
                return reply
            finally:
                connection.close()
    except (OSError, ValueError, EOFError, tarfile.TarError, zipfile.BadZipFile, sqlite3.Error) as error:
        exceeded = 'decoded-read protection' in str(error)
        invalid_archive = isinstance(error, (tarfile.TarError, zipfile.BadZipFile))
        if auto and invalid_archive:
            message = 'Archive metadata is invalid or this compression format is unsupported.'
            return {
                'status': 'succeeded',
                'material': {
                    'path': str(path), 'format': 'tar' if isinstance(error, tarfile.TarError) else 'zip',
                    'bytes': path.stat().st_size if path.exists() else 0,
                    'metadata': {}, 'entries': [], 'offset': request.get('offset', 0),
                    'next_offset': None, 'truncated': True,
                    'inspection_status': 'invalid', 'inspection_complete': False,
                    'inspection_issue': {
                        'code': 'archive_metadata_invalid',
                        'message': message,
                        'retryable_with_offset': False,
                    },
                    'limitations': [message],
                },
            }
        err_no = error.errno if isinstance(error, OSError) and isinstance(error.errno, int) else None
        return {'status': 'failed', 'error': str(error), 'blocker_code': (
                'archive_scan_limit_exceeded' if exceeded else 'archive_index_unavailable'),
                **({'error_errno': err_no} if err_no is not None else {}),
                'material': {
            'path': str(path), 'inspection_complete': False, 'inspection_status': 'incomplete',
            'scan_profile': profile,
            'inspection_issue': {'code': 'archive_scan_limit_exceeded' if exceeded else 'archive_index_unavailable',
                                 'message': str(error)},
            'resource_limits': {'scan_profile': profile, 'scan_bytes': scan_limit(profile)},
            'limitations': [str(error)]}}
    finally:
        if request.get('create') and destination is not None:
            destination.with_suffix('.partial').unlink(missing_ok=True)


def prepare_process():
    # These guards apply only to this short-lived remote command, never to the host importing it.
    import resource
    import signal

    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    signal.signal(signal.SIGTERM, interrupted)


def interrupted(_signal, _frame):
    raise InterruptedError('Archive indexing cancelled; partial metadata is not reusable.')


if __name__ == '__main__':
    prepare_process()
    print(json.dumps(execute(json.loads(sys.argv[1])), ensure_ascii=False))
