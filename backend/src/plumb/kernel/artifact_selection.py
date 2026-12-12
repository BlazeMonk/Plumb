"""Local author choices over the frozen receipts of one logical delivery."""


def selection_contract(output, inventory, errors):
    paths = {row['artifact_ref']: row['relative_path'] for row in inventory}
    contract = {'paths': paths, 'fixed': [], 'sequence': [], 'choices': {}, 'path_choices': {}}
    if any(row['path'] == '$.artifact_refs' for row in errors):
        _reference_choices(contract, output)
    for error in errors:
        if error['code'] != 'artifact_path':
            continue
        index = int(error['path'].split('[')[1].split(']')[0])
        original = output['exit_gate_coverage'][index]['artifact_paths']
        contract['path_choices'][error['path']] = {
            'available': error['available'],
            'retained': [path for path in original if path not in error['invalid']],
        }
    return contract


def _reference_choices(contract, output):
    paths = contract['paths']
    selected = output.get('artifact_refs', [])
    inline = {row['relative_path'] for row in output.get('artifacts', [])}
    groups = {}
    for reference in selected:
        key = 'path:' + paths[reference] if reference in paths else 'unknown:' + reference
        groups.setdefault(key, []).append(reference)
    known = {ref for ref in selected if ref in paths}
    selected_paths = {paths[ref] for ref in known}
    unknown_choices = [ref for ref, path in paths.items()
                       if path not in inline and (path not in selected_paths or ref in known)]
    for key, references in groups.items():
        reference = references[0]
        if reference not in paths:
            options = unknown_choices
        elif paths[reference] in inline:
            options = [None]  # The author explicitly retains the frozen inline file.
        elif len(references) > 1:
            options = list(dict.fromkeys(references))
        else:
            contract['fixed'].append(reference)
            contract['sequence'].append({'reference': reference})
            continue
        contract['choices'][key] = options
        contract['sequence'].append({'selection': key})


def reference_schema(contract):
    fields = {key: {'type': 'null' if options == [None] else 'string', 'enum': options}
              for key, options in contract['choices'].items()}
    return {'type': 'object', 'additionalProperties': False,
            'required': list(fields), 'properties': fields,
            'description': 'Choose each disputed path or unknown receipt explicitly. Fixed receipts are retained.'}


def compose_references(contract, selections):
    references = [item['reference'] if 'reference' in item else selections[item['selection']]
                  for item in contract['sequence']]
    # Selecting the exact same receipt for an unknown ID explicitly identifies a duplicate.
    return list(dict.fromkeys(reference for reference in references if reference is not None))


def content_problem(candidate, contract):
    if not contract:
        return None
    references = candidate.get('artifact_refs', [])
    if contract['sequence']:
        if any(reference not in references for reference in contract['fixed']):
            return 'Artifact correction cannot remove an already valid selected receipt.'
        if any(reference not in contract['paths'] for reference in references):
            return 'Artifact correction must select exact receipts from the frozen logical delivery.'
        paths = [contract['paths'][reference] for reference in references]
        paths.extend(row['relative_path'] for row in candidate.get('artifacts', []))
        if len(paths) != len(set(paths)):
            return 'Artifact correction must select exactly one receipt per relative path.'
    selected_paths = {contract['paths'][ref] for ref in references if ref in contract['paths']}
    selected_paths.update(row['relative_path'] for row in candidate.get('artifacts', []))
    for field, choices in contract['path_choices'].items():
        index = int(field.split('[')[1].split(']')[0])
        selected = candidate['exit_gate_coverage'][index]['artifact_paths']
        if not set(choices['retained']) <= set(selected):
            return field + ' cannot remove an already valid artifact path.'
        if len(selected) != len(set(selected)) or not set(selected) <= selected_paths:
            return field + ' must use unique paths selected in this same corrected delivery.'
    return None


def narrow_resolved_choices(contract, patch):
    """Later diagnosed fields cannot reopen an author's already valid version selection."""
    selected = patch.get('corrections', {}).get('$.artifact_refs')
    if selected is not None:
        return {**contract, 'choices': {key: [value] for key, value in selected.items()}}
    return contract
