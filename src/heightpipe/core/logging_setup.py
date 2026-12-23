"""Configure the 'heightpipe' logger hierarchy with console and optional GUI sink output."""

from __future__ import annotations

import logging
from collections.abc import Callable

LOGGER_NAME = "heightpipe"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
DATE_FORMAT = "%H:%M:%S"


class SinkHandler(logging.Handler):
    """Logging handler forwarding formatted records to a callback (e.g. GUI log pane)."""

    def __init__(self, sink: Callable[[str], None], level: int = logging.INFO) -> None:
        super().__init__(level=level)
        self._sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        """Format the record and pass it to the sink, swallowing sink failures."""
        try:
            self._sink(self.format(record))
        except Exception:  # logging must never crash the caller
            self.handleError(record)


def _make_handlers(
    stream: bool, sink: Callable[[str], None] | None, level: int
) -> list[logging.Handler]:
    handlers: list[logging.Handler] = []
    if stream:
        console = logging.StreamHandler()
        console.setLevel(level)
        console.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
        handlers.append(console)
    if sink is not None:
        sink_handler = SinkHandler(sink, level=level)
        sink_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s: %(message)s", DATE_FORMAT)
        )
        handlers.append(sink_handler)
    return handlers


def configure_logging(
    level: int | str = logging.INFO,
    *,
    stream: bool = True,
    sink: Callable[[str], None] | None = None,
) -> logging.Logger:
    """(Re)configure the 'heightpipe' logger; owned handlers are replaced on each call."""
    log_level = logging.getLevelName(level) if isinstance(level, str) else level
    if not isinstance(log_level, int):
        raise ValueError(f"unknown log level: {level!r}")
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        if getattr(handler, "_heightpipe_owned", False):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(log_level)
    logger.propagate = False
    for handler in _make_handlers(stream, sink, log_level):
        handler._heightpipe_owned = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    return logger
