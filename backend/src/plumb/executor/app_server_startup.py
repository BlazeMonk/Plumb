"""Share the initialization allowance within this Plumb process, not across model turns."""

from threading import Condition
import time


class StartupCancelled(Exception):
    pass


class StartingSlots:
    def __init__(self):
        self._condition = Condition()
        self._active = 0

    def acquire(self, request, capacity):
        started, announced = time.monotonic(), False
        while True:
            if request.is_cancelled and request.is_cancelled():
                raise StartupCancelled()
            with self._condition:
                if self._active < capacity:
                    self._active += 1
                    break
                self._condition.wait(0.05)
            if not announced:
                self._publish(request, 'startup_wait', 'waiting', capacity)
                announced = True
        lease = StartingLease(self)
        try:
            self._publish(request, 'startup_acquired', 'acquired', capacity,
                          wait_s=time.monotonic() - started)
        except BaseException:
            lease.release()
            raise
        return lease

    @staticmethod
    def _publish(request, phase, event, capacity, **fields):
        if request.publish_runtime:
            request.publish_runtime({'phase': phase, 'kind': 'status', 'event': event,
                                     'max_starting': capacity, 'wall': time.time(), **fields})

    def release(self):
        with self._condition:
            self._active -= 1
            self._condition.notify_all()


class StartingLease:
    def __init__(self, slots):
        self.slots = slots

    def release(self):
        if self.slots is not None:
            self.slots.release()
            self.slots = None


# Services in one process share the workspace configuration; changes require a restart.
STARTING_SLOTS = StartingSlots()
