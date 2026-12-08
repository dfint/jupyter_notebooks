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

    from stringdump_filter import filter_dump

    return Path, filter_dump, mo


@app.cell
def _(mo):
    form = mo.md(
        """
        # Filter a string dump

        Model: {model}

        Input dump: {input}

        Save filtered dump to: {output}
        """
    ).batch(
        model=mo.ui.text(value="stringdump-filter-53.15.json.gz", full_width=True),
        input=mo.ui.text(full_width=True),
        output=mo.ui.text(full_width=True),
    ).form(submit_button_label="Filter and write files")
    form
    return (form,)


@app.cell
def _(form):
    request = form.value
    return (request,)


@app.cell
def _(Path, filter_dump, mo, request):
    if request is not None:
        try:
            report = filter_dump(
                Path(request["model"]),
                Path(request["input"]),
                Path(request["output"]),
            )
            mo.output.replace(mo.json(report))
        except (OSError, ValueError) as error:
            mo.output.replace(mo.callout(str(error), kind="danger"))
    return


@app.cell
def _(Path, filter_dump, mo):
    import sys as _sys

    from stringdump_filter import run_cli as _run_cli

    if not mo.running_in_notebook() and Path(_sys.argv[0]).resolve() == Path(__file__).resolve():
        _run_cli(
            filter_dump,
            'Filter an executable string dump.',
            ('model', 'input', 'output'),
        )
    return


if __name__ == "__main__":
    app.run()
