import csv
import gzip
import json
from pathlib import Path

import pytest

from stringdump_filter import (
    MODEL_VERSION,
    PreparedFilter,
    filter_dump,
    finalize_filter,
    review_rows,
    save_filtered,
    train,
)


def test_review_balances_classes_and_fills_unused_slots():
    scored = {f"reject-{i:03}": -i for i in range(1, 251)}
    scored.update({f"keep-{i:03}": i for i in range(250)})
    rows = review_rows(scored, 0)
    assert sum(row[2] == "reject" for row in rows) == 100
    assert sum(row[2] == "keep" for row in rows) == 100
    assert rows[0] == ("keep-000", 0, "keep")

    scored = {name: value for name, value in scored.items() if value < 2}
    rows = review_rows(scored, 0)
    assert len(rows) == 200
    assert sum(row[2] == "keep" for row in rows) == 2


def test_filter_preserves_exact_known_lines_and_protects_outputs(tmp_path: Path):
    model = tmp_path / "model.json.gz"
    source = tmp_path / "source.txt"
    output = tmp_path / "output.txt"
    review = tmp_path / "output.txt.review.csv"
    with gzip.open(model, "wt", encoding="utf-8") as stream:
        json.dump({
            "version": MODEL_VERSION,
            "method": "trigrams",
            "reference": [" Keep ", "second"],
            "weights": {},
            "threshold": 0.5,
        }, stream)
    source.write_bytes(b" Keep \r\nsecond\r\n Keep \r\nKeep\r\nKeep")
    review.write_bytes(b"existing review")
    with pytest.raises(FileExistsError):
        filter_dump(model, source, output)
    assert not output.exists()
    assert review.read_bytes() == b"existing review"

    review.unlink()
    result = filter_dump(model, source, output)
    assert result["rejected"] == 2
    assert output.read_bytes() == b" Keep \nsecond\n Keep \n"
    with review.open(newline="", encoding="utf-8") as stream:
        assert list(csv.DictReader(stream)) == [
            {"text": "Keep", "score": "0.0", "decision": "reject"},
        ]
    with pytest.raises(FileExistsError):
        filter_dump(model, source, output)
    assert output.read_bytes() == b" Keep \nsecond\n Keep \n"


def test_train_rejects_data_with_only_one_class(tmp_path: Path):
    reference = tmp_path / "reference.txt"
    reference.write_text("Example text\n", encoding="utf-8")
    model = tmp_path / "model.json.gz"
    with pytest.raises(ValueError, match="Insufficient training data"):
        train(reference, reference, model)
    assert not model.exists()


def test_finalize_filter_applies_review_decisions_to_all_occurrences():
    prepared = PreparedFilter(
        lines=["known", "short", "keep by default", "short", "unchanged"],
        rejected={"short", "unchanged"},
        review=[("short", 0.2, "reject"), ("keep by default", 0.3, "keep")],
    )

    kept, rows, report = finalize_filter(
        prepared, {"short": True, "keep by default": False, "known": False, "unchanged": True},
    )

    assert kept == ["known", "short", "short"]
    assert rows == [("short", 0.2, "keep"), ("keep by default", 0.3, "reject")]
    assert report == {"input": 5, "kept": 3, "rejected": 2, "review": 2}

    default_kept, default_rows, _ = finalize_filter(prepared)
    assert default_kept == ["known", "keep by default"]
    assert default_rows == prepared.review


def test_save_filtered_exports_only_manual_exceptions_and_preserves_whitespace(tmp_path: Path):
    output = tmp_path / "filtered.txt"
    review = tmp_path / "review.csv"
    keep_file = tmp_path / "filtered.txt.keep.txt"
    remove_file = tmp_path / "filtered.txt.remove.txt"
    rows = [("slider only", 0.3, "keep"), (" keep ", 0.1, "keep"), ("remove ", 0.4, "reject")]
    overrides = {" keep ": True, "remove ": False}

    remove_file.write_bytes(b"existing exceptions")
    with pytest.raises(FileExistsError):
        save_filtered(["slider only", " keep "], rows, output, review, manual_overrides=overrides)
    assert remove_file.read_bytes() == b"existing exceptions"
    assert not any(path.exists() for path in (output, review, keep_file))

    remove_file.unlink()
    paths = save_filtered(["slider only", " keep "], rows, output, review, manual_overrides=overrides)
    assert set(paths) == {output, review, keep_file, remove_file}
    assert keep_file.read_bytes() == b" keep \n"
    assert remove_file.read_bytes() == b"remove \n"
