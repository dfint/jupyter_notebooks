import csv
import gzip
import json
import os
from pathlib import Path

import pytest

from stringdump_filter import (
    MODEL_VERSION,
    PreparedFilter,
    filter_dump,
    finalize_filter,
    load_exceptions,
    prepare_filter,
    review_rows,
    review_window,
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


def test_load_exceptions_tracks_latest_save_without_restoring_undone_rows(tmp_path: Path):
    assert load_exceptions(tmp_path) == {}

    old_keep = tmp_path / "old.txt.keep.txt"
    old_remove = tmp_path / "old.txt.remove.txt"
    old_keep.write_bytes(b" keep \n")
    old_remove.write_bytes(b"remove \n")
    older_keep = tmp_path / "older.txt.keep.txt"
    older_remove = tmp_path / "older.txt.remove.txt"
    older_keep.write_bytes(b"obsolete\n")
    older_remove.write_bytes(b"")
    for path in (older_keep, older_remove):
        os.utime(path, (1, 1))
    assert load_exceptions(tmp_path) == {" keep ": True, "remove ": False}

    save_filtered([], [], tmp_path / "new.txt", tmp_path / "review.csv", manual_overrides={"remove ": False})
    for path in (old_keep, old_remove):
        os.utime(path, (2_000_000_000, 2_000_000_000))
    assert load_exceptions(tmp_path) == {"remove ": False}

    with pytest.raises(FileExistsError):
        save_filtered([], [], tmp_path / "failed.txt", tmp_path / "review.csv", manual_overrides={"failed": True})
    assert load_exceptions(tmp_path) == {"remove ": False}
    assert not (tmp_path / "failed.txt.keep.txt").exists()

    save_filtered([], [], tmp_path / "cleared.txt", tmp_path / "cleared.csv", manual_overrides={})
    assert load_exceptions(tmp_path) == {}


def test_saved_exceptions_apply_outside_review_and_can_rejoin_ranking(tmp_path: Path):
    model = tmp_path / "model.json.gz"
    with gzip.open(model, "wt", encoding="utf-8") as stream:
        json.dump({
            "version": MODEL_VERSION,
            "method": "trigrams",
            "reference": ["known"],
            "weights": {},
            "threshold": 0.5,
        }, stream)
    source = tmp_path / "source.txt"
    source.write_text("known\n" + "".join(f"candidate-{i:03}\n" for i in range(210)) + "zzz\nzzz\n")
    manual = {"zzz": True, "known": False, "absent": True}
    prepared = prepare_filter(model, source, saved_exceptions=manual)

    assert len(prepared.review) == 200
    assert prepared.extra_review == [("zzz", 0.0, "reject")]
    kept, _, _ = finalize_filter(prepared, manual_overrides=manual)
    assert kept == ["zzz", "zzz"]

    ranked = sorted((*prepared.review, *prepared.extra_review))
    assert "zzz" not in [row[0] for _, row in review_window(ranked, len(ranked), manual)]
    del manual["zzz"]
    assert review_window(ranked, len(ranked), manual)[-1] == (len(ranked), ("zzz", 0.0, "reject"))


def test_review_window_refills_both_sides_when_exceptions_are_hidden():
    ranked = [(f"line-{rank}", float(30 - rank), "keep") for rank in range(1, 31)]
    exceptions = {"line-12": True, "line-14": False, "line-16": True}
    window = review_window(ranked, 15, exceptions)
    assert [rank for rank, _ in window] == [6, 7, 8, 9, 10, 11, 13, 15, 17, 18, 19, 20, 21, 22, 23, 24]

    del exceptions["line-14"]
    assert [rank for rank, _ in review_window(ranked, 15, exceptions)][:8] == [7, 8, 9, 10, 11, 13, 14, 15]


def test_save_filtered_dump_without_review_csv(tmp_path: Path):
    output = tmp_path / "filtered.txt"
    keep = tmp_path / "filtered.txt.keep.txt"
    remove = tmp_path / "filtered.txt.remove.txt"
    review = tmp_path / "filtered.txt.review.csv"
    review.write_bytes(b"existing CSV")

    paths = save_filtered(["kept"], (), output, manual_overrides={"kept": True, "removed": False})

    assert set(paths) == {output, keep, remove}
    assert output.read_bytes() == b"kept\n"
    assert keep.read_bytes() == b"kept\n"
    assert remove.read_bytes() == b"removed\n"
    assert review.read_bytes() == b"existing CSV"
