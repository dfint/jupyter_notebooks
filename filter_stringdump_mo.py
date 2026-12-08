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
    model_picker = mo.ui.file_browser(multiple=False, label="Model")
    return (model_picker,)


@app.cell
def _(mo):
    input_picker = mo.ui.file_browser(multiple=False, label="Input dump")
    return (input_picker,)


@app.cell
def _(mo):
    output_folder_picker = mo.ui.file_browser(selection_mode="directory", multiple=False, label="Output folder")
    return (output_folder_picker,)


@app.cell
def _(mo):
    output_name = mo.ui.text(value="filtered.txt", label="Output filename")
    return (output_name,)


@app.cell
def _(mo):
    submit = mo.ui.run_button(label="Filter and write files", kind="success")
    return (submit,)


@app.cell
def _(
    input_picker,
    mo,
    model_picker,
    output_folder_picker,
    output_name,
    submit,
):
    mo.vstack([
        mo.md("# Filter a string dump"),
        model_picker,
        input_picker,
        output_folder_picker,
        output_name,
        submit,
    ])
    return


@app.cell
def _(input_picker, model_picker, output_folder_picker, output_name, submit):
    request = None
    if submit.value:
        request = {
            "model": model_picker.value,
            "input": input_picker.value,
            "output_folder": output_folder_picker.value,
            "output_name": output_name.value,
        }
    return (request,)


@app.cell
def _(filter_dump, mo, request):
    from stringdump_filter import output_path as _output_path, selected_path as _selected_path

    if request is not None:
        try:
            report = filter_dump(
                _selected_path(request["model"], "model"),
                _selected_path(request["input"], "input dump"),
                _output_path(request["output_folder"], request["output_name"]),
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
