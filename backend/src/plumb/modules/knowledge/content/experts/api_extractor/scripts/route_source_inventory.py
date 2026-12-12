"""Generic route-source candidate inventory for api_extractor.

The scanner does not decide whether a candidate is an interface.  It inventories
candidate route-source definitions from language/framework neutral file
material and records parse boundaries.  The owning expert must later give every
candidate exactly one disposition (expanded/excluded/unresolved); the route
registry checker rejects silent drops.

The XML adapter understands common registrations without hard-coding a vendor
or product: Spring/Blueprint/OSGi style bean wrappers, web.xml style servlet
mappings, and elements whose generic attributes name both a route and handler.
Unsupported route-definition formats are retained as scan gaps rather than
being declared complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile
import io
import tarfile

SCHEMA = 'api-route-source-inventory/v1'
ADAPTER_VERSIONS = {
    'xml.bean.registration': '1',
    'xml.servlet.mapping': '1',
    'xml.generic.route_element': '1',
    'archive.zip.xml_registration': '1',
    'archive.tar.xml_registration': '1',
}
PARSER_OPTIONS = {
    'case_sensitive_property_names': True,
    'preserve_placeholder_expressions': True,
    'cross_file_bean_references': True,
}
PATH_PROPERTY_NAMES = {
    'path', 'paths', 'pathSpec', 'pathspec', 'pattern', 'patterns',
    'urlPattern', 'url-pattern', 'urlPatterns', 'url', 'uri', 'route',
    'routes', 'mapping', 'mappings', 'contextPath', 'servicePath',
    'topic', 'queue', 'routingKey',
}
PATH_ATTRIBUTE_NAMES = {
    'path', 'url', 'uri', 'route', 'pattern', 'mapping', 'to', 'location',
}
HANDLER_PROPERTY_NAMES = {
    'servlet', 'servletClass', 'handler', 'handlerClass', 'controller',
    'controllerClass', 'filter', 'filterClass', 'listener', 'endpoint',
    'service', 'serviceClass', 'provider', 'target', 'method', 'function',
    'consumer', 'resolver',
}
HANDLER_ATTRIBUTE_NAMES = {
    'class', 'type', 'handler', 'handlerClass', 'controller',
    'controllerClass', 'service', 'serviceClass', 'method', 'function',
}
REGISTRAR_HINTS = re.compile(
    r'(?:regist|dispatch|mapping|servlet|controller|route|handler|'
    r'endpoint|listener|filter|consumer|service)',
    re.IGNORECASE,
)
XML_SUFFIXES = {'.xml'}
ARCHIVE_SUFFIXES = {
    '.zip', '.jar', '.war', '.ear', '.kar', '.apk', '.aar', '.ipa',
    '.tar', '.tgz', '.tar.gz', '.tar.bz2', '.tar.xz', '.tar.lzma',
    '.gz', '.bz2', '.xz', '.lzma',
}
ZIP_COMPATIBLE_SUFFIXES = {'.zip', '.jar', '.war', '.ear', '.kar', '.apk', '.aar', '.ipa'}
MAX_ARCHIVE_DEPTH = 4


def local_name(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def relative_path(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def normalize_symbol(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def child_properties(element: ET.Element) -> tuple[dict[str, ET.Element], set[str]]:
    named: dict[str, ET.Element] = {}
    unnamed: set[ET.Element] = set()
    for child in element:
        key = child.attrib.get('name')
        if isinstance(key, str) and key.strip():
            named[key.strip()] = child
        else:
            unnamed.add(child)
    return named, unnamed


def property_value(property_element: ET.Element) -> str | None:
    ref = property_element.attrib.get('ref') or property_element.attrib.get('bean')
    if isinstance(ref, str) and ref.strip():
        return ref.strip()
    value = property_element.attrib.get('value')
    if isinstance(value, str) and value.strip():
        return value.strip()
    if property_element.text and property_element.text.strip():
        return property_element.text.strip()
    return None


def nested_class(element: ET.Element) -> str | None:
    for descendant in element.iter():
        if descendant is element:
            continue
        symbol = normalize_symbol(descendant.attrib.get('class'))
        if symbol:
            return symbol
    return None


def nested_reference(element: ET.Element) -> str | None:
    for descendant in element.iter():
        if descendant is element:
            continue
        if local_name(descendant.tag) == 'ref':
            ref = normalize_symbol(descendant.attrib.get('bean'))
            if ref:
                return ref
    return None


def find_path_element(element: ET.Element) -> tuple[str | None, str | None]:
    for descendant in element.iter():
        name = descendant.attrib.get('name')
        if isinstance(name, str) and name.strip() in PATH_PROPERTY_NAMES:
            value = property_value(descendant)
            if normalize_symbol(value):
                return name.strip(), value
    return None, None


def extract_handler(
    parent: ET.Element,
    properties: dict[str, ET.Element],
    bean_index: dict[str, tuple[str, str]],
    file_name: str,
) -> tuple[str | None, str | None, list[str]]:
    """Resolve a handler reference and preserve unresolved evidence.

    The returned resolution is (handler_reference, source_ref, observation_refs).
    source_ref remains None when the resolution is direct or file-local; it is a
    cross-file reference when the handler bean was declared elsewhere.
    """
    unresolved: list[str] = []
    for name, child in properties.items():
        if name not in HANDLER_PROPERTY_NAMES:
            continue
        symbol = nested_class(child)
        if symbol:
            return symbol, file_name, unresolved
        ref = nested_reference(child) or normalize_symbol(
            child.attrib.get('ref') or child.attrib.get('bean')
        )
        value = property_value(child)
        ref = ref or (value if value and not str(value).startswith('${') else None)
        if ref:
            resolved = bean_index.get(ref)
            if resolved:
                return resolved[1], resolved[0], unresolved
            unresolved.append(f'handler.bean_ref:{ref}')
            return None, None, unresolved
        value = property_value(child)
        if value:
            return value, file_name, unresolved
    return None, None, unresolved


def candidate_id_for(source_ref: str, registrar_symbol: str | None,
                     path_expression: str | None, handler_reference: str | None,
                     index: int) -> str:
    material = '\u241f'.join(
        value or ''
        for value in (source_ref, registrar_symbol, path_expression, handler_reference, str(index))
    )
    return f'candidate-{sha256_bytes(material.encode("utf-8"))[:20]}'


def build_bean_index(documents: list[tuple[str, ET.Element]]) -> dict[str, tuple[str, str]]:
    index: dict[str, tuple[str, str]] = {}
    for name, root in documents:
        for element in root.iter():
            if local_name(element.tag) not in {'bean', 'service', 'component'}:
                continue
            bean_id = (
                normalize_symbol(element.attrib.get('id'))
                or normalize_symbol(element.attrib.get('name'))
            )
            symbol = (
                normalize_symbol(element.attrib.get('class'))
                or normalize_symbol(element.attrib.get('interface'))
                or normalize_symbol(element.attrib.get('type'))
            )
            if not symbol:
                symbol = nested_class(element)
            if bean_id and symbol:
                index[bean_id] = (name, symbol)
    return index


def is_registration_symbol(symbol: str | None) -> bool:
    if not symbol:
        return False
    short = symbol.rsplit('.', 1)[-1]
    return bool(REGISTRAR_HINTS.search(short))


def scan_document(
    path: Path,
    root: ET.Element,
    root_name: Path,
    file_name: str,
    bean_index: dict[str, tuple[str, str]],
    counters: Counter[str],
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    servlet_declarations: dict[str, str] = {}
    for element in root.iter():
        tag = local_name(element.tag)
        if tag == 'servlet':
            names: dict[str, ET.Element] = {}
            for child in element:
                child_tag = local_name(child.tag)
                if child_tag in {'servlet-name', 'servlet-class', 'jsp-file', 'name', 'class'}:
                    names[child_tag] = child
            name_el = names.get('servlet-name') if 'servlet-name' in names else names.get('name')
            class_el = (
                names.get('servlet-class')
                if 'servlet-class' in names
                else (names.get('jsp-file') if 'jsp-file' in names else names.get('class'))
            )
            servlet_name = normalize_symbol(name_el.text if name_el is not None else None)
            servlet_class = normalize_symbol(class_el.text if class_el is not None else None)
            if servlet_name and servlet_class:
                servlet_declarations[servlet_name] = servlet_class
                continue
        if tag == 'servlet-mapping':
            servlet_name = None
            path_values: list[str] = []
            for child in element:
                child_tag = local_name(child.tag)
                if child_tag in {'servlet-name', 'name'}:
                    servlet_name = normalize_symbol(child.text)
                elif child_tag in {'url-pattern', 'pattern', 'pathSpec', 'path', 'url'}:
                    normalized_path = normalize_symbol(child.text)
                    if normalized_path:
                        path_values.append(normalized_path)
            if servlet_name and path_values:
                handler_ref = servlet_declarations.get(servlet_name)
                for path_value in path_values:
                    candidates.append({
                        'candidate_id': candidate_id_for(f'{file_name}#servlet-mapping:{servlet_name}', 'servlet-mapping', path_value, handler_ref, counters['servlet_mapping']),
                        'source_ref': f'{file_name}#servlet-mapping:{servlet_name}',
                        'discovery_rule_id': 'xml.servlet.mapping',
                        'registrar_symbol': 'servlet-mapping',
                        'path_expression': path_value,
                        'handler_reference': handler_ref,
                        'resolution_state': 'resolved' if handler_ref else 'unresolved_handler',
                        'context_expression': None,
                        'handler_source_ref': None,
                    })
                    counters['servlet_mapping'] += 1

    for element in root.iter():
        tag = local_name(element.tag)
        symbol = normalize_symbol(element.attrib.get('class') or element.attrib.get('type'))
        if not symbol or not is_registration_symbol(symbol):
            continue
        properties, _ = child_properties(element)
        path_name, path_value = find_path_element(element)
        handler, handler_source, unresolved = extract_handler(element, properties, bean_index, file_name)
        if not path_value and not handler:
            continue
        bean_identity = element.attrib.get('id') or element.attrib.get('name')
        source_ref = f'{file_name}#bean={
            bean_identity or local_name(element.tag)
        }'
        if path_name:
            source_ref += f':{path_name}'
        resolution_state = 'resolved'
        if not path_value:
            resolution_state = 'unresolved_path'
        elif not handler:
            resolution_state = 'unresolved_handler'
        elif unresolved:
            resolution_state = 'unresolved_handler'
        candidates.append({
            'candidate_id': candidate_id_for(source_ref, symbol, path_value, handler, counters['bean_registration']),
            'source_ref': source_ref,
            'discovery_rule_id': 'xml.bean.registration',
            'registrar_symbol': symbol,
            'path_expression': path_value,
            'handler_reference': handler,
            'resolution_state': resolution_state,
            'context_expression': (lambda e: property_value(e) if e is not None else None)(properties.get('context')),
            'handler_source_ref': handler_source if handler_source != file_name else None,
        })
        counters['bean_registration'] += 1

    for element in root.iter():
        tag = local_name(element.tag)
        if tag in {'bean', 'service', 'component', 'property', 'servlet', 'servlet-mapping'}:
            continue
        attributes = element.attrib
        path_attr = next((name for name in PATH_ATTRIBUTE_NAMES if normalize_symbol(attributes.get(name))), None)
        handler_attr = next((name for name in HANDLER_ATTRIBUTE_NAMES if normalize_symbol(attributes.get(name))), None)
        if not path_attr or not handler_attr:
            continue
        path_value = normalize_symbol(attributes[path_attr])
        handler_value = normalize_symbol(attributes[handler_attr])
        source_ref = f'{file_name}#{tag}'
        candidates.append({
            'candidate_id': candidate_id_for(source_ref, tag, path_value, handler_value, counters['generic_element']),
            'source_ref': source_ref,
            'discovery_rule_id': 'xml.generic.route_element',
            'registrar_symbol': tag,
            'path_expression': path_value,
            'handler_reference': handler_value,
            'resolution_state': 'resolved',
            'context_expression': None,
            'handler_source_ref': None,
        })
        counters['generic_element'] += 1
    return candidates


def _append_xml(name: str, data: bytes, scanned_files: list[dict[str, Any]],
                documents: list[tuple[str, ET.Element]], failures: list[dict[str, Any]]) -> None:
    try:
        root = ET.fromstring(data)
        documents.append((name, root))
        scanned_files.append({
            'path': name,
            'content_identity': f'sha256:{sha256_bytes(data)}',
            'size_bytes': len(data),
        })
    except (OSError, ET.ParseError, ValueError) as error:
        failures.append({
            'source_ref': name,
            'reason': str(error),
            'size_bytes': len(data),
            'impact': 'inventory_completeness',
        })


def _inspect_container(name: str, handle, suffix: str, depth: int,
                       scanned_files: list[dict[str, Any]],
                       documents: list[tuple[str, ET.Element]],
                       failures: list[dict[str, Any]]) -> None:
    """Read XML from zip/tar soup without extracting launcher or package archives."""
    if depth >= MAX_ARCHIVE_DEPTH:
        failures.append({
            'source_ref': name,
            'reason': 'nested archive exceeds scanner depth budget',
            'impact': 'inventory_completeness',
        })
        return
    try:
        if suffix in ZIP_COMPATIBLE_SUFFIXES:
            archive = zipfile.ZipFile(handle)
        else:
            archive = tarfile.open(fileobj=handle, mode='r:*')
    except (OSError, zipfile.BadZipFile, tarfile.ReadError) as error:
        failures.append({
            'source_ref': name,
            'reason': f'container unreadable: {error}',
            'impact': 'inventory_completeness',
        })
        return
    try:
        entries = archive.infolist() if isinstance(archive, zipfile.ZipFile) else archive.getmembers()
        for info in entries:
            is_dir = info.is_dir() if suffix in ZIP_COMPATIBLE_SUFFIXES else info.isdir()
            if is_dir:
                continue
            member_name = info.filename if suffix in ZIP_COMPATIBLE_SUFFIXES else info.name
            member_suffix = Path(member_name).suffix.casefold()
            if not member_name.lower().endswith('.tar.gz') and member_suffix not in {
                '.xml', '.zip', '.jar', '.war', '.ear', '.kar', '.apk',
                '.aar', '.ipa', '.tar', '.tgz', '.bz2', '.xz', '.lzma',
            }:
                continue
            member_ref = f'{name}#{member_name}'
            if suffix in ZIP_COMPATIBLE_SUFFIXES:
                if member_suffix == '.xml':
                    data = archive.read(info)
                    _append_xml(member_ref, data, scanned_files, documents, failures)
                    continue
                with archive.open(info, 'r') as nested:
                    _inspect_container(member_ref, nested,
                                       member_suffix if member_suffix else '.zip',
                                       depth + 1, scanned_files, documents, failures)
            else:
                raw = archive.extractfile(info)
                if raw is None:
                    failures.append({
                        'source_ref': member_ref,
                        'reason': 'archived file could not be opened',
                        'impact': 'inventory_completeness',
                    })
                    continue
                if member_suffix == '.xml':
                    _append_xml(member_ref, raw.read(), scanned_files, documents, failures)
                    continue
                _inspect_container(member_ref, raw,
                                   member_suffix if member_suffix else '.tar',
                                   depth + 1, scanned_files, documents, failures)
    finally:
        archive.close()


def inspect_material(path: Path, relative: str,
                     scanned_files: list[dict[str, Any]], documents: list[tuple[str, ET.Element]],
                     failures: list[dict[str, Any]]) -> bool:
    """Inspect one physical file. Returns True if the file was inspected."""
    suffix = path.suffix.casefold()
    if suffix not in XML_SUFFIXES and suffix not in ARCHIVE_SUFFIXES:
        return False
    if suffix == '.xml':
        try:
            data = path.read_bytes()
            _append_xml(relative, data, scanned_files, documents, failures)
        except OSError as error:
            failures.append({
                'source_ref': relative,
                'reason': str(error),
                'size_bytes': path.stat().st_size,
                'impact': 'inventory_completeness',
            })
        return True
    try:
        with path.open('rb') as handle:
            _inspect_container(relative, handle, suffix, 0,
                               scanned_files, documents, failures)
    except (OSError, zipfile.BadZipFile, tarfile.ReadError) as error:
        failures.append({
            'source_ref': relative,
            'reason': str(error),
            'size_bytes': path.stat().st_size,
            'impact': 'inventory_completeness',
        })
    return True


def discover_xml_documents(
    root_name: Path,
) -> tuple[list[tuple[str, ET.Element]], list[dict[str, Any]], list[dict[str, Any]], Counter[str], int, int]:
    """Collect free XML and XML members of common archive containers."""
    documents: list[tuple[str, ET.Element]] = []
    scanned_files: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    unsupported: Counter[str] = Counter()
    archive_count = 0
    physical_file_count = 0
    material_paths = [root_name] if root_name.is_file() else sorted(
        path for path in root_name.rglob('*') if path.is_file()
    )
    for path in material_paths:
        physical_file_count += 1
        relative = path.name if root_name.is_file() else relative_path(root_name, path)
        suffix = path.suffix.casefold()
        if suffix not in XML_SUFFIXES and suffix not in ARCHIVE_SUFFIXES:
            unsupported[suffix or '<none>'] += 1
            continue
        if suffix != '.xml':
            archive_count += 1
        inspect_material(path, relative, scanned_files, documents, failures)
    return documents, scanned_files, failures, unsupported, archive_count, physical_file_count


def scan(root_name: Path, extra_roots: list[Path] | tuple[Path, ...] = ()) -> dict[str, Any]:
    root_name = root_name.resolve()
    if not root_name.exists():
        raise SystemExit(f'input path does not exist: {root_name}')
    documents, scanned_files, parse_failures, excluded_types, archive_count, all_files = discover_xml_documents(root_name)
    extra_root_paths: list[str] = []
    for extra_idx, raw_extra in enumerate(extra_roots or (), 1):
        extra_resolved = Path(raw_extra).resolve()
        if not extra_resolved.exists():
            raise SystemExit(f'extra root path does not exist: {extra_resolved}')
        extra_root_paths.append(extra_resolved.as_posix())
        e_docs, e_scanned, e_fail, e_excl, e_arch, e_all = discover_xml_documents(extra_resolved)
        prefix = f'extra_root_{extra_idx}'
        for doc_name, tree_root in e_docs:
            documents.append((f'{prefix}/{doc_name}', tree_root))
        for item in e_scanned:
            scanned_files.append({**item, 'path': f'{prefix}/{item["path"]}'})
        for fail in e_fail:
            parse_failures.append({**fail, 'source_ref': f'{prefix}/{fail["source_ref"]}'})
        excluded_types.update(e_excl)
        archive_count += e_arch
        all_files += e_all
    bean_index = build_bean_index(documents)
    candidates: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    for name, tree_root in documents:
        candidates.extend(scan_document(Path(name), tree_root, root_name, name, bean_index, counters))
    candidates.sort(key=lambda item: (
        item.get('source_ref') or '', item.get('path_expression') or '',
        item.get('handler_reference') or '', item['candidate_id'],
    ))
    input_material = ''.join(
        f'{item["path"]}\u0000{item["content_identity"]}\n'
        for item in scanned_files
    )
    scan_gaps: list[dict[str, Any]] = [
        {
            'gap_id': 'adapter.xml_and_archive_only',
            'reason': 'Only free XML and zip-compatible archive XML registration adapters executed; other route-definition materials require a framework-specific adapter or expert review.',
            'impact': 'inventory_completeness',
            'affected_file_count': sum(excluded_types.values()),
            'affected_extensions': sorted(excluded_types),
        },
    ]
    parse_failures.sort(key=lambda item: item['source_ref'])
    scan_gaps.extend({
        'gap_id': f'parse_failure.{index}',
        'reason': item['reason'],
        'impact': 'inventory_completeness',
        'source_ref': item['source_ref'],
    } for index, item in enumerate(parse_failures, 1))
    snapshot_ref: dict[str, Any] = {
        'root': root_name.as_posix(),
        'all_file_count': all_files,
        'scanned_xml_artifact_count': len(scanned_files),
        'scanned_zip_archive_count': archive_count,
        'identity_sha256': sha256_bytes(input_material.encode('utf-8')),
    }
    if extra_root_paths:
        snapshot_ref['extra_roots'] = extra_root_paths
    return {
        'schema': SCHEMA,
        'input_snapshot_ref': snapshot_ref,
        'adapter_versions': ADAPTER_VERSIONS,
        'parser_options': PARSER_OPTIONS,
        'scanned_files': scanned_files,
        'scan_gaps': scan_gaps,
        'summary': {
            'candidate_count': len(candidates),
            'route_path_candidate_count': sum(bool(item.get('path_expression')) for item in candidates),
            'resolved_handler_candidate_count': sum(bool(item.get('handler_reference')) and item.get('resolution_state') == 'resolved' for item in candidates),
            'unresolved_candidate_count': sum(item.get('resolution_state') != 'resolved' for item in candidates),
        },
        'candidates': candidates,
        'dispositions': [],
    }


def write_output(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'input', nargs='?', default='.',
        help='Material root to inventory. The scanner is read-only and recursive.',
    )
    parser.add_argument(
        '--extra-root', action='append', default=[],
        help='Additional read-only root (e.g. effective runtime config dir) merged into XML/bean resolution.',
    )
    parser.add_argument('--output', default='route_source_candidates.json')
    args = parser.parse_args()
    root = Path(args.input)
    payload = scan(root, extra_roots=[Path(p) for p in args.extra_root])
    write_output(payload, Path(args.output))
    print(json.dumps({
        'ok': True,
        'schema': payload['schema'],
        'input': root.as_posix(),
        'output': Path(args.output).resolve().as_posix(),
        'candidate_count': payload['summary']['candidate_count'],
        'unresolved_candidate_count': payload['summary']['unresolved_candidate_count'],
        'scan_gaps': len(payload['scan_gaps']),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
