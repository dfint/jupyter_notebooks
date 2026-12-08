"""Fit a correction to an existing trigram model using saved manual exceptions."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from stringdump_filter import (
    DEFAULT_MODEL_FILENAME,
    SEED,
    TRIGRAM_LOGISTIC_METHOD,
    calibrate,
    encode_model,
    load_exceptions,
    load_model,
    metrics,
    read_lines,
    save_model,
    score,
    split_labeled_lines,
    trigram_features,
)

MANUAL_WEIGHT_SHARE = 0.20


def training_weights(labels, manual):
    """Balance classes and reserve a share of each class's weight for manual labels."""
    weights = np.zeros(len(labels))
    class_weight = len(labels) / 2
    for label in (True, False):
        automatic = (labels == label) & ~manual
        reviewed = (labels == label) & manual
        reviewed_count = int(reviewed.sum())
        share = MANUAL_WEIGHT_SHARE if reviewed_count else 0.0
        weights[automatic] = class_weight * (1 - share) / automatic.sum()
        if reviewed_count:
            weights[reviewed] = class_weight * share / reviewed_count
    return weights


def fine_tune(base_model: dict, candidates_path: Path, manual: dict[str, bool]):
    if base_model["method"] != "trigrams":
        raise ValueError("Use the original trigram model as the base for fine-tuning.")
    if not manual:
        raise ValueError("Save at least one manual exception before fine-tuning.")

    lines = sorted(set(read_lines(candidates_path)))
    reference = set(base_model["reference"])
    labels = np.array([line in reference for line in lines], dtype=bool)
    try:
        splits = split_labeled_lines(lines, labels)
    except ValueError as error:
        raise ValueError(f"Cannot split the original candidate dump: {error}") from error

    automatic = []
    for split_lines, split_labels in splits:
        mask = np.array([line not in manual for line in split_lines])
        remaining = [line for line, use in zip(split_lines, mask, strict=True) if use]
        if len(set(split_labels[mask])) != 2:
            raise ValueError("Both classes must remain in every split after removing manual examples.")
        automatic.append((remaining, split_labels[mask]))
    (train, train_labels), (calibration, calibration_labels), (test, test_labels) = automatic

    manual_lines = sorted(manual)
    manual_labels = np.array([manual[line] for line in manual_lines], dtype=bool)
    combined_labels = np.concatenate((train_labels, manual_labels))
    manual_mask = np.arange(len(combined_labels)) >= len(train)
    sample_weights = training_weights(combined_labels, manual_mask)
    features = trigram_features(train + manual_lines, base_model["weights"], weight_concentration_by_score=True)
    scaler = StandardScaler().fit(features, sample_weight=sample_weights)
    classifier = LogisticRegression(max_iter=1000, random_state=SEED)
    classifier.fit(scaler.transform(features), combined_labels, sample_weight=sample_weights)
    coefficients = classifier.coef_[0] / scaler.scale_
    model = {
        **base_model,
        "method": TRIGRAM_LOGISTIC_METHOD,
        "weight_concentration_by_score": True,
        "coefficients": coefficients.tolist(),
        "intercept": float(classifier.intercept_[0] - scaler.mean_ @ coefficients),
    }

    model["threshold"], _ = calibrate(calibration_labels, score(calibration, model))

    def compare(split_lines, split_labels):
        return {
            "reference_lines": int(split_labels.sum()),
            "outside_reference": int((~split_labels).sum()),
            "base": metrics(split_labels, score(split_lines, base_model), base_model["threshold"]),
            "fine_tuned": metrics(split_labels, score(split_lines, model), model["threshold"]),
        }

    report = {
        "automatic_training_lines": len(train),
        "manual_training_examples": {
            "keep": int(manual_labels.sum()),
            "remove": int((~manual_labels).sum()),
            "weight_share_per_represented_class": MANUAL_WEIGHT_SHARE,
        },
        "calibration": compare(calibration, calibration_labels),
        "held_out": compare(test, test_labels),
        "coefficients": {
            "trigram_score": model["coefficients"][0],
            "strongest_trigram_contribution": model["coefficients"][1],
        },
        "threshold": model["threshold"],
    }
    return model, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path(__file__).with_name(DEFAULT_MODEL_FILENAME))
    parser.add_argument("--candidates", type=Path, required=True, help="Original candidate dump for the base model")
    parser.add_argument(
        "--exceptions-dir", type=Path, default=Path.cwd(),
        help="Directory containing exceptions.keep.txt and exceptions.remove.txt",
    )
    parser.add_argument("--output", type=Path, required=True, help="New model path")
    args = parser.parse_args()

    try:
        model, report = fine_tune(load_model(args.model), args.candidates, load_exceptions(args.exceptions_dir))
        save_model(encode_model(model), args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps({"output": str(args.output), **report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
