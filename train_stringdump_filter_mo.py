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

        Output folder: {output_folder}

        Model filename: {output_name}
        """
    ).batch(
        candidates=mo.ui.file_browser(multiple=False),
        reference=mo.ui.file_browser(multiple=False),
        output_folder=mo.ui.file_browser(selection_mode="directory", multiple=False),
        output_name=mo.ui.text(value="stringdump-filter-53.15.json.gz", full_width=True),
    ).form(submit_button_label="Train and save model")
    form
    return (form,)


@app.cell
def _(form):
    request = form.value
    return (request,)


@app.cell
def _(mo, request, train):
    from stringdump_filter import output_path as _output_path, selected_path as _selected_path

    if request is not None:
        try:
            report = train(
                _selected_path(request["candidates"], "candidate dump"),
                _selected_path(request["reference"], "reference dump"),
                _output_path(request["output_folder"], request["output_name"]),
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
