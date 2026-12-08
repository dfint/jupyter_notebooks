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
    get_prepared, set_prepared = mo.state(None)
    get_feedback, set_feedback = mo.state(None)
    return get_feedback, get_prepared, set_feedback, set_prepared


@app.cell
def _(get_prepared, mo, set_feedback):
    from stringdump_filter import output_file as _output_file, save_filtered as _save_filtered

    def _save(value):
        if value is None or get_prepared() is None:
            return
        _kept, _rows, _ = get_prepared()
        try:
            _output = _output_file(value["dump"])
            _review = _output_file(value["review"])
            _save_filtered(_kept, _rows, _output, _review)
        except (OSError, ValueError) as error:
            set_feedback((str(error), "danger"))
        else:
            set_feedback((f"Saved {_output.name} and {_review.name}.", "success"))

    input_file = mo.ui.file(label="Input dump")
    output_name = mo.ui.text(value="filtered.txt", label="Filtered dump filename", full_width=True)
    review_name = mo.ui.text(value="filtered.txt.review.csv", label="Review CSV filename", full_width=True)

    process_form = input_file.form(submit_button_label="Filter dump")
    save_form = mo.md("{dump}\n\n{review}").batch(
        dump=output_name,
        review=review_name,
    ).form(submit_button_label="Save files", on_change=_save)
    return process_form, save_form


@app.cell
def _(mo, process_form):
    mo.vstack([mo.md("# Filter a string dump"), process_form])
    return


@app.cell
def _(Path, mo, process_form, set_feedback, set_prepared):
    from stringdump_filter import (
        DEFAULT_MODEL_FILENAME as _model_name,
        prepare_filter as _prepare_filter,
        run_with_uploads as _run_with_uploads,
    )

    if process_form.value is not None:
        set_feedback(None)
        set_prepared(None)
        try:
            _model = Path(__file__).resolve().with_name(_model_name)
            _result = _run_with_uploads(_prepare_filter, ((process_form.value, "input dump"),), _model)
        except (OSError, ValueError) as error:
            mo.output.replace(mo.callout(str(error), kind="danger"))
        else:
            set_prepared(_result)
            mo.output.replace(mo.json(_result[-1]))
    return


@app.cell
def _(get_feedback, get_prepared, mo, save_form):
    if get_prepared() is not None:
        _feedback = get_feedback()
        _panel = [mo.md("## Save filtered files"), save_form]
        if _feedback is not None:
            _panel.append(mo.callout(_feedback[0], kind=_feedback[1]))
        mo.output.replace(mo.vstack(_panel))
    return


@app.cell
def _(Path, filter_dump, mo):
    import sys as _sys

    from stringdump_filter import DEFAULT_MODEL_FILENAME as _model_name, run_cli as _run_cli

    if not mo.running_in_notebook() and Path(_sys.argv[0]).resolve() == Path(__file__).resolve():
        _run_cli(
            filter_dump,
            'Filter an executable string dump.',
            ('model', 'input', 'output'),
            defaults={'model': Path(__file__).resolve().with_name(_model_name)},
        )
    return


@app.cell
def _():
    return


if __name__ == "__main__":
    app.run()
