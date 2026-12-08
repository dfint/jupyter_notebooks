import csv
import gzip
import json
import re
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
    keep_file = tmp_path / "exceptions.keep.txt"
    remove_file = tmp_path / "exceptions.remove.txt"
    rows = [("slider only", 0.3, "keep"), (" keep ", 0.1, "keep"), ("remove ", 0.4, "reject")]
    overrides = {" keep ": True, "remove ": False}

    remove_file.write_bytes(b"existing exceptions")
    review.write_bytes(b"existing CSV")
    with pytest.raises(FileExistsError):
        save_filtered(["slider only", " keep "], rows, output, review, manual_overrides=overrides)
    assert remove_file.read_bytes() == b"existing exceptions"
    assert review.read_bytes() == b"existing CSV"
    assert not any(path.exists() for path in (output, keep_file))

    review.unlink()
    paths = save_filtered(["slider only", " keep "], rows, output, review, manual_overrides=overrides)
    assert set(paths) == {output, review, keep_file, remove_file}
    assert keep_file.read_bytes() == b" keep \n"
    assert remove_file.read_bytes() == b"remove \n"


def test_exceptions_use_the_same_files_for_different_dump_names(tmp_path: Path):
    old_keep = tmp_path / "old.txt.keep.txt"
    old_keep.write_bytes(b"old exception\n")
    assert load_exceptions(tmp_path) == {}

    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    keep_file = tmp_path / "exceptions.keep.txt"
    remove_file = tmp_path / "exceptions.remove.txt"
    assert set(save_filtered([], [], first, manual_overrides={"keep": True})) == {first, keep_file, remove_file}
    assert load_exceptions(tmp_path) == {"keep": True}

    assert set(save_filtered([], [], second, manual_overrides={"remove": False})) == {second, keep_file, remove_file}
    assert load_exceptions(tmp_path) == {"remove": False}
    assert first.exists()
    assert not (tmp_path / "second.txt.remove.txt").exists()
    assert old_keep.read_bytes() == b"old exception\n"

    save_filtered([], [], tmp_path / "cleared.txt", manual_overrides={})
    assert load_exceptions(tmp_path) == {}
    assert keep_file.read_bytes() == remove_file.read_bytes() == b""


def test_failed_exception_update_restores_previous_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    output = tmp_path / "filtered.txt"
    keep_file = tmp_path / "exceptions.keep.txt"
    remove_file = tmp_path / "exceptions.remove.txt"
    keep_file.write_bytes(b"old keep\n")
    remove_file.write_bytes(b"old remove\n")
    original_replace = Path.replace

    def fail_remove(self, target):
        if target == remove_file and self.name == remove_file.name:
            raise PermissionError("blocked replace")
        return original_replace(self, target)

    monkeypatch.setattr(Path, "replace", fail_remove)
    with pytest.raises(PermissionError, match="blocked replace"):
        save_filtered([], [], output, manual_overrides={"new keep": True, "new remove": False})

    assert not output.exists()
    assert load_exceptions(tmp_path) == {"old keep": True, "old remove": False}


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
    keep = tmp_path / "exceptions.keep.txt"
    remove = tmp_path / "exceptions.remove.txt"
    review = tmp_path / "filtered.txt.review.csv"
    review.write_bytes(b"existing CSV")

    paths = save_filtered(["kept"], (), output, manual_overrides={"kept": True, "removed": False})

    assert set(paths) == {output, keep, remove}
    assert output.read_bytes() == b"kept\n"
    assert keep.read_bytes() == b"kept\n"
    assert remove.read_bytes() == b"removed\n"
    assert review.read_bytes() == b"existing CSV"


@pytest.mark.parametrize("filename", ["exceptions.keep.txt", "exceptions.remove.txt"])
def test_notebook_save_reports_reserved_exception_filename(tmp_path: Path, filename: str):
    output = tmp_path / filename
    output.write_text("existing exception\n", encoding="utf-8")

    with pytest.raises(ValueError, match=rf"^{re.escape(filename)} stores manual exceptions[.]"):
        save_filtered([], (), output, manual_overrides={})

    assert output.read_text(encoding="utf-8") == "existing exception\n"


def test_save_reports_collision_with_review_csv(tmp_path: Path):
    output = tmp_path / "filtered.txt"
    with pytest.raises(ValueError, match="^Choose a separate filename for the review CSV[.]$"):
        save_filtered([], (), output, output)

    assert not output.exists()
