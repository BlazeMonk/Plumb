"""Project accepted compact extraction and restoration manifests into remote material roots."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import json
import stat

RESTORATION_COVERAGE_CONTRACT = 'restoration-coverage/v3'
_LOCATION_MANIFEST = 'location.json'
_EXTRACTION_LOCATION_MANIFEST = 'extraction_location.json'
_INTERFACE_LOCATION_MANIFEST = 'interface_location.json'
_MANIFEST_NAMES = (_LOCATION_MANIFEST, _EXTRACTION_LOCATION_MANIFEST, _INTERFACE_LOCATION_MANIFEST)


def material_process_roots(declared_roots, *, grant):
    """Return direct roots plus lab-node roots cited by accepted extraction/restoration manifests.

    The controller-local accepted artifact may intentionally be a compact manifest.  The
    manifest is the provenance boundary; ``source_root_abs`` (``code_restorer``) and
    ``extracted_root_abs`` (``extractor`` v2 materialized read-only tree) point to the
    complete source directories on the authorized lab node.
    """
    roots = list(dict.fromkeys(path for path in declared_roots if isinstance(path, str)))
    lab_root = _remote_root(grant)
    if not lab_root:
        return tuple(roots)

    for manifest in _manifest_paths(roots):
        for source_root in _manifest_source_roots(manifest):
            if _within_remote_root(source_root, lab_root):
                roots.append(source_root)
    return tuple(dict.fromkeys(roots))


def process_source_roots(location, *, grant, allowed_roots=()):
    """Return only the exact material roots cited by accepted extraction/restoration manifests.

    A compact manifest artifact can point to full trees on the lab node. When the controller
    supplies its current work-order roots, both the selector and every projected root
    must remain inside that closed set. This helper never widens those roots to a common
    parent, nor does it expose the entire lab node.
    """
    lab_root = _remote_root(grant)
    if not lab_root or not isinstance(location, str) or '\x00' in location:
        return ()
    path = Path(location)
    if allowed_roots and not _within_any_root(str(path), allowed_roots):
        return ()
    roots = []
    for manifest in _manifest_paths((str(path),)):
        source_root = _exact_manifest_root(manifest)
        if (not isinstance(source_root, str)
                or not _within_remote_root(source_root, lab_root)
                or (allowed_roots and not _within_any_root(source_root, allowed_roots))):
            continue
        roots.append(source_root)
    return tuple(dict.fromkeys(roots))


def _exact_manifest_root(manifest):
    document = _read_manifest_dict(manifest)
    if document is None:
        return None
    if manifest.name == _LOCATION_MANIFEST:
        if document.get('coverage_contract') != RESTORATION_COVERAGE_CONTRACT:
            return None
        return document.get('source_root_abs')
    if manifest.name == _EXTRACTION_LOCATION_MANIFEST:
        if any(k in document for k in ('sha256', 'expected_hash', 'hash')):
            return None
        return document.get('extracted_root_abs')
    if (manifest.name == _INTERFACE_LOCATION_MANIFEST
            and document.get('schema') == 'interface-inventory/v1'):
        return document.get('inventory_dir_abs')
    return None


def _read_manifest_dict(manifest):
    try:
        document = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(document, dict):
        return None
    return document


def _remote_root(grant):
    if not isinstance(grant, dict):
        return ''
    node = grant.get('node')
    if not isinstance(node, dict):
        return ''
    root = node.get('remote_root')
    if not isinstance(root, str) or '\x00' in root or not root.startswith('/'):
        return ''
    return root


def _manifest_paths(roots):
    for root in roots:
        path = Path(root)
        kind = _manifest_root_kind(path)
        if kind == 'file':
            if path.name in _MANIFEST_NAMES:
                yield path
        elif kind == 'directory':
            for current, directories, names in os.walk(path, followlinks=False):
                directories.sort()
                for manifest_name in _MANIFEST_NAMES:
                    if manifest_name in names:
                        candidate = Path(current) / manifest_name
                        if _manifest_root_kind(candidate) == 'file':
                            yield candidate


def _manifest_root_kind(path):
    """Return the non-following filesystem kind for controller-side manifests."""
    try:
        mode = path.lstat().st_mode
    except OSError:
        # The manifest is compact controller-side metadata.  An unreadable or
        # missing local artifact remains ordinary tool feedback, not broad access.
        return ''
    if stat.S_ISREG(mode):
        return 'file'
    if stat.S_ISDIR(mode):
        return 'directory'
    return ''


def _manifest_source_roots(manifest):
    document = _read_manifest_dict(manifest)
    if document is None:
        return
    if manifest.name == _LOCATION_MANIFEST:
        if document.get('coverage_contract') != RESTORATION_COVERAGE_CONTRACT:
            return
        for field in ('source_root_abs', 'restored_code_root_abs'):
            root = document.get(field)
            if isinstance(root, str) and '\x00' not in root and root.startswith('/'):
                yield root
        return
    if manifest.name == _EXTRACTION_LOCATION_MANIFEST:
        if any(k in document for k in ('sha256', 'expected_hash', 'hash')):
            return
        extracted = document.get('extracted_root_abs')
        if isinstance(extracted, str) and '\x00' not in extracted and extracted.startswith('/'):
            yield extracted
    if (manifest.name == _INTERFACE_LOCATION_MANIFEST
            and document.get('schema') == 'interface-inventory/v1'):
        inventory = document.get('inventory_dir_abs')
        if isinstance(inventory, str) and '\x00' not in inventory and inventory.startswith('/'):
            yield inventory


def mounted_process_roots(session_dir, *, grant):
    """Only typed files in the host-written input manifest authorize remote processing roots."""
    path = Path(session_dir) / 'inputs' / '_port_manifest.json'
    if not path.is_file():
        return ()
    manifest = json.loads(path.read_text(encoding='utf-8'))
    names = {'ExtractedTree': _EXTRACTION_LOCATION_MANIFEST,
             'RestoredSourceTree': _LOCATION_MANIFEST, 'RouteRegistry': _INTERFACE_LOCATION_MANIFEST}
    roots = []
    for slot in manifest['slots'].values():
        expected = names.get(slot['port_type'])
        if expected is None:
            continue
        for packet in slot['packets']:
            for artifact in packet['files']:
                if PurePosixPath(artifact['relative_path']).name != expected:
                    continue
                local = _mounted_file(session_dir, packet['mount_prefix'], artifact['relative_path'])
                for root in process_source_roots(str(local), grant=grant):
                    roots.extend((str(local), root))
    return tuple(dict.fromkeys(roots))


def _mounted_file(session_dir, prefix, relative):
    parts = (PurePosixPath(prefix), PurePosixPath(relative))
    if any(path.is_absolute() or '..' in path.parts for path in parts):
        raise ValueError('Mounted process input must remain inside its Session input tree.')
    local = (Path(session_dir) / prefix / relative).resolve()
    if not local.is_relative_to((Path(session_dir) / 'inputs').resolve()):
        raise ValueError('Mounted process input escaped its Session input tree.')
    return local


def _within_any_root(path, roots):
    if '\x00' in path:
        return False
    candidate = PurePosixPath(path)
    return any(candidate == PurePosixPath(root) or candidate.is_relative_to(PurePosixPath(root))
               for root in roots if root)


def _within_remote_root(path, lab_root):
    if '\x00' in path:
        return False
    candidate = PurePosixPath(path)
    home = PurePosixPath(lab_root)
    return candidate.is_absolute() and '..' not in candidate.parts and candidate.is_relative_to(home)
