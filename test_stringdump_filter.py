import csv
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from stringdump_filter import MODEL_VERSION, filter_dump, review_rows, train


class StringDumpFilterTest(unittest.TestCase):
    def test_review_balances_classes_and_fills_unused_slots(self):
        scored = {f"reject-{i:03}": -i for i in range(1, 251)}
        scored.update({f"keep-{i:03}": i for i in range(250)})
        rows = review_rows(scored, 0)
        self.assertEqual(sum(row[2] == "reject" for row in rows), 100)
        self.assertEqual(sum(row[2] == "keep" for row in rows), 100)
        self.assertEqual(rows[0], ("keep-000", 0, "keep"))

        scored = {name: value for name, value in scored.items() if value < 2}
        rows = review_rows(scored, 0)
        self.assertEqual(len(rows), 200)
        self.assertEqual(sum(row[2] == "keep" for row in rows), 2)

    def test_filter_preserves_exact_known_lines_and_protects_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            model = path / "model.json.gz"
            source = path / "source.txt"
            output = path / "output.txt"
            review = path / "output.txt.review.csv"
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
            with self.assertRaises(FileExistsError):
                filter_dump(model, source, output)
            self.assertFalse(output.exists())
            self.assertEqual(review.read_bytes(), b"existing review")

            review.unlink()
            result = filter_dump(model, source, output)
            self.assertEqual(result["rejected"], 2)
            self.assertEqual(output.read_bytes(), b" Keep \nsecond\n Keep \n")
            with review.open(newline="", encoding="utf-8") as stream:
                self.assertEqual(list(csv.DictReader(stream)), [
                    {"text": "Keep", "score": "0.0", "decision": "reject"},
                ])
            with self.assertRaises(FileExistsError):
                filter_dump(model, source, output)
            self.assertEqual(output.read_bytes(), b" Keep \nsecond\n Keep \n")

    def test_train_rejects_data_with_only_one_class(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            reference = path / "reference.txt"
            reference.write_text("Example text\n", encoding="utf-8")
            model = path / "model.json.gz"
            with self.assertRaisesRegex(ValueError, "Insufficient training data"):
                train(reference, reference, model)
            self.assertFalse(model.exists())


if __name__ == "__main__":
    unittest.main()
