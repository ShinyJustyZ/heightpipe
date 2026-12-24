"""Tests for output path helpers, logging setup and CLI stub behavior."""

import logging
from pathlib import Path

import pytest

from heightpipe import cli
from heightpipe.core import paths
from heightpipe.core.logging_setup import configure_logging


def test_tile_path_layout():
    root = "out"
    assert paths.dataset_dir(root, "Malta") == Path("out") / "Malta"
    assert paths.bounds_path(paths.dataset_dir(root, "Malta")) == Path("out/Malta/bounds.txt")
    assert paths.tile_path("out/Malta", 16, 34567, 21456, "png") == Path(
        "out/Malta/16/34567/21456.png"
    )
    assert paths.tile_path("out/Malta", 16, 1, 2, ".qet1") == Path("out/Malta/16/1/2.qet1")
    assert paths.zoom_dir("out/Malta", 16) == Path("out/Malta/16")
    assert paths.dataset_json_path("work") == Path("work/dataset.json")


def test_paths_reject_bad_names_and_indices():
    with pytest.raises(ValueError):
        paths.dataset_dir("out", "")
    with pytest.raises(ValueError):
        paths.dataset_dir("out", "a/b")
    with pytest.raises(ValueError):
        paths.dataset_dir("out", "..")
    with pytest.raises(ValueError):
        paths.tile_path("out/Malta", 16, -1, 0, "png")
    with pytest.raises(ValueError):
        paths.zoom_dir("out/Malta", -1)
    assert paths.validate_dataset_name("MyTerrain") == "MyTerrain"
    for bad in ("", " bad", "a:b", "a?b", "."):
        with pytest.raises(ValueError):
            paths.validate_dataset_name(bad)


def test_configure_logging_with_sink_and_reconfigure():
    messages: list[str] = []
    logger = configure_logging(level="DEBUG", stream=False, sink=messages.append)
    logging.getLogger("heightpipe.test").info("hello %s", "sink")
    assert any("hello sink" in line for line in messages)
    assert any(
        line.startswith(tuple("0123456789")) and " INFO: hello sink" in line for line in messages
    )
    assert logger.level == logging.DEBUG
    assert logger.propagate is False
    owned_before = [h for h in logger.handlers if getattr(h, "_heightpipe_owned", False)]
    assert owned_before
    configure_logging(level=logging.WARNING, stream=False)
    assert all(h not in logger.handlers for h in owned_before)
    assert not any(getattr(h, "_heightpipe_owned", False) for h in logger.handlers)


def test_configure_logging_sink_failure_is_swallowed():
    def bad_sink(_message: str) -> None:
        raise RuntimeError("gui closed")

    logger = configure_logging(level="INFO", stream=False, sink=bad_sink)
    logging.getLogger("heightpipe.test").info("still alive")
    assert logger.handlers


def test_sink_failure_does_not_raise_when_raise_exceptions_false():
    from heightpipe.core.logging_setup import SinkHandler

    handler = SinkHandler(lambda _m: (_ for _ in ()).throw(RuntimeError("boom")))
    record = logging.LogRecord("heightpipe", logging.INFO, __file__, 1, "msg", (), None)
    handler.handle(record)


def test_cli_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "inspect" in out
    assert "prepare" in out


def test_cli_help_lists_all_subcommands(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    for name in ("inspect", "prepare", "tile", "run", "verify"):
        assert name in out


def test_cli_no_command_prints_help(capsys):
    assert cli.main([]) == 0
    assert "usage:" in capsys.readouterr().out.lower()


def test_cli_inspect_requires_source(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["inspect"])
    assert excinfo.value.code == 2
    assert "required" in capsys.readouterr().err
