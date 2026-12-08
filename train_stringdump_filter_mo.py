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


@app.cell
def _(Path, mo, train):
    import sys as _sys

    from stringdump_filter import run_cli as _run_cli

    if not mo.running_in_notebook() and Path(_sys.argv[0]).resolve() == Path(__file__).resolve():
        _run_cli(
            train,
            'Train and save a string dump filter.',
            ('candidates', 'reference', 'model'),
        )
    return


if __name__ == "__main__":
    app.run()
