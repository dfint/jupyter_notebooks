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
    get_final, set_final = mo.state(None)
    get_feedback, set_feedback = mo.state(None)
    get_overrides, set_overrides = mo.state({}, allow_self_loops=True)
    return (
        get_feedback,
        get_final,
        get_overrides,
        get_prepared,
        set_feedback,
        set_final,
        set_overrides,
        set_prepared,
    )


@app.cell
def _(get_final, mo, set_feedback):
    from stringdump_filter import output_file as _output_file, save_filtered as _save_filtered

    def _save(value):
        _final = get_final()
        if value is None or _final is None:
            return
        _kept, _rows, _, _manual = _final
        try:
            _output = _output_file(value["dump"])
            _review = _output_file(value["review"])
            _saved = _save_filtered(_kept, _rows, _output, _review, manual_overrides=_manual)
        except (OSError, ValueError) as error:
            set_feedback((str(error), "danger"))
        else:
            _names = ", ".join(path.name for path in _saved)
            set_feedback((f"Saved {_names}.", "success"))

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
def _(Path, mo, process_form, set_feedback, set_final, set_overrides, set_prepared):
    from stringdump_filter import (
        DEFAULT_MODEL_FILENAME as _model_name,
        prepare_filter as _prepare_filter,
        run_with_uploads as _run_with_uploads,
    )

    if process_form.value is not None:
        set_feedback(None)
        set_final(None)
        set_overrides({})
        set_prepared(None)
        try:
            _model = Path(__file__).resolve().with_name(_model_name)
            _result = _run_with_uploads(_prepare_filter, ((process_form.value, "input dump"),), _model)
        except (OSError, ValueError) as error:
            mo.output.replace(mo.callout(str(error), kind="danger"))
        else:
            set_prepared(_result)
    return


@app.cell
def _(get_prepared, mo):
    prepared = get_prepared()
    ranked = []
    boundary = None

    if prepared is not None and prepared.review:
        ranked = sorted(prepared.review, key=lambda row: (-row[1], row[0]))
        boundary = mo.ui.slider(
            0,
            len(ranked),
            step=1,
            value=sum(decision == "keep" for _, _, decision in ranked),
            label="Keep this many top-ranked rows",
            show_value=True,
            full_width=True,
        )
        mo.output.replace(mo.vstack([mo.md("## Review borderline strings"), boundary]))
    return boundary, prepared, ranked


@app.cell
def _(boundary, get_overrides, mo, prepared, ranked, set_overrides):
    from collections import Counter as _Counter

    if boundary is not None:
        _cut = boundary.value
        _radius = 4
        _occurrences = _Counter(prepared.lines)
        _overrides = get_overrides()
        _ranked = list(enumerate(ranked, 1))

        def _change(table, decision):
            _selected = {ranked[row["Rank"] - 1][0] for row in table.value}
            if not _selected:
                return

            def update(current):
                updated = {line: value for line, value in current.items() if line not in _selected}
                if decision is not None:
                    updated.update(dict.fromkeys(_selected, decision))
                return updated

            set_overrides(update)

        def _row(rank, line, score):
            return {
                "Rank": rank,
                "String": repr(line),
                "Score": round(score, 6),
                "Occurrences": _occurrences[line],
            }

        def _table(rows):
            return mo.ui.table(
                rows,
                selection="multi",
                wrapped_columns=["String"],
                show_download=False,
                show_data_types=False,
            )

        _window = []
        for _rank, (_line, _score, _) in _ranked[max(0, _cut - _radius):_cut + _radius]:
            _slider = _rank <= _cut
            _window.append({
                **_row(_rank, _line, _score),
                "Slider": "Keep" if _slider else "Remove",
                "Decision": "Keep" if _overrides.get(_line, _slider) else "Remove",
            })

        review_table = _table(_window)
        keep_selected = mo.ui.button(
            label="Always keep selected",
            on_click=lambda _: _change(review_table, True),
        )
        remove_selected = mo.ui.button(
            label="Always remove selected",
            on_click=lambda _: _change(review_table, False),
        )
        reset_selected = mo.ui.button(
            label="Use slider for selected",
            on_click=lambda _: _change(review_table, None),
        )

        def _exception_controls(decision):
            _rows = [
                _row(rank, line, score)
                for rank, (line, score, _) in _ranked
                if _overrides.get(line) is decision
            ]
            _empty = {column: [] for column in ("Rank", "String", "Score", "Occurrences")}
            table = _table(_rows or _empty)
            undo = mo.ui.button(
                label="Undo selected",
                disabled=not _rows,
                on_click=lambda _: _change(table, None),
            )
            return table, undo

        keep_table, undo_keep = _exception_controls(True)
        remove_table, undo_remove = _exception_controls(False)
        mo.output.replace(mo.vstack([
            review_table,
            mo.hstack([keep_selected, remove_selected, reset_selected], justify="start", wrap=True),
            mo.md("### Always keep"),
            keep_table,
            undo_keep,
            mo.md("### Always remove"),
            remove_table,
            undo_remove,
        ]))
    return


@app.cell
def _(boundary, get_overrides, mo, prepared, ranked, set_feedback, set_final):
    from stringdump_filter import finalize_filter as _finalize_filter

    set_feedback(None)
    if prepared is None:
        set_final(None)
    else:
        _cut = boundary.value if boundary is not None else 0
        _manual = get_overrides()
        _overrides = {line: _manual.get(line, index < _cut) for index, (line, _, _) in enumerate(ranked)}
        _result = _finalize_filter(prepared, _overrides)
        set_final((*_result, _manual))
        _, _, _report = _result
        _summary = f"**{_report['kept']:,}** lines to keep · **{_report['rejected']:,}** lines to remove"
        if not ranked:
            _summary += "\n\nThere are no borderline strings to review."
        mo.output.replace(mo.md(_summary))
    return


@app.cell
def _(get_feedback, get_final, mo, save_form):
    if get_final() is not None:
        _feedback = get_feedback()
        _panel = [
            mo.md("## Save filtered files"),
            mo.md("Manual exceptions are saved beside the dump as `.keep.txt` and `.remove.txt` files."),
            save_form,
        ]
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
