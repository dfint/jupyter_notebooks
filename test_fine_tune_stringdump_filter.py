from pathlib import Path

import numpy as np

from fine_tune_stringdump_filter import fine_tune
from stringdump_filter import (
    MODEL_VERSION,
    TRIGRAM_LOGISTIC_METHOD,
    encode_model,
    load_model,
    prepare_filter,
    save_model,
    score,
    split_labeled_lines,
    trigrams,
)


def test_fine_tuned_model_can_filter_and_manual_examples_stay_out_of_evaluation(tmp_path: Path):
    reference = [f"ordinary text example {i}" for i in range(50)]
    candidates = sorted(reference + [f"#{i}>" for i in range(50)])
    candidate_path = tmp_path / "candidates.txt"
    candidate_path.write_text("\n".join(candidates) + "\n", encoding="utf-8")
    labels = np.array([line in reference for line in candidates])
    _, (calibration, calibration_labels), (test, test_labels) = split_labeled_lines(candidates, labels)

    base = {
        "version": MODEL_VERSION,
        "method": "trigrams",
        "reference": reference,
        "weights": dict.fromkeys(trigrams("ordinary text example"), 0.1),
        "threshold": 0.2,
    }
    manual = {
        next(line for line, label in zip(test, test_labels, strict=True) if label): False,
        next(line for line, label in zip(calibration, calibration_labels, strict=True) if not label): True,
    }
    model, report = fine_tune(base, candidate_path, manual)

    assert report["manual_training_examples"]["keep"] == 1
    assert report["manual_training_examples"]["remove"] == 1
    assert report["calibration"]["outside_reference"] == int((~calibration_labels).sum()) - 1
    assert report["held_out"]["reference_lines"] == int(test_labels.sum()) - 1
    assert base["method"] == "trigrams"
    assert model["method"] == TRIGRAM_LOGISTIC_METHOD
    assert model["weight_concentration_by_score"] is True
    assert model["reference"] == reference
    assert model["weights"] == base["weights"]

    output = tmp_path / "fine-tuned.json.gz"
    save_model(encode_model(model), output)
    assert load_model(output) == model
    assert prepare_filter(output, candidate_path).lines == candidates


def test_weighted_concentration_has_no_discontinuity_at_zero_evidence():
    model = {
        "method": TRIGRAM_LOGISTIC_METHOD,
        "weights": {"616263": 0.01},
        "coefficients": [2.0, -1.0],
        "intercept": 0.0,
    }
    lines = ["abc", "&4u"]
    original = score(lines, model)
    assert original[0] < original[1]

    model["weight_concentration_by_score"] = True
    corrected = score(lines, model)
    assert corrected[0] > corrected[1]
    assert corrected[1] == original[1] == 0
