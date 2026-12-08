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

        Output folder: {output_folder}

        Output filename: {output_name}
        """
    ).batch(
        model=mo.ui.file_browser(multiple=False),
        input=mo.ui.file_browser(multiple=False),
        output_folder=mo.ui.file_browser(selection_mode="directory", multiple=False),
        output_name=mo.ui.text(value="filtered.txt", full_width=True),
    ).form(submit_button_label="Filter and write files")
    form
    return (form,)


@app.cell
def _(form):
    request = form.value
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
