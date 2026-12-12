"""Keep replies moving while the plain terminal waits for another input line."""

from threading import Event, Lock, Thread

from plumb.cli.scrollback import ScrollbackTranscript


class LineChat:
    def __init__(self, controller, ask, out, details):
        self.controller, self.ask, self.out, self.details = controller, ask, out, details
        self.lock, self.stopped = Lock(), Event()
        self.viewed, self.last_error = None, None
        self.context, self.transcript = controller.transcript, ScrollbackTranscript()

    def run(self):
        worker = Thread(target=self._refresh, name='plumb-line-display', daemon=False)
        worker.start()
        try:
            self._read()
        finally:
            self.stopped.set()
            worker.join()
            self._print(flush=True)
        return self.controller.exit_code

    def _read(self):
        while not self.controller.ready_to_exit:
            if self.controller.exiting:
                self.stopped.wait(0.05)
                continue
            try:
                text = self.ask('› ')
                with self.lock:
                    self.controller.submit(text)
            except EOFError:
                with self.lock:
                    self.controller.exit(source='terminal_eof')
            except KeyboardInterrupt:
                with self.lock:
                    self.controller.interrupt()
            except Exception as error:
                with self.lock:
                    self.controller.notice(str(error))

    def _refresh(self):
        while not self.stopped.is_set():
            with self.lock:
                try:
                    self.controller.poll()
                    self.last_error = None
                except Exception as error:
                    if str(error) != self.last_error:
                        self.controller.notice(str(error))
                        self.last_error = str(error)
                self._print()
            self.stopped.wait(0.1)

    def _print(self, *, flush=False):
        self.viewed = self.details(self.controller, self.out, self.viewed)
        if self.context is not self.controller.transcript:
            self.context, self.transcript = self.controller.transcript, ScrollbackTranscript()
        text = self.transcript.render(self.controller.transcript.visible(), expanded=self.controller.expanded,
            flush=flush or not (self.controller.working or self.controller.dialogue.working))
        if text:
            print(text, file=self.out, end='', flush=True)
