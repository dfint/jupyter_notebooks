"""Train and apply classifiers to UTF-8 executable string dumps."""

import csv
import gzip
import json
import math
from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.svm import LinearSVC

SEED = 42
MIN_RECALL = 0.99
REVIEW_LIMIT = 200
MODEL_VERSION = 1
TRIGRAM_LOGISTIC_METHOD = "trigram_logistic"
DEFAULT_MODEL_FILENAME = "stringdump-filter-53.15.json.gz"
LATEST_EXCEPTIONS_FILENAME = ".stringdump-exceptions.json"


def read_lines(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as stream:
        return [line.removesuffix("\n") for line in stream]


def trigrams(line: str) -> Iterator[str]:
    padded = b" " + line.encode("utf-8").strip() + b" "
    for index in range(len(padded) - 2):
        yield padded[index : index + 3].hex()


def trigram_features(lines, weights, *, weight_concentration_by_score=False):
    """Return the trigram score and its strongest contribution or its share."""
    features = []
    for line in lines:
        contributions = [weights.get(trigram, 0) for trigram in trigrams(line)]
        total = sum(contributions)
        if total:
            score = math.sqrt(total / math.log1p(len(line.encode("utf-8"))))
            concentration = max(contributions) / total
            features.append((score, concentration))
        else:
            features.append((0.0, 0.0))
    result = np.asarray(features).reshape(-1, 2)
    if weight_concentration_by_score:
        result[:, 1] *= result[:, 0]
    return result


def trigram_scores(lines, weights):
    return trigram_features(lines, weights)[:, 0]


def vectorizer(vocabulary=None):
    return CountVectorizer(
        analyzer="char", ngram_range=(2, 5), lowercase=False,
        binary=True, min_df=2, vocabulary=vocabulary,
    )


def score(lines, model):
    if model["method"] == "trigrams":
        return trigram_scores(lines, model["weights"])
    if model["method"] == TRIGRAM_LOGISTIC_METHOD:
        features = trigram_features(
            lines, model["weights"],
            weight_concentration_by_score=model.get("weight_concentration_by_score", False),
        )
        return features @ model["coefficients"] + model["intercept"]
    if not lines:
        return np.empty(0)
    features = vectorizer(model["vocabulary"]).transform(lines)
    return features @ np.asarray(model["weights"]) + model["intercept"]


def metrics(labels, scores, threshold):
    kept = scores >= threshold
    return {
        "reference_recall": float(kept[labels].mean()),
        "outside_reference_rejected": float((~kept[~labels]).mean()),
    }


def calibrate(labels, scores):
    positive_scores = np.sort(scores[labels])
    allowed_misses = len(positive_scores) - math.ceil(MIN_RECALL * len(positive_scores))
    threshold = float(positive_scores[allowed_misses])
    return threshold, metrics(labels, scores, threshold)


def split_labeled_lines(lines, labels):
    train, remaining, train_labels, remaining_labels = train_test_split(
        lines, labels, test_size=0.4, stratify=labels, random_state=SEED,
    )
    calibration, test, calibration_labels, test_labels = train_test_split(
        remaining, remaining_labels, test_size=0.5, stratify=remaining_labels, random_state=SEED,
    )
    if any(len(set(part)) != 2 for part in (train_labels, calibration_labels, test_labels)):
        raise ValueError("Both classes must be present in each split.")
    return (train, train_labels), (calibration, calibration_labels), (test, test_labels)


def prepare_training(candidates_path: Path, reference_path: Path):
    candidates = set(read_lines(candidates_path))
    reference = set(read_lines(reference_path))
    lines = sorted(candidates)
    labels = np.array([line in reference for line in lines], dtype=bool)
    counts = {
        "intersection": len(candidates & reference),
        "candidates_only": len(candidates - reference),
        "reference_only": len(reference - candidates),
    }
    try:
        (train_lines, train_labels), (calibration_lines, calibration_labels), (test_lines, test_labels) = (
            split_labeled_lines(lines, labels)
        )
    except ValueError as error:
        raise ValueError(f"Insufficient training data ({counts}): {error}") from error

    counts_by_trigram = Counter(
        trigram
        for line, label in zip(train_lines, train_labels, strict=True) if label
        for trigram in trigrams(line)
    )
    max_count = max(counts_by_trigram.values(), default=1)
    baseline = {
        "method": "trigrams",
        "weights": {key: value / max_count for key, value in counts_by_trigram.items()},
    }
    encoder = vectorizer()
    features = encoder.fit_transform(train_lines)
    calibration_features = encoder.transform(calibration_lines)

    models = [baseline]
    calibration_scores = [score(calibration_lines, baseline)]
    for name, classifier in (
        ("logistic_regression", LogisticRegression(max_iter=1000, random_state=SEED)),
        ("linear_svm", LinearSVC(random_state=SEED)),
    ):
        classifier.fit(features, train_labels)
        models.append({
            "method": name,
            "weights": classifier.coef_[0].tolist(),
            "intercept": float(classifier.intercept_[0]),
            "vocabulary": encoder.vocabulary_,
        })
        calibration_scores.append(classifier.decision_function(calibration_features))

    report = {"counts": counts, "calibration": {}}
    for model, scores in zip(models, calibration_scores, strict=True):
        threshold, results = calibrate(calibration_labels, scores)
        model["threshold"] = threshold
        report["calibration"][model["method"]] = {"threshold": threshold, **results}
    best = max(
        models,
        key=lambda model: (
            report["calibration"][model["method"]]["outside_reference_rejected"],
            report["calibration"][model["method"]]["reference_recall"],
        ),
    )
    test_scores = score(test_lines, best)
    report["selected"] = best["method"]
    report["test"] = metrics(test_labels, test_scores, best["threshold"])
    test_rejected = [
        (line, float(value), bool(label))
        for line, value, label in zip(test_lines, test_scores, test_labels, strict=True)
        if value < best["threshold"]
    ]
    report["test_rejected_examples"] = {
        "closest": sorted(test_rejected, key=lambda row: (-row[1], row[0]))[:10],
        "lowest_scoring": sorted(test_rejected, key=lambda row: (row[1], row[0]))[:10],
        "in_reference": [row for row in test_rejected if row[2]][:20],
    }

    artifact = {"version": MODEL_VERSION, "reference": sorted(reference), **best}
    return encode_model(artifact), report


def encode_model(model: dict) -> bytes:
    return gzip.compress(json.dumps(model, sort_keys=True).encode(), mtime=0)


def save_model(compressed: bytes, model_path: Path, *, replace: bool = False):
    if not replace:
        with model_path.open("xb") as stream:
            stream.write(compressed)
        return

    with TemporaryDirectory(dir=model_path.parent) as folder:
        temporary_model = Path(folder) / "model"
        temporary_model.write_bytes(compressed)
        temporary_model.replace(model_path)


def train(candidates_path: Path, reference_path: Path, model_path: Path):
    model, report = prepare_training(candidates_path, reference_path)
    save_model(model, model_path)
    return report


def review_rows(scored, threshold):
    rejected = sorted(
        ((line, value, "reject") for line, value in scored.items() if value < threshold),
        key=lambda row: (-row[1], row[0]),
    )
    accepted = sorted(
        ((line, value, "keep") for line, value in scored.items() if value >= threshold),
        key=lambda row: (row[1], row[0]),
    )
    half = REVIEW_LIMIT // 2
    rejected_count = min(len(rejected), max(half, REVIEW_LIMIT - len(accepted)))
    accepted_count = REVIEW_LIMIT - rejected_count
    rows = rejected[:rejected_count] + accepted[:accepted_count]
    return sorted(rows, key=lambda row: (abs(row[1] - threshold), row[0]))


@dataclass
class PreparedFilter:
    lines: list[str]
    rejected: set[str]
    review: list[tuple[str, float, str]]
    extra_review: list[tuple[str, float, str]] = field(default_factory=list)


def load_model(model_path: Path):
    with gzip.open(model_path, "rt", encoding="utf-8") as stream:
        model = json.load(stream)
    if model["version"] != MODEL_VERSION:
        raise ValueError(f"Unsupported model version: {model['version']}")
    return model


def prepare_filter(model_path: Path, input_path: Path, *, saved_exceptions=()):
    model = load_model(model_path)
    reference = set(model["reference"])
    lines = read_lines(input_path)
    unknown = sorted(set(lines) - reference)
    scored = dict(zip(unknown, map(float, score(unknown, model)), strict=True))
    threshold = model["threshold"]
    rejected = {line for line, value in scored.items() if value < threshold}
    review = review_rows(scored, threshold)
    reviewed = {line for line, _, _ in review}
    extra_review = [
        (line, scored[line], "reject" if line in rejected else "keep")
        for line in saved_exceptions
        if line in scored and line not in reviewed
    ]
    return PreparedFilter(lines, rejected, review, extra_review)


def review_window(ranked, cutoff: int, exceptions: dict[str, bool]):
    """Fill each side of the cutoff with up to eight non-exception rows."""
    above = []
    below = []
    for rank, row in enumerate(ranked, 1):
        if row[0] not in exceptions:
            side = above if rank <= cutoff else below
            side.append((rank, row))
    return above[-8:] + below[:8]


def finalize_filter(
    prepared: PreparedFilter,
    overrides: dict[str, bool] | None = None,
    *,
    manual_overrides: dict[str, bool] | None = None,
):
    """Apply slider decisions and exact manual matches to every occurrence."""
    overrides = overrides or {}
    decisions = {
        line: overrides[line]
        for line, _, _ in (*prepared.review, *prepared.extra_review)
        if line in overrides
    }
    decisions.update(manual_overrides or {})
    rejected = prepared.rejected.copy()
    rejected.difference_update(line for line, keep in decisions.items() if keep)
    rejected.update(line for line, keep in decisions.items() if not keep)
    rows = [
        (line, score, "reject" if line in rejected else "keep")
        for line, score, _ in prepared.review
    ]

    kept = [line for line in prepared.lines if line not in rejected]
    report = {
        "input": len(prepared.lines),
        "kept": len(kept),
        "rejected": len(prepared.lines) - len(kept),
        "review": len(rows),
    }
    return kept, rows, report


def _exception_paths(output_path: Path) -> tuple[Path, Path]:
    return (
        output_path.with_name(f"{output_path.name}.keep.txt"),
        output_path.with_name(f"{output_path.name}.remove.txt"),
    )


def load_exceptions(directory: Path) -> dict[str, bool]:
    """Read the last saved exception pair, with a fallback for older exports."""
    marker = directory / LATEST_EXCEPTIONS_FILENAME
    try:
        output_name = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pairs = []
        for keep_path in directory.glob("*.keep.txt"):
            name = keep_path.name.removesuffix(".keep.txt")
            if not name or name in (".", ".."):
                continue
            output = directory / name
            _, remove_path = _exception_paths(output)
            if keep_path.is_file() and remove_path.is_file():
                modified = max(keep_path.stat().st_mtime_ns, remove_path.stat().st_mtime_ns)
                pairs.append((modified, output.name))
        if not pairs:
            return {}
        _, output_name = max(pairs)

    if not isinstance(output_name, str) or output_name in ("", "..") or Path(output_name).name != output_name:
        raise ValueError(f"Invalid output filename in {marker.name}.")

    keep_path, remove_path = _exception_paths(directory / output_name)
    kept = set(read_lines(keep_path))
    removed = set(read_lines(remove_path))
    if conflict := kept & removed:
        raise ValueError(f"String {min(conflict)!r} appears in both {keep_path.name} and {remove_path.name}.")
    return dict.fromkeys(kept, True) | dict.fromkeys(removed, False)


def save_filtered(
    kept, rows, output_path: Path, review_path: Path | None = None, *, manual_overrides: dict[str, bool] | None = None,
) -> tuple[Path, ...]:
    dumps = {output_path: kept}
    marker = None
    if manual_overrides is not None:
        keep_path, remove_path = _exception_paths(output_path)
        dumps[keep_path] = sorted(line for line, keep in manual_overrides.items() if keep)
        dumps[remove_path] = sorted(line for line, keep in manual_overrides.items() if not keep)
        marker = output_path.parent / LATEST_EXCEPTIONS_FILENAME

    if review_path in dumps or (marker is not None and marker in (*dumps, review_path)):
        raise ValueError("Use different filenames for the dump, review CSV, and exception files.")

    paths = list(dumps)
    if review_path is not None:
        paths.append(review_path)

    created = []
    try:
        with ExitStack() as stack:
            files = {}
            for path in paths:
                files[path] = stack.enter_context(path.open("x", encoding="utf-8", newline=""))
                created.append(path)

            for path, lines in dumps.items():
                files[path].writelines(f"{line}\n" for line in lines)
            if review_path is not None:
                writer = csv.writer(files[review_path])
                writer.writerow(("text", "score", "decision"))
                writer.writerows(rows)
        if marker is not None:
            with TemporaryDirectory(dir=marker.parent) as folder:
                temporary_marker = Path(folder) / marker.name
                temporary_marker.write_text(json.dumps(output_path.name) + "\n", encoding="utf-8")
                temporary_marker.replace(marker)
    except (OSError, ValueError):
        for path in created:
            path.unlink()
        raise

    return tuple(created)


def filter_dump(model_path: Path, input_path: Path, output_path: Path):
    kept, rows, report = finalize_filter(prepare_filter(model_path, input_path))
    review_path = output_path.with_name(f"{output_path.name}.review.csv")
    save_filtered(kept, rows, output_path, review_path)
    return {**report, "review_path": str(review_path)}


def run_cli(operation, description, path_arguments, *, defaults=None):
    """Parse the notebook's direct script arguments and print its report."""
    import argparse

    parser = argparse.ArgumentParser(description=description)
    defaults = defaults or {}
    for name in path_arguments:
        parser.add_argument(f"--{name}", required=name not in defaults, type=Path, default=defaults.get(name))
    args = parser.parse_args()
    try:
        report = operation(*(getattr(args, name) for name in path_arguments))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


def output_file(filename: str) -> Path:
    name = Path(filename)
    if not filename.strip() or name.name in ("", "..") or name.name != filename:
        raise ValueError("Enter a filename for the current folder.")
    return Path.cwd() / name


def run_with_uploads(operation, uploads, *first_args):
    """Run an operation with the uploaded files as its trailing path arguments."""
    with TemporaryDirectory() as folder:
        paths = []
        for index, (files, label) in enumerate(uploads):
            if len(files) != 1:
                raise ValueError(f"Choose one {label} file.")
            path = Path(folder) / str(index)
            path.write_bytes(files[0].contents)
            paths.append(path)
        return operation(*first_args, *paths)
