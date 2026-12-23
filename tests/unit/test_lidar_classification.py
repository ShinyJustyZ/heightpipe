"""Classification histogram, class selection and chunked point filtering tests."""

import importlib.util

import numpy as np
import pytest

from heightpipe.core.errors import LidarError
from heightpipe.lidar.classification import (
    ClassificationHistogram,
    ClassSelection,
    classification_histogram,
    filter_point_chunk,
    iter_point_chunks,
    iter_selected_points,
    load_selected_points,
    parse_class_selection,
)

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("laspy") is None, reason="laspy not installed"
)


def _cloud():
    xs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    ys = [0.0] * 10
    zs = [10.0 + i for i in range(10)]
    classes = [2, 2, 2, 5, 5, 1, 2, 6, 9, 2]
    return xs, ys, zs, classes


def test_histogram_from_array_counts_names_and_fractions():
    hist = ClassificationHistogram.from_array(np.array([2, 2, 5, 1, 2], dtype=np.uint8))
    assert hist.total == 5
    assert hist.codes() == (1, 2, 5)
    assert hist.count(2) == 3 and hist.count(1) == 1 and hist.count(7) == 0
    assert hist.fraction(2) == pytest.approx(0.6)
    rows = hist.rows()
    assert rows[0] == {"code": 1, "name": "unclassified", "count": 1, "fraction": 0.2}
    assert rows[1]["name"] == "ground"
    payload = hist.to_dict()
    assert payload["total"] == 5 and payload["counts"] == {"1": 1, "2": 3, "5": 1}
    assert ClassificationHistogram.from_array([]).total == 0
    with pytest.raises(LidarError, match="0..255"):
        ClassificationHistogram.from_array(np.array([300]))


def test_classification_histogram_reads_las_chunked(make_las, tmp_path):
    xs, ys, zs, classes = _cloud()
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    hist = classification_histogram(path, chunk_size=3)
    assert hist.total == 10
    assert dict(hist.counts) == {1: 1, 2: 5, 5: 2, 6: 1, 9: 1}
    assert hist.rows()[1]["name"] == "ground"


def test_class_selection_matches_codes_range_and_union():
    codes = np.array([0, 1, 2, 3, 4, 5, 9], dtype=np.uint8)
    ground = ClassSelection.ground()
    assert ground.codes == (2,)
    assert ground.matches(codes).tolist() == [False, False, True, False, False, False, False]
    chosen = ClassSelection.from_codes([5, 2, 5])
    assert chosen.codes == (2, 5)
    assert chosen.matches(codes).tolist() == [False, False, True, False, False, True, False]
    ranged = ClassSelection.from_range(3, 5)
    assert ranged.matches(codes).tolist() == [False, False, False, True, True, True, False]
    union = ClassSelection(codes=(1,), min_code=3, max_code=4)
    assert union.matches(codes).tolist() == [False, True, False, True, True, False, False]
    big = ClassSelection(min_code=4, max_code=255)
    assert big.matches(codes).tolist() == [False, False, False, False, True, True, True]
    assert ClassSelection().matches(codes).tolist() == [False] * 7
    assert ground.describe() == "codes 2"
    assert ranged.describe() == "range 3-5"
    assert ClassSelection().describe() == "(empty)"


def test_class_selection_validation_and_dict_roundtrip():
    with pytest.raises(LidarError, match="0..255"):
        ClassSelection(codes=(256,))
    with pytest.raises(LidarError, match="min_code"):
        ClassSelection(min_code=5, max_code=2)
    with pytest.raises(LidarError, match="min_code"):
        ClassSelection(min_code=True)
    with pytest.raises(LidarError, match="must not be empty"):
        ClassSelection.from_codes([])
    original = ClassSelection(codes=(2, 5), min_code=7, max_code=9)
    restored = ClassSelection.from_dict(original.to_dict())
    assert restored == original


def test_parse_class_selection_accepts_codes_and_ranges():
    assert parse_class_selection("2") == ClassSelection(codes=(2,))
    assert parse_class_selection("5, 2") == ClassSelection(codes=(2, 5))
    assert parse_class_selection("1-3") == ClassSelection(min_code=1, max_code=3)
    for bad in ("", "abc", "1-", "1-2-3", "1,2-3", "2-1"):
        with pytest.raises(LidarError):
            selection = parse_class_selection(bad)
            if selection.min_code is not None and selection.max_code is not None:
                assert selection.min_code <= selection.max_code


def test_load_selected_points_and_chunk_iteration(make_las, tmp_path):
    xs, ys, zs, classes = _cloud()
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    chunks = list(iter_point_chunks(path, chunk_size=4))
    assert [len(chunk) for chunk in chunks] == [4, 4, 2]
    selected = load_selected_points(path, ClassSelection.ground(), chunk_size=4)
    assert selected.x.tolist() == [0.0, 1.0, 2.0, 6.0, 9.0]
    assert selected.z.tolist() == [10.0, 11.0, 12.0, 16.0, 19.0]
    assert selected.classification.tolist() == [2, 2, 2, 2, 2]
    streamed = [
        (chunk.x.tolist(), chunk.classification.tolist())
        for chunk in iter_selected_points(path, ClassSelection.from_codes([5, 6]), chunk_size=3)
    ]
    assert streamed == [([3.0, 4.0], [5, 5]), ([7.0], [6])]
    nothing = load_selected_points(path, ClassSelection.from_range(20, 30))
    assert len(nothing) == 0 and nothing.x.size == 0


def test_filter_point_chunk_returns_empty_and_passthrough():
    from heightpipe.lidar.classification import PointChunk

    chunk = PointChunk(
        x=np.array([0.0, 1.0]),
        y=np.array([0.0, 1.0]),
        z=np.array([5.0, 6.0]),
        classification=np.array([2, 5], dtype=np.uint8),
    )
    same = filter_point_chunk(chunk, ClassSelection.from_codes([2, 5]))
    assert same is chunk
    only = filter_point_chunk(chunk, ClassSelection.ground())
    assert only.x.tolist() == [0.0] and only.classification.tolist() == [2]
    none = filter_point_chunk(chunk, ClassSelection.from_codes([9]))
    assert len(none) == 0 and none.x.shape == (0,)
