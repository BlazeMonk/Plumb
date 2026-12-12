"""Local operator source permits and non-destructive workspace maintenance."""

from pydantic import BaseModel, ConfigDict, StrictBool

from plumb.api.responses import success


class SourcePermitBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    spec: dict
    authorize_source: StrictBool = False


class SourceDownloadBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    permit_id: str
    request_id: str


class RestoreBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    backup_id: str
    destination: str


def add_workspace_routes(app, service):
    @app.get('/sources')
    def sources():
        return success(service.source_catalog())

    @app.post('/source-permits')
    def authorize(body: SourcePermitBody):
        return success(service.authorize_source(body.spec, authorize_source=body.authorize_source))

    @app.post('/source-permits/{permit_id}/revoke')
    def revoke(permit_id: str):
        return success(service.revoke_source(permit_id))

    @app.post('/source-imports')
    def download(body: SourceDownloadBody):
        return success(service.download_source(body.permit_id, body.request_id))

    @app.post('/source-imports/{request_id}/recover')
    def recover(request_id: str):
        return success(service.recover_source(request_id))

    @app.get('/operations/doctor')
    def doctor():
        return success(service.doctor())

    @app.post('/operations/backup')
    def backup():
        return success(service.backup())

    @app.post('/operations/restore')
    def restore(body: RestoreBody):
        return success(service.restore(body.backup_id, body.destination))
