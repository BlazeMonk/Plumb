"""The identified checkpoint describes material, not the machine's installed tools."""

from plumb.contracts.tool_errors import ToolArgumentError, value_type

KINDS = ('package', 'source', 'firmware', 'service', 'library')
EXAMPLE = {'product': 'observed product or unknown', 'version': 'unknown',
           'material_kind': 'package', 'material_access': 'needs_preparation'}
HELP = (
    'For stage=identified, details describes the target material, not machine/tool inventory: '
    '{product:"observed product or unknown",version:"unknown",material_kind:"package",'
    'material_access:"needs_preparation"}. product/version are nonempty strings; use explicit '
    'unknown when not established. material_kind is package|source|firmware|service|library, '
    'chosen from actual observations. material_access is needs_preparation (default) or readable; '
    'readable also needs readable_paths and matching current plumb_lab_read receipts. '
    'Machine/tool observations can be recorded as documented/compatible with their actual facts; '
    'identified is not required for those stages. '
)


def require_material_identity(details):
    missing = [field for field in ('product', 'version', 'material_kind') if field not in details]
    if missing:
        raise ToolArgumentError('Identification needs product, version (or explicit unknown), and material_kind.',
                                field='details', expected=EXAMPLE, missing=missing)
    for field in ('product', 'version', 'material_kind'):
        if not isinstance(details[field], str) or not details[field].strip():
            raise ToolArgumentError(f'Identification {field} must be nonempty text.',
                                    field='details.' + field, expected='nonempty string',
                                    actual=value_type(details[field]))
    if details['material_kind'] not in KINDS:
        raise ToolArgumentError('Unsupported material_kind.', field='details.material_kind',
                                expected=list(KINDS), actual=details['material_kind'])
    if details.get('material_access', 'needs_preparation') not in ('readable', 'needs_preparation'):
        raise ToolArgumentError('material_access must be readable or needs_preparation.',
                                field='details.material_access', expected=['readable', 'needs_preparation'],
                                actual=details['material_access'])
