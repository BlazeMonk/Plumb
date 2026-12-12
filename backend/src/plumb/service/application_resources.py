"""Durable application intents; a missing create receipt is never proof of absence."""

import json
import time
import uuid

from plumb.adapters.application_node import ApplicationNode
from plumb.persistence.source_runtime import SourceRuntime

COLLECTION = 'application_resources'


class ApplicationResources:
    def __init__(self, store, evidence, ids):
        self.store, self.evidence, self.ids = store, evidence, ids

    def rows(self, task_id):
        rows = [(key, row, rev) for key, row, rev in self.store._repo.list_collection(COLLECTION)
                if row['task_id'] == task_id and row.get('kind', 'local') == 'local']
        return sorted(rows, key=lambda entry: int(entry[0].removeprefix('app-')))

    def active(self, task_id):
        return [(key, row, rev) for key, row, rev in self.rows(task_id)
                if not row['cleanup_confirmed']]

    def create(self, task_id, session_id, service, network, deadline, cancelled, lock_fd):
        resource_id, nonce = self.ids.mint('app'), uuid.uuid4().hex
        image = self._pinned_image(task_id, service)
        row = {'task_id': task_id, 'session_id': session_id, 'resource_id': resource_id,
               'service': service['name'], 'image': image, 'authorized_image': service['image'], 'nonce': nonce,
               'name': f'plumb-app-{nonce}', 'cleanup_confirmed': False, 'simulation': True}
        self.store._repo.save(COLLECTION, resource_id, row, 0)
        node = ApplicationNode(image)
        state = {**row, 'lock_fd': lock_fd,
                 'publish_state': lambda event: self._publish(resource_id, event)}
        node.prepare(state, deadline, cancelled)
        instance = node.start(state, service, network, deadline, cancelled)
        ready = node.ready(state, instance, service['ready_command'], deadline, cancelled)
        self._publish(resource_id, {'phase': 'ready', 'instance_id': instance, **ready})
        return resource_id, instance

    def _pinned_image(self, task_id, service):
        for _key, row, _revision in self.rows(task_id):
            if row['service'] == service['name'] and (prepared := self.phase(row, 'prepared')):
                return prepared['image_id']
        return service['image']

    def _publish(self, resource_id, event):
        row, revision = self.store._repo.load(COLLECTION, resource_id)
        phase = event['phase']
        evidence_id = f'{resource_id}-{phase}'
        payload = {**event, 'task_id': row['task_id'], 'resource_id': resource_id,
                   'simulation': True}
        self.evidence.put(row['task_id'], evidence_id, json.dumps(payload).encode(),
                          kind='application_resource')
        self.store._repo.save(COLLECTION, resource_id,
                             {**row, phase: payload, 'last_evidence_id': evidence_id}, revision)

    def state(self, row, lock_fd):
        # Intent evidence is published before the CAS projection. Recovery reads both so a
        # coordinator crash between those writes cannot erase an attempted create.
        state = {**row, **self.phase(row, 'prepared'), 'lock_fd': lock_fd}
        state['publish_state'] = lambda event: self._publish(row['resource_id'], event)
        return state

    def phase(self, row, phase):
        ref = f'{row["resource_id"]}-{phase}'
        if self.evidence.exists(row['task_id'], ref):
            return json.loads(self.evidence.read_bytes(row['task_id'], ref))
        return row.get(phase, {})

    def cleanup(self, task_id, lock_fd):
        attempts = []
        for key, row, _revision in reversed(self.active(task_id)):
            receipt = self._cleanup_one(row, lock_fd)
            attempts.append({'resource_id': key, **receipt})
            if receipt['cleanup_confirmed']:
                self._publish(key, {'phase': 'cleaned', **receipt})
                current, revision = self.store._repo.load(COLLECTION, key)
                self.store._repo.save(COLLECTION, key, {**current, 'cleanup_confirmed': True}, revision)
        return {'cleanup_confirmed': all(row['cleanup_confirmed'] for row in attempts),
                'attempts': attempts, 'simulation': True}

    def _cleanup_one(self, row, lock_fd):
        if self.phase(row, 'cleaned'):
            return self.phase(row, 'cleaned')
        prepared = self.phase(row, 'prepared')
        if not prepared:
            return {'cleanup_confirmed': True, 'reason': 'No create request was issued.'}
        try:
            return ApplicationNode(row['image']).recover(
                prepared, create_requested=self.phase(row, 'create_requested'),
                created=self.phase(row, 'created') or self.phase(row, 'cleanup_observed'),
                lock_fd=lock_fd, publish_state=lambda event: self._publish(row['resource_id'], event))
        except RuntimeError as error:
            return {'cleanup_confirmed': False, 'reason': str(error)}

    def observe(self, task_id, deadline, cancelled, lock_fd):
        observations = []
        for _key, row, _revision in self.active(task_id):
            state = self.state(row, lock_fd)
            instance = self.phase(row, 'created')['instance_id']
            observed = ApplicationNode(row['image']).inspect(state, instance, deadline, cancelled)
            observations.append({'service': row['service'], 'instance_id': instance,
                                 'state': observed, 'evidence_id': row['last_evidence_id']})
        return observations

    def probe(self, task_id, contract, requests, session_id, deadline, cancelled, lock_fd):
        active = self.active(task_id)
        anchor = self.phase(active[0][1], 'created')['instance_id']
        service = {'name': 'plumb-prober', 'image': contract['probe_image'],
                   'command': ['-I', '-S', '-B', '-c', 'import time; time.sleep(3600)'],
                   'ready_command': ['python3', '-I', '-S', '-c', 'pass'],
                   'user': '65534:65534', 'environment': {}, 'entrypoint': 'python3'}
        key, instance = self.create(task_id, session_id, service, f'container:{anchor}',
                                    deadline, cancelled, lock_fd)
        row = self.store._repo.load(COLLECTION, key)[0]
        state, node = self.state(row, lock_fd), ApplicationNode(service['image'])
        try:
            return [node.probe(state, instance, request, deadline, cancelled) for request in requests]
        finally:
            receipt = self._cleanup_one(row, lock_fd)
            if not receipt['cleanup_confirmed']:
                raise RuntimeError('Probe container cleanup remains unconfirmed.')
            self._publish(key, {'phase': 'cleaned', **receipt})
            current, revision = self.store._repo.load(COLLECTION, key)
            self.store._repo.save(COLLECTION, key, {**current, 'cleanup_confirmed': True}, revision)
