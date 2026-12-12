"""The collected files, not author staging receipts, identify the object being audited."""


def citation_contract(work):
    return {
        'submitted_artifact_refs': list(work.exit_review_artifact_refs),
        'rule': 'Each met exit_gate_coverage item must cite at least one of these collected '
                'artifact IDs in evidence_refs. Source-submission staged-artifact IDs, upstream '
                'files and manifests do not identify the current submitted file. Cite original '
                'observations separately for facts; artifact content is not proof of its own claims.',
    }


def missing_artifact_citation(work, row):
    if (row.get('verdict') != 'met' or not work.exit_review_artifact_refs
            or set(work.exit_review_artifact_refs).intersection(row.get('evidence_refs', ()))):
        return None
    return (f"Exit audit item {row.get('item_id')!r} must cite the submitted artifact whose contents "
            'it checked. Use the relevant taskpack.audit.submitted_files[].artifact_ref in evidence_refs: '
            + ', '.join(work.exit_review_artifact_refs)
            + '. Staging receipts, upstream files and manifests do not satisfy this requirement.')
