import logging

class ProgressLogHandler(logging.Handler):
    def __init__(self, on_log):
        super().__init__(level=logging.INFO)
        self.on_log = on_log

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record).strip()
        if msg:
            self.on_log(msg)