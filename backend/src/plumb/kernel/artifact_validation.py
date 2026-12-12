"""Share mechanical file checks between staging feedback and final acceptance."""

import ast
import csv
import hashlib
import io
import json
from pathlib import PurePosixPath
import re

from plumb.material_index import materials_index_problem


def artifact_content_diagnostic(relative_path, content, contract):
    """Return structured CSV validation diagnostics without repairing content."""
    name = PurePosixPath(relative_path)
    if name.suffix != '.csv':
        return None
    diagnostic = _csv_diagnostic(content, contract.get('csv_columns', {}).get(name.name))
    if isinstance(diagnostic, dict):
        diagnostic['relative_path'] = relative_path
    return diagnostic


def artifact_content_problem(relative_path, content, contract):
    name = PurePosixPath(relative_path)
    try:
        if name.suffix == '.json':
            document = json.loads(content)
        if name.name == 'materials_index.json':
            return materials_index_problem(document)
        if name.name == 'env_state.json':
            return _deployment_state_problem(document)
        if name.name == 'deployment_result.json':
            return _deployment_result_problem(document)
        if name.suffix == '.csv':
            return _csv_problem(content, contract.get('csv_columns', {}).get(name.name))
        if name.name == 'extraction_location.json':
            return _host_archive_problem(document)
        if name.name == 'location.json' and _is_restoration_location_contract(contract):
            return _restoration_location_problem(document)
        if name.suffix == '.md':
            return _markdown_problem(content, contract.get('markdown_sections', {}).get(name.name, ()))
        if name.suffix == '.py':
            ast.parse(content, filename=str(name))
    except (ValueError, csv.Error, SyntaxError) as error:
        return f'Artifact {name} is malformed: {error}'
    return ''





def _csv_diagnostic(content, columns):
    reader = csv.reader(io.StringIO(content), strict=True)
    try:
        header = next(reader, [])
        if not header:
            return _structured_csv_error(
                'artifact_csv_header_error', content,
                'CSV artifact has no header.', parser_line_number=0)
        if columns and header != columns:
            return _structured_csv_error(
                'artifact_csv_header_error', content,
                'CSV header does not match the expert dossier.',
                parser_line_number=1,
                expected=_bounded_header_metadata(columns),
                actual=_bounded_header_metadata(header))
        for row in reader:
            if row and len(row) != len(header):
                return _structured_csv_error(
                    'artifact_csv_row_width_error', content,
                    f'CSV rows do not match their header: record ending at line {reader.line_num} '
                    f'has {len(row)} fields; expected {len(header)}. Quote fields containing commas or newlines.',
                    parser_line_number=reader.line_num,
                    expected=len(header), actual=len(row))
    except csv.Error as error:
        return _structured_csv_error(
            'artifact_csv_parse_error', content, str(error),
            parser_line_number=reader.line_num, original_error=str(error))
    return None


def _bounded_header_metadata(columns):
    """Compile a bounded count and preview, even for many empty or oversized names."""
    values = list(columns)
    preview = []
    used_parts = 0
    used_chars = 0
    truncated = False
    for value in values:
        if used_parts >= 16:
            truncated = True
            break
        text = str(value)
        if len(text) > 32:
            text = text[:29] + '...'
            truncated = True
        if used_parts and used_chars + len(text) > 128:
            preview.append('<omitted>')
            truncated = True
            break
        preview.append(text)
        used_parts += 1
        used_chars += len(text)
    return {
        'count': len(values),
        'preview': preview,
        'truncated': truncated,
    }

def _structured_csv_error(code, content, message, *, parser_line_number, expected=None, actual=None, original_error=None):
    return {
        'code': code,
        'message': message,
        'parser_line_number': parser_line_number,
        'content_sha256': hashlib.sha256(content.encode('utf-8')).hexdigest(),
        'next_action': 'regenerate_from_structured_records',
        **({'expected': expected} if expected is not None else {}),
        **({'actual': actual} if actual is not None else {}),
        **({'original_error': original_error} if original_error is not None else {}),
    }


def _deployment_result_problem(document):
    """Validate deployment_result.json while allowing truthful partial/unauthenticated states."""
    required = {
        'server_address', 'username', 'password', 'has_installation_flow',
        'installation_completed', 'login_verified', 'login_page_is_install_state',
        'pages_after_login_accessible',
    }
    optional = {
        'status', 'capabilities', 'capability_flags', 'notes', 'auth_verified',
        'instance_id', 'container', 'container_name', 'runtime_status',
        'product_components', 'active_components', 'deployed_components',
    }
    if not isinstance(document, dict):
        return ('Deployment result requires server_address, username, password, '
                'has_installation_flow, installation_completed, login_verified, '
                'login_page_is_install_state and pages_after_login_accessible.')
    missing = [key for key in sorted(required) if key not in document]
    if missing:
        return 'Deployment result requires ' + ', '.join(missing) + '.'
    extra = [key for key in document if key not in (required | optional)]
    if extra:
        return 'Deployment result contains unsupported fields: ' + ', '.join(sorted(extra)) + '.'
    server_address = document['server_address']
    if not isinstance(server_address, str) or not server_address.strip():
        return 'Deployment result server_address must be a nonempty string.'
    for key in ('username', 'password'):
        value = document[key]
        if not isinstance(value, str):
            return f'Deployment result {key} must be a string.'
    boolean_keys = required - {'server_address', 'username', 'password'}
    for key in boolean_keys:
        if not isinstance(document[key], bool):
            return f'Deployment result {key} must be a boolean.'
    if document['login_verified'] is True:
        for key in ('username', 'password'):
            if not document[key].strip():
                return f'Deployment result {key} must be nonempty when login_verified is true.'
        if document['login_page_is_install_state'] is True:
            return 'Deployment result login_page_is_install_state must be false when login_verified is true.'
    return ''


def _deployment_state_problem(document):
    """Validate the machine-facing deployment state without guessing product semantics."""
    required = ('target', 'access_validation', 'runtime_status', 'startup_health',
                'entry_contract', 'state_evidence')
    if not isinstance(document, dict):
        return ('Deployment state requires target, access_validation, runtime_status, '
                'startup_health, entry_contract and state_evidence.')
    missing = [key for key in required if key not in document]
    if missing:
        return 'Deployment state requires ' + ', '.join(missing) + '.'

    target = document.get('target')
    entries = document.get('entry_contract')
    if not isinstance(target, dict) or not isinstance(entries, list):
        return 'Deployment state requires a target object and an entry_contract array.'
    state = document.get('runtime_status')
    if state not in ('ready', 'partial', 'blocked'):
        return 'Deployment state runtime_status must be ready, partial, or blocked.'

    declared = target.get('declared_entry_count')
    known_denominator = type(declared) is int and declared >= 0
    if not known_denominator:
        # Unknown entry contracts are legal failed/blocked observations, but cannot support ready.
        if state != 'ready':
            return ''
        return 'ready requires a positive declared_entry_count and a complete entry_contract.'
    if declared and len(entries) != declared:
        return f'entry_contract must cover declared_entry_count: expected {declared}, got {len(entries)}.'
    if state != 'ready':
        return ''

    if not declared:
        return 'ready requires a positive declared_entry_count and a complete entry_contract.'
    startup = document.get('startup_health', {})
    allowed_init = ('completed', 'not_applicable')
    if not isinstance(startup, dict) or startup.get('initialization_state') not in allowed_init:
        return 'ready requires initialization_state=completed or evidence-based not_applicable.'
    if not isinstance(startup.get('fatal_signals'), list) or startup['fatal_signals']:
        return 'ready requires current fatal_signals=[].'
    if not isinstance(startup.get('evidence_refs'), list) or not startup['evidence_refs']:
        return 'ready requires startup_health evidence_refs.'
    if not isinstance(document.get('state_evidence'), list) or not document['state_evidence']:
        return 'ready requires state_evidence.'
    for entry in entries:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get('protocol'), str)
                or not entry.get('protocol', '').strip()
                or not isinstance(entry.get('address'), str)
                or not entry.get('address', '').strip()
                or not isinstance(entry.get('validation'), dict)
                or entry['validation'].get('status') != 'passed'):
            return 'ready requires valid protocol, address and validation.status=passed for every declared entry.'
    access = document.get('access_validation')
    if (not isinstance(access, dict) or access.get('status') != 'passed'
            or not isinstance(access.get('protocol'), str)
            or not access.get('protocol', '').strip()
            or not isinstance(access.get('entry_url'), str)
            or not access.get('entry_url', '').strip()):
        return 'ready requires access_validation status, protocol and entry_url.'
    if (access.get('credential_required') is True
            and (not isinstance(access.get('credentials'), list) or not access['credentials'])):
        return 'ready requires reusable credentials when access_validation.credential_required=true.'
    return ''

def _markdown_problem(content, sections):
    headings = {re.sub(r'^\d+[.、) ]\s*', '', title).strip()
                for title in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', content, re.MULTILINE)}
    missing = [title for title in sections if title not in headings]
    return 'Missing required Markdown sections: ' + ', '.join(missing) if missing else ''


def _csv_problem(content, columns):
    reader = csv.reader(io.StringIO(content), strict=True)
    header = next(reader, [])
    if not header:
        return 'CSV artifact has no header.'
    if columns and header != columns:
        return 'CSV header does not match the expert dossier.'
    for row in reader:
        if row and len(row) != len(header):
            return (f'CSV rows do not match their header: record ending at line {reader.line_num} '
                    f'has {len(row)} fields; expected {len(header)}. Quote fields containing commas or newlines.')
    return ''

def _is_restoration_location_contract(contract):
    return any(
        isinstance(pattern, str) and pattern.startswith('restored_code/')
        and pattern.endswith('/location.json')
        for pattern in contract.get('required_paths', ())
    )


def _restoration_location_problem(document):
    """Validate the compact, format-neutral restoration pointer and closure counters."""
    if not isinstance(document, dict):
        return ('Restoration location requires coverage_contract, artifact_id, source_root_abs '
                'and a carrier_closure object.')
    missing = [key for key in ('coverage_contract', 'artifact_id', 'source_root_abs',
                               'carrier_closure') if key not in document]
    if missing:
        return 'Restoration location requires ' + ', '.join(missing) + '.'
    if document['coverage_contract'] != 'restoration-coverage/v3':
        return 'Restoration location must use restoration-coverage/v3.'
    if not isinstance(document['artifact_id'], str) or not document['artifact_id'].strip():
        return 'Restoration artifact_id must be a nonempty string.'
    root = document['source_root_abs']
    if (not isinstance(root, str) or '\x00' in root or '..' in PurePosixPath(root).parts
            or not root.startswith('/')):
        return 'Restoration source_root_abs must be an absolute experiment-host POSIX path.'
    closure = document['carrier_closure']
    if not isinstance(closure, dict):
        return 'Restoration carrier_closure must be an object.'
    fields = ('primary_code_carrier_count', 'restored_primary_carrier_count',
              'unresolved_primary_carrier_count', 'unknown_code_carrier_count')
    for field in fields:
        value = closure.get(field)
        if type(value) is not int or value < 0:
            return f'Restoration carrier_closure {field} must be a nonnegative integer.'
    primary = closure['primary_code_carrier_count']
    restored = closure['restored_primary_carrier_count']
    unresolved = closure['unresolved_primary_carrier_count']
    if restored > primary or unresolved > primary:
        return 'Restoration carrier_closure counts must not exceed the primary denominator.'
    if restored + unresolved != primary:
        return ('Restoration carrier_closure must reconcile as '
                'restored_primary_carrier_count + unresolved_primary_carrier_count '
                '= primary_code_carrier_count.')
    return ''


def _is_abs_posix_path(value) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and '\x00' not in value
        and '..' not in PurePosixPath(value).parts
        and PurePosixPath(value).is_absolute()
    )


def _host_archive_problem(document):
    """Validate extraction_location.json across v2 materialized read-only trees and v1 archives.

    v2 materialized read-only directory mode (preferred):
      Points ``extracted_root_abs`` at an in-place read-only directory (``chmod -R a-w``) on the
      authorized lab host, optionally accompanied by ``file_index_path`` and ``file_count``.

    v1 legacy archive mode:
      Preserves compatibility with historical ``archive_path`` pointers without forcing a
      ``.tar.gz`` filename suffix.
    """
    if not isinstance(document, dict):
        return (
            'Extraction location requires extracted_root_abs (v2) or version, kind, '
            'archive_path, archive_bytes, source_ref and evidence_refs (v1).'
        )
    if 'sha256' in document or 'expected_hash' in document or 'hash' in document:
        return 'Extraction location is a path pointer, not a hash receipt.'

    is_v2 = (
        'extracted_root_abs' in document
        or document.get('version') == 2
        or (isinstance(document.get('schema'), str) and document['schema'].startswith('extraction-location/'))
        or document.get('kind') in (
            'materialized_readonly_tree',
            'materialized_tree',
            'readonly_tree',
            'readonly_source_tree',
            'extracted_tree',
            'host_directory',
        )
    )
    if is_v2:
        if not _is_abs_posix_path(document.get('extracted_root_abs')):
            return 'Extraction extracted_root_abs must be an absolute POSIX directory path.'
        if 'version' in document and (
            type(document['version']) is not int or document['version'] not in (1, 2)
        ):
            return 'Extraction location version must be 1 or 2.'
        if 'read_only' in document and document['read_only'] is not True:
            return 'Extraction read_only flag, when present, must be true.'
        if 'file_index_path' in document and document['file_index_path'] not in (None, ''):
            if not _is_abs_posix_path(document['file_index_path']):
                return 'Extraction file_index_path, when present, must be an absolute POSIX path.'
        for count_key in ('file_count', 'entry_count'):
            if count_key in document and (
                type(document[count_key]) is not int or document[count_key] < 0
            ):
                return f'Extraction {count_key}, when present, must be a nonnegative integer.'
        if 'archive_path' in document and document['archive_path'] not in (None, ''):
            if not _is_abs_posix_path(document['archive_path']):
                return 'Extraction archive_path, when present, must be an absolute POSIX path.'
        if 'archive_bytes' in document and (
            type(document['archive_bytes']) is not int or document['archive_bytes'] < 0
        ):
            return 'Extraction archive_bytes, when present, must be a nonnegative integer.'
        if 'source_ref' in document and (
            not isinstance(document['source_ref'], str) or not document['source_ref'].strip()
        ):
            return 'Extraction source_ref, when present, must be nonempty.'
        if 'evidence_refs' in document:
            refs = document['evidence_refs']
            if (
                not isinstance(refs, list)
                or not refs
                or not all(isinstance(ref, str) and ref.strip() for ref in refs)
            ):
                return 'Extraction location evidence_refs must cite one or more evidence ids.'
        problem = _archive_identity_fields_problem(document)
        if problem:
            return problem
        if (
            isinstance(document.get('archive_receipt_ref'), str)
            and isinstance(document.get('evidence_refs'), list)
            and document['archive_receipt_ref'] not in document['evidence_refs']
        ):
            return (
                'archive_binding_mismatch: archive_receipt_ref must also be listed in evidence_refs '
                'so host admission can verify the real archive path and byte count.'
            )
        return ''

    required = ('version', 'kind', 'archive_path', 'archive_bytes', 'source_ref', 'evidence_refs')
    if any(key not in document for key in required):
        return 'Extraction location requires version, kind, archive_path, archive_bytes, source_ref and evidence_refs.'
    if document['version'] != 1 or document['kind'] != 'host_archive':
        return 'Extraction location must identify a v1 host_archive (or provide extracted_root_abs for v2).'
    archive_path = document['archive_path']
    if not _is_abs_posix_path(archive_path):
        return 'Extraction archive_path must be an absolute POSIX path.'
    if type(document['archive_bytes']) is not int or document['archive_bytes'] <= 0:
        return 'Extraction archive_bytes must be a positive integer.'
    if not isinstance(document['source_ref'], str) or not document['source_ref'].strip():
        return 'Extraction source_ref must be nonempty.'
    refs = document['evidence_refs']
    if (not isinstance(refs, list) or not refs
            or not all(isinstance(ref, str) and ref.strip() for ref in refs)):
        return 'Extraction location must cite one or more evidence ids.'
    if 'entry_count' in document and (type(document['entry_count']) is not int
                                        or document['entry_count'] <= 0):
        return 'Extraction entry_count, when present, must be a positive integer.'
    problem = _archive_identity_fields_problem(document)
    if problem:
        return problem
    if isinstance(document.get('archive_receipt_ref'), str) and document['archive_receipt_ref'] not in refs:
        return ('archive_binding_mismatch: archive_receipt_ref must also be listed in evidence_refs '
                'so host admission can verify the real archive path and byte count.')
    return ''


def _archive_identity_fields_problem(document):
    """Validate compact producer/reuse lineage without tying it to the author session."""
    declared = {key for key in ('archive_receipt_ref', 'producer_session_id', 'reuse_of_delivery_id')
                if key in document}
    if not declared:
        return ''
    for key in declared:
        value = document[key]
        if not isinstance(value, str) or not value.strip():
            return f'archive_binding_mismatch: {key}, when present, must be nonempty text.'
    if 'archive_receipt_ref' not in declared:
        return ('archive_binding_mismatch: archive producer metadata requires archive_receipt_ref '
                'naming the original host receipt.')
    if 'reuse_of_delivery_id' in declared and 'producer_session_id' not in declared:
        return ('archive_binding_mismatch: reuse_of_delivery_id requires producer_session_id '
                'identifying the actual archive-producing session.')
    return ''
