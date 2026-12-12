"""Read the identities managed by Plumb, scoped to the selected task."""

from plumb.kernel.agents import AGENTS


class AgentOperations:
    def _cleanup_resources(self, task_id, *, recover=True):
        cleanup = self._deployment.cleanup(task_id)
        if self._host_tools is None or not self._host_tools.lab.pending(task_id):
            return cleanup
        if not recover:
            return {**cleanup, 'cleanup_confirmed': False, 'lab': {'cleanup_confirmed': False}}
        lab = self._host_tools.lab.recover(task_id)
        return {**cleanup, 'lab': lab,
                'cleanup_confirmed': cleanup['cleanup_confirmed'] and lab['cleanup_confirmed']}

    def _reconcile_preparations(self, store, task_id):
        from plumb.service.prerequisite_inline import schedule_inline_recovery

        if self._host_tools is not None:
            schedule_inline_recovery(self._host_tools.prerequisites, store, task_id)

    def progress(self, task_id):
        from plumb.service.progress import task_progress

        self._require_task(task_id)
        return task_progress(self._store, task_id)

    def agents(self, task_id):
        from plumb.service.research_members import research_members

        self._require_task(task_id)
        return research_members(self._store, task_id, self._evidence)

    def trace(self, task_id):
        from plumb.kernel.store import KernelStore
        from plumb.persistence.repository import Repository
        from plumb.service.execution_trace import task_trace

        self._require_task(task_id)
        with Repository.read_snapshot(self._store._repo.path) as repository:
            return task_trace(KernelStore(repository), self._evidence, task_id)

    def agent_artifact(self, task_id, agent_id, reference):
        from plumb.service.member_artifacts import read_member_artifact

        self._require_agent(task_id, agent_id)
        return read_member_artifact(self._store, self._evidence, task_id, agent_id, reference)

    def agent_evidence(self, task_id, agent_id, reference):
        from plumb.service.member_evidence import read_member_evidence

        self._require_agent(task_id, agent_id)
        return read_member_evidence(self._store, self._evidence, task_id, agent_id, reference)

    def _require_agent(self, task_id, agent_id):
        self._require_task(task_id)
        row = self._store._repo.load(AGENTS, agent_id)
        if row is None or row[0]['task_id'] != task_id:
            raise ValueError(f'Agent {agent_id} does not belong to task {task_id}.')
        return row[0]
