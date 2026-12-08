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
    candidates_picker = mo.ui.file_browser(multiple=False, label="Candidate dump")
    return (candidates_picker,)


@app.cell
def _(mo):
    reference_picker = mo.ui.file_browser(multiple=False, label="Reference dump")
    return (reference_picker,)


@app.cell
def _(mo):
    output_folder_picker = mo.ui.file_browser(selection_mode="directory", multiple=False, label="Output folder")
    return (output_folder_picker,)


@app.cell
def _(mo):
    output_name = mo.ui.text(value="stringdump-filter-53.15.json.gz", label="Output filename")
    return (output_name,)


@app.cell
def _(mo):
    submit = mo.ui.run_button(label="Train and save model", kind="success")
    return (submit,)


@app.cell
def _(
    candidates_picker,
    mo,
    output_folder_picker,
    output_name,
    reference_picker,
    submit,
):
    mo.vstack([
        mo.md("# Train the string dump filter"),
        candidates_picker,
        reference_picker,
        output_folder_picker,
        output_name,
        submit,
    ])
    return


@app.cell
def _(
    candidates_picker,
    output_folder_picker,
    output_name,
    reference_picker,
    submit,
):
    request = None
    if submit.value:
        request = {
            "candidates": candidates_picker.value,
            "reference": reference_picker.value,
            "output_folder": output_folder_picker.value,
            "output_name": output_name.value,
        }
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
