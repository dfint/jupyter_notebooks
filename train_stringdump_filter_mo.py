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
    get_prepared, set_prepared = mo.state(None)
    get_feedback, set_feedback = mo.state(None)
    return get_feedback, get_prepared, set_feedback, set_prepared


@app.cell
def _(get_prepared, mo, set_feedback):
    from stringdump_filter import (
        DEFAULT_MODEL_FILENAME as _model_name,
        output_file as _output_file,
        save_model as _save_model,
    )

    def _save(value):
        if value is None or get_prepared() is None:
            return
        _model, _ = get_prepared()
        try:
            _output = _output_file(value["model"])
            _save_model(_model, _output, replace=value["replace"])
        except (OSError, ValueError) as error:
            set_feedback((str(error), "danger"))
        else:
            set_feedback((f"Saved {_output.name}.", "success"))

    candidates_file = mo.ui.file(label="Candidate dump")
    reference_file = mo.ui.file(label="Reference dump")
    output_name = mo.ui.text(value=_model_name, label="Model filename", full_width=True)
    replace_model = mo.ui.checkbox(label="Replace an existing model")

    process_form = mo.md("{candidates}\n\n{reference}").batch(
        candidates=candidates_file,
        reference=reference_file,
    ).form(submit_button_label="Train model")
    save_form = mo.md("{model}\n\n{replace}").batch(
        model=output_name,
        replace=replace_model,
    ).form(submit_button_label="Save model", on_change=_save)
    return process_form, save_form


@app.cell
def _(mo, process_form):
    mo.vstack([mo.md("# Train the string dump filter"), process_form])
    return


@app.cell
def _(mo, process_form, set_feedback, set_prepared):
    from stringdump_filter import prepare_training as _prepare_training, run_with_uploads as _run_with_uploads

    if process_form.value is not None:
        set_feedback(None)
        set_prepared(None)
        try:
            _result = _run_with_uploads(
                _prepare_training,
                (
                    (process_form.value["candidates"], "candidate dump"),
                    (process_form.value["reference"], "reference dump"),
                ),
            )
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
        _panel = [mo.md("## Save trained model"), save_form]
        if _feedback is not None:
            _panel.append(mo.callout(_feedback[0], kind=_feedback[1]))
        mo.output.replace(mo.vstack(_panel))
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
