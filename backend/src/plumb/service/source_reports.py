"""Read the latest immutable source report through the ordinary report endpoint."""

from plumb.persistence.published_reports import latest_source_report, publish_source_report


class ArtifactNotFound(LookupError):
    """The task's latest published reports do not expose this artifact."""


def read_research_artifact(store, evidence, task_id, evidence_id) -> tuple[str, bytes]:
    # Report host paths are convenience copies, never a download authority or byte source.
    try:
        for kind in ('source_research_report', 'source_experiment_report', 'product_research_report'):
            report = latest_source_report(store, evidence, task_id, kind=kind)
            references = (report or {}).get('artifact_refs', {})
            name = next((name for name, ref in references.items()
                         if ref['evidence_id'] == evidence_id), None)
            if name is not None:
                return name, evidence.read_bytes(task_id, evidence_id)
        from plumb.service.expert_deliveries import published_artifact

        if name := published_artifact(store, task_id, evidence_id):
            return name, evidence.read_bytes(task_id, evidence_id)
    except FileNotFoundError:
        raise ArtifactNotFound('Research artifact not found.') from None
    raise ArtifactNotFound('Research artifact not found.')


__all__ = ['ArtifactNotFound', 'latest_source_report', 'publish_source_report', 'read_research_artifact']
