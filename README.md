# Dwarf Fortress string dump filter

Train and run the filter with two marimo notebooks. Each also has a CLI. The repository includes the selected model trained on Windows 53.15, so filtering can start immediately.

## Set up the environment

Run `uv sync --locked` from this repository to install the locked dependencies in the project's `.venv`. Both notebooks use this environment. In the browser UI, files are saved in the directory from which marimo was launched.

To reuse an existing Python 3.14 virtual environment, activate it and run `uv sync --active --locked --inexact`. Then use `python <notebook>.py` for the CLI or `marimo run <notebook>.py` for the browser UI.

Run the test suite with `uv run --locked pytest`.

## Filter a dump

From this repository:

```sh
uv run --locked filter_stringdump_mo.py \
  --input /path/to/candidates.txt \
  --output /path/to/filtered.txt
```

For the browser UI, run `uv run --locked marimo run filter_stringdump_mo.py`. The notebook loads `stringdump-filter-53.15.json.gz` from the notebook directory. Upload the dump and click **Filter dump**. The review table ranks borderline strings by model score. Move the slider to keep more or fewer of the top-ranked strings. The table shows up to eight non-exception rows on each side of the boundary. Select rows in the table and click **Always keep selected** or **Always remove selected**. Both lists of exceptions update immediately. The next run loads the last successfully saved pair of exception files from the working directory. Before the first save with this version, it uses the newest complete pair already there. Exceptions only appear in their own lists. Select rows in either list and click **Undo selected** to return them to the regular ranking when they are review candidates in the current dump. These choices apply to every occurrence of each reviewed string. Enter a filename for the filtered dump, then click **Save files**. The CLI uses the same default model and accepts `--model` to override it.

The filter keeps exact reference matches and scores the remaining distinct strings. Output retains spaces and duplicates. The CLI also saves `filtered.txt.review.csv` with up to 200 unique candidates closest to the threshold. The notebook saves explicit exceptions separately as `filtered.txt.keep.txt` and `filtered.txt.remove.txt`. These UTF-8 files contain one unique string per line with its original whitespace. Use fresh output paths on each run.

## Reproduce the 53.15 model

Use the original Windows x86-64 53.15 executable. The extractor checkout used here was `dfint64_patch` at `6ebb37b`. Run this from that repository after installing its dependencies:

```sh
poetry run extract 'file_name=/path/to/Dwarf Fortress.exe' out_file=/tmp/candidates-53.15.txt
```

Then from the notebooks repository:

```sh
uv run --locked train_stringdump_filter_mo.py \
  --candidates /tmp/candidates-53.15.txt \
  --reference /path/to/stringdumps/stringdump_steam_53_15.txt \
  --model /tmp/stringdump-filter-53.15.json.gz
```

To train in the browser, run `uv run --locked marimo run train_stringdump_filter_mo.py` and upload the candidate and reference dumps. Click **Train model** to see the report. In the second form, enter a model filename and click **Save model**. From the notebook directory, use the default filename and enable **Replace an existing model** to make the new model available to the filter. The saved gzip-compressed JSON contains the learned parameters, threshold, and exact reference strings. Filtering loads it without retraining.

## Fine-tune with manual exceptions

Run the script on the same original candidate dump used to train the trigram model. It uses the reference strings stored in that model and loads the last saved pair of exception files from the current directory. Pass `--exceptions-dir` to read the pair from another directory.

```sh
uv run --locked fine_tune_stringdump_filter.py \
  --candidates /tmp/candidates-53.15.txt \
  --output /tmp/stringdump-filter-fine-tuned.json.gz
```

The correction uses the original trigram score and the strongest trigram's contribution to that score. Its share is multiplied by the score so weak matches cannot receive a large penalty merely because they are concentrated in one trigram. Manual labels replace any original label for the same string and receive 20% of the fitting weight in each class they represent. The script removes those strings from calibration and testing, selects a threshold with at least 99% reference recall on calibration, and prints metrics for both models. A separate held-out result is meaningful when using the original candidate dump.

Pass `--model /tmp/stringdump-filter-fine-tuned.json.gz` to the filtering CLI to try the result. The script saves to a new path and rejects existing output files.

## Results on Windows 53.15

The Python extractor produced 46,800 lines, including 46,685 distinct candidates. Of those, 46,577 matched the reference and 108 were outside it. Every line in the reference at `stringdumps` commit `f0d30bc` was covered.

| Method | Reference recall on calibration | Rejected outside reference on calibration |
| --- | ---: | ---: |
| Trigram frequencies | 99.00% | 95.24% |
| Logistic regression | 99.00% | 95.24% |
| Linear SVM | 99.00% | 95.24% |

The calibration results tied, so the simpler trigram method was selected. On the held-out split, the model alone retained 98.64% of the reference strings and rejected all 22 candidates outside the reference. The saved reference rule keeps the known strings during filtering.

On the complete 53.15 candidate file, filtering retained 46,652 lines and removed 148. The review CSV covered all 108 distinct candidates outside the reference, with 106 rejected and two retained. The rejected examples include Lua library labels and format strings such as `Lua 5.4` and `%Y-%m-%d-%H-%M-%S`, so the measured rejection rate is relative to the reference. Short known strings such as `BOW` and `elk` also scored below the threshold in the held-out split. Check the review list when processing a new version.
