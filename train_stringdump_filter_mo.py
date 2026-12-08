# /// script
# requires-python = ">=3.14,<3.15"
# dependencies = ["marimo==0.23.3", "scikit-learn==1.8.0"]
# ///

import marimo

__generated_with = "0.23.3"
app = marimo.App()


@app.cell
def _():
    from pathlib import Path

    import marimo as mo

    from stringdump_filter import train

    return Path, mo, train


@app.cell
def _(mo):
    form = mo.md(
        """
        # Train the string dump filter

        Candidates: {candidates}

        Reference: {reference}

        Save model to: {model}
        """
    ).batch(
        candidates=mo.ui.text(full_width=True),
        reference=mo.ui.text(full_width=True),
        model=mo.ui.text(value="stringdump-filter-53.15.json.gz", full_width=True),
    ).form(submit_button_label="Train and save model")
    form
    return (form,)


@app.cell
def _(form):
    request = form.value
    return (request,)


@app.cell
def _(Path, mo, request, train):
    if request is not None:
        try:
            report = train(
                Path(request["candidates"]),
                Path(request["reference"]),
                Path(request["model"]),
            )
            mo.output.replace(mo.json(report))
        except (OSError, ValueError) as error:
            mo.output.replace(mo.callout(str(error), kind="danger"))
    return


def main():
    import argparse
    import json
    import sys
    from pathlib import Path

    from stringdump_filter import train

    if len(sys.argv) == 1:
        app.run()
        return
    parser = argparse.ArgumentParser(description="Train and save a string dump filter.")
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = train(args.candidates, args.reference, args.model)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
