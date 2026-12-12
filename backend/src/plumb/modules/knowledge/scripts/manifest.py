"""doc_id → sha256 accounting, manifest_hash and size-gate measurement.

Also hosts the minimal frontmatter reader: PyYAML is development item F13 (unauthorized)
and is not importable in P0, so the reader supports exactly the subset the metadata schema
allows (flat scalars, nested maps by indentation, block and flow sequences, flow mappings,
quoted strings) and **fails closed** on anything else — anchors, aliases, block scalars,
multi-document streams — reporting F13 instead of guessing.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from . import _paths

BODY_MARKER = '\n## 正文'
FORBIDDEN_YAML = re.compile(r'(?:^|\s)(?:[&*][A-Za-z0-9_]+|<<:)')


class FrontmatterError(ValueError):
    """Frontmatter is missing, malformed, or uses a construct the P0 reader refuses."""


def _scalar(raw: str):
    text = raw.strip()
    if not text:
        return None
    if len(text) >= 2 and text[0] == text[-1] and text[0] in '"\'':
        return text[1:-1]
    if text[0] == '[' and text[-1] == ']':
        return [_scalar(item) for item in _split_flow(text[1:-1])]
    if text[0] == '{' and text[-1] == '}':
        return {key.strip(): _scalar(value) for key, value in _pair_split(_split_flow(text[1:-1]))}
    lowered = text.lower()
    if lowered in ('true', 'false'):
        return lowered == 'true'
    if lowered in ('null', '~'):
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def _split_flow(body: str) -> list[str]:
    """Split a flow body on top-level commas (respecting quotes and nesting)."""
    items, depth, quote, current = [], 0, '', ''
    for char in body:
        if quote:
            current += char
            if char == quote:
                quote = ''
            continue
        if char in '"\'':
            quote = char
            current += char
        elif char in '[{':
            depth += 1
            current += char
        elif char in ']}':
            depth -= 1
            current += char
        elif char == ',' and depth == 0:
            items.append(current)
            current = ''
        else:
            current += char
    if current.strip():
        items.append(current)
    return [item for item in items if item.strip()]


def _pair_split(items: list[str]):
    for item in items:
        key, separator, value = _split_key(item)
        if not separator:
            raise FrontmatterError(f'flow mapping entry without a key: {item!r}')
        yield key, value


def _split_key(line: str) -> tuple[str, str, str]:
    """Split ``key: value`` outside quotes (values may contain colons)."""
    quote = ''
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ''
            continue
        if char in '"\'':
            quote = char
        elif char == ':' and (index + 1 == len(line) or line[index + 1] in ' \t'):
            return line[:index].strip(), ':', line[index + 1:]
    return line.strip(), '', ''


def read_frontmatter(text: str) -> dict:
    """Parse the YAML frontmatter of a knowledge document or role dossier."""
    if not text.startswith('---'):
        raise FrontmatterError('document does not start with a frontmatter block')
    end = text.find('\n---', 3)
    if end < 0:
        raise FrontmatterError('frontmatter block is not terminated')
    block = text[3:end].lstrip('\n')
    lines = [line for line in block.split('\n') if line.strip()]
    for line in lines:
        if FORBIDDEN_YAML.search(line):
            raise FrontmatterError(
                'anchors/aliases/merge keys are prohibited by the metadata schema; '
                'a real YAML parser is development item F13 (unauthorized)')
        if line.rstrip().endswith(('|', '>')):
            raise FrontmatterError(
                'block scalars are prohibited by the metadata schema (F13 for a real parser)')
    return _parse_block(lines, 0, 0)[0]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(' '))


def _parse_block(lines: list[str], index: int, indent: int):
    """Recursive descent over indentation; returns (value, next_index)."""
    first = lines[index]
    if first.lstrip().startswith('- '):
        items = []
        while index < len(lines) and _indent(lines[index]) == indent and lines[index].lstrip().startswith('- '):
            body = lines[index].lstrip()[2:]
            if _split_key(body)[1] and not body.lstrip().startswith(('{', '[')):
                # inline map started on the dash line: re-parse it together with its continuation
                child_indent = _indent(lines[index]) + 2
                stitched = [' ' * child_indent + body]
                index += 1
                while index < len(lines) and _indent(lines[index]) > indent:
                    stitched.append(lines[index])
                    index += 1
                items.append(_parse_block([line for line in stitched if line.strip()], 0, child_indent)[0])
                continue
            items.append(_scalar(body))
            index += 1
        return items, index
    mapping = {}
    while index < len(lines) and _indent(lines[index]) == indent:
        line = lines[index]
        key, separator, rest = _split_key(line.strip())
        if not separator:
            raise FrontmatterError(f'expected "key: value" at frontmatter line: {line!r}')
        if rest.strip():
            mapping[key] = _scalar(rest)
            index += 1
            continue
        if index + 1 < len(lines) and _indent(lines[index + 1]) > indent:
            mapping[key], index = _parse_block(lines, index + 1, _indent(lines[index + 1]))
        else:
            mapping[key] = None
            index += 1
    return mapping, index


def split_head_body(text: str) -> tuple[str, str]:
    """Head = everything before ``## 正文``; body = from the marker on (the house gauge)."""
    index = text.find(BODY_MARKER)
    if index < 0:
        return text, ''
    return text[:index], text[index:]


def measure(path: Path) -> dict:
    text = Path(path).read_text(encoding='utf-8')
    head, body = split_head_body(text)
    return {'path': str(path), 'head_bytes': len(head.encode()), 'body_bytes': len(body.encode())}


def sha256_file(path: Path) -> str:
    with open(path, 'rb') as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def profile_hash(agents_md: Path) -> str:
    """Role dossier pin: the sha256 of the AGENTS.md bytes (⛔ semver — content addressed)."""
    return sha256_file(agents_md)


def doc_paths(kb_root: Path, expert_id: str | None = None) -> list[Path]:
    """Knowledge documents in scope: the expert tree ∪ the common tree (via the embedded link).

    Traversal follows symlinks and de-duplicates on realpath, exactly as the metadata schema
    demands: without ``followlinks=True`` the embedded ``common`` link is skipped silently and
    every base document is missing from the manifest (a measured failure mode). Paths are
    returned realpath-normalized so doc_id is always relative to the real ``kb/`` root, and any
    resolved path outside ``kb/`` is rejected instead of being hashed.

    Excludes role dossiers, structure parts (overview.md) and benchmark/** from the doc_id space.
    """
    root = Path(os.path.realpath(kb_root))
    if expert_id is not None:
        roots = [root / 'experts' / _paths.validate_expert_id(expert_id)]
    else:
        roots = [root / 'common', root / 'experts']
    found: dict[Path, None] = {}
    for start in roots:
        for dirpath, _dirnames, filenames in os.walk(start, followlinks=True):
            for name in sorted(filenames):
                if not name.endswith('.md'):
                    continue
                resolved = Path(os.path.realpath(Path(dirpath) / name))
                if not resolved.is_relative_to(root):
                    raise FrontmatterError(f'document resolves outside kb/: {resolved}')
                relative = resolved.relative_to(root).as_posix()
                if relative.startswith('benchmark/'):
                    continue            # ⛔ mounted, ⛔ in any MANIFEST scope
                if _paths.doc_id(root, resolved) is not None and resolved not in found:
                    found[resolved] = None
    return sorted(found)


def doc_hashes(kb_root: Path, expert_id: str | None = None) -> dict[str, str]:
    return {_paths.doc_id(kb_root, path): sha256_file(path) for path in doc_paths(kb_root, expert_id)}


def manifest_hash(mapping: dict[str, str]) -> str:
    """doc_id 字典序 + ``{doc_id} {sha256}`` joined by newlines, then sha256 (schema §4)."""
    lines = [f'{doc} {mapping[doc]}' for doc in sorted(mapping)]
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def write_manifest(path: Path, payload: dict) -> None:
    """Atomic write: temp file in the destination directory, fsync, then os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
    handle = tempfile.NamedTemporaryFile(mode='wb', dir=path.parent, prefix=f'.{path.name}.', delete=False)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(handle.name, path)
    except BaseException:
        if os.path.exists(handle.name):
            os.unlink(handle.name)
        raise
