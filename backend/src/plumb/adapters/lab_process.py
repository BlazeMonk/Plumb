"""A fixed material-processing adapter; no target code or free shell is executed."""

import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

MAX_PATTERN_BYTES = 1024
MAX_SUFFIXES = 64
MAX_SUFFIX_BYTES = 32
MAX_MATCHES = 1_000_000
MAX_FILES = 200_000
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_LINE_BYTES = 16_384


def execute(request):
    """Write a bounded private result and return only a JSON summary on stdout."""
    output_root = PurePosixPath(request['output_root'])
    output = Path(request['output_path'])
    if (not output_root.is_absolute() or '..' in output_root.parts
            or not output.is_relative_to(output_root)
            or '..' in PurePosixPath(str(output)).parts):
        raise ValueError('Process output path is outside its fixed boundary.')
    roots = tuple(request.get('source_paths') or (request['source_path'],))
    validated_roots = []
    for root in roots:
        if not str(root).startswith('/') or '..' in PurePosixPath(str(root)).parts:
            raise ValueError('Process source path is outside its fixed boundary.')
        source_lstat = Path(str(root)).lstat()
        if stat.S_ISLNK(source_lstat.st_mode):
            raise ValueError('Process source cannot be a symlink.')
        validated_roots.append(str(root))
    _private_output_parents(output, output_root)
    temporary = Path(str(output) + '.tmp')
    try:
        temporary.unlink()
    except FileNotFoundError:
        pass
    files = scanned_files = scanned_lines = 0
    matches = 0
    action = request['action']
    max_matches = int(request.get('max_matches', MAX_MATCHES))
    compiled = [
        re.compile(pattern, re.IGNORECASE if request.get('case_insensitive', True) else 0)
        for pattern in request.get('patterns', ())
    ]
    include_suffixes = tuple(request.get('include_suffixes', ()))
    exclude_dirs = frozenset(str(name) for name in (request.get('exclude_dirs') or ()) if isinstance(name, str))
    start_after_path = request.get('start_after_path') if isinstance(request.get('start_after_path'), str) else None
    raw_start_line = request.get('start_after_line')
    start_after_line = (
        int(raw_start_line)
        if isinstance(raw_start_line, int) and not isinstance(raw_start_line, bool) and raw_start_line > 0
        else 0
    )
    truncated = False
    truncation_reason = None
    truncated_in_file = None
    resume_after_path = None
    resume_after_line = None
    last_completed_file = None
    skipped_oversized_files = 0
    skipped_oversized_samples = []
    file_match_counts = {}
    replaced = False
    sorted_roots = sorted(dict.fromkeys(validated_roots))
    skipping_to_cursor = bool(start_after_path)
    descriptor = None
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             mode=0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8', errors='replace', newline='\n') as stream:
            descriptor = None  # Ownership transferred to stream.

            def record(row):
                stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')

            for root_path in sorted_roots:
                if truncated:
                    break
                root_id = Path(root_path).name or root_path
                for source, name, size in _files(root_path, include_suffixes, exclude_dirs=exclude_dirs):
                    resume_in_current_file = False
                    if skipping_to_cursor:
                        if source == start_after_path:
                            skipping_to_cursor = False
                            if action == 'text_search' and start_after_line > 0:
                                resume_in_current_file = True
                            else:
                                continue
                        else:
                            continue
                    if files >= MAX_FILES:
                        truncated = True
                        truncation_reason = 'max_files'
                        resume_after_path = last_completed_file or source
                        resume_after_line = 0
                        break
                    files += 1
                    if size > MAX_FILE_BYTES:
                        skipped_oversized_files += 1
                        if len(skipped_oversized_samples) < 10:
                            skipped_oversized_samples.append(source)
                        last_completed_file = source
                        continue
                    scanned_files += 1
                    if action == 'file_inventory':
                        record({'source_root': root_id, 'path': source, 'name': name,
                                'bytes': size, 'suffix': PurePosixPath(source).suffix or ''})
                        last_completed_file = source
                        continue
                    last_recorded_line_in_file = start_after_line if resume_in_current_file else 0
                    try:
                        with open(source, 'r', encoding='utf-8', errors='replace') as content:
                            for number, line in enumerate(content, 1):
                                if resume_in_current_file and number <= start_after_line:
                                    continue
                                scanned_lines += 1
                                if any(needle.search(line) for needle in compiled):
                                    if matches >= max_matches:
                                        truncated = True
                                        truncation_reason = 'max_matches'
                                        truncated_in_file = source
                                        if last_recorded_line_in_file > 0:
                                            # Resume inside this file right after the last emitted match line.
                                            resume_after_path = source
                                            resume_after_line = last_recorded_line_in_file
                                        else:
                                            # Truncated before emitting any line from this file (e.g. matches
                                            # reached max_matches in prior files): resume after last completed
                                            # file, or at line 0 of this file if it's the first file.
                                            resume_after_path = last_completed_file or source
                                            resume_after_line = 0
                                        break
                                    matches += 1
                                    last_recorded_line_in_file = number
                                    file_match_counts[source] = file_match_counts.get(source, 0) + 1
                                    record({'source_root': root_id, 'path': source, 'line': number,
                                            'text': line[:MAX_LINE_BYTES].rstrip('\r\n')})
                    except OSError as error:
                        raise ValueError(f'Cannot read process source: {source}: {error}') from error
                    if truncated:
                        break
                    last_completed_file = source
        os.replace(temporary, output)
        replaced = True
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if not replaced:
            try:
                temporary.unlink()
            except OSError:
                pass
    summary = {
        'action': action,
        'source_path': request['source_path'],
        'source_paths': sorted_roots,
        'output_path': str(output),
        'files': files,
        'scanned_lines_or_files': scanned_lines if action == 'text_search' else scanned_files,
        'scanned_files': scanned_files,
        'scanned_lines': scanned_lines,
        'matches': matches,
        'truncated': truncated,
    }
    if skipped_oversized_files:
        summary['skipped_oversized_files'] = skipped_oversized_files
        summary['skipped_oversized_samples'] = skipped_oversized_samples
    if truncated:
        summary['truncation_reason'] = truncation_reason
        if truncation_reason == 'max_matches':
            summary['max_matches'] = max_matches
            summary['returned_matches'] = matches
        if resume_after_path:
            summary['resume_after_path'] = resume_after_path
        if resume_after_line is not None:
            summary['resume_after_line'] = resume_after_line
        if truncated_in_file:
            summary['truncated_in_file'] = truncated_in_file
        if file_match_counts:
            top_files = sorted(file_match_counts.items(), key=lambda item: (-item[1], item[0]))[:10]
            summary['top_matching_files'] = [{'path': p, 'matches': c} for p, c in top_files]
    return summary


def _private_output_parents(output, output_root):
    """Create/validate every private parent without following a conflicting symlink."""
    missing = []
    for component in output.parents:
        missing.append(component)
        if component == output_root:
            break
    for component in reversed(missing):
        try:
            info = component.lstat()
        except FileNotFoundError:
            component.mkdir(mode=0o700, parents=False)
        else:
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError('Process output path is not inside real private directories.')
        info = component.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError('Process output path is not inside real private directories.')
    if not PurePosixPath(str(output)).is_relative_to(output_root):
        raise ValueError('Process output path escaped its fixed root.')


def _files(source, include_suffixes, *, exclude_dirs=frozenset()):
    path = Path(source)
    if path.is_symlink():
        raise ValueError('Process source cannot be a symlink.')
    if path.is_file() and (not include_suffixes or path.suffix in include_suffixes):
        yield str(path), path.name, path.stat().st_size
        return
    if not path.is_dir():
        raise ValueError('Process source must be an existing file or directory.')
    for current, directories, names in os.walk(source, followlinks=False):
        if exclude_dirs:
            directories[:] = [d for d in directories if d not in exclude_dirs]
        directories.sort()
        for name in sorted(names):
            candidate = Path(current) / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            if include_suffixes and candidate.suffix not in include_suffixes:
                continue
            try:
                size = candidate.stat().st_size
            except OSError as error:
                raise ValueError(f'Cannot stat process source: {candidate}: {error}') from error
            yield str(candidate), candidate.name, size


if __name__ == '__main__':
    try:
        result = execute(json.loads(sys.argv[1]))
    except Exception as error:
        print(json.dumps({'status': 'failed', 'error': str(error)},
                         ensure_ascii=False, separators=(',', ':')))
        raise SystemExit(1)
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
