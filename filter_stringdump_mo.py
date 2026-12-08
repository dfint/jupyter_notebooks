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
        _kept, _rows, _ = _final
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
    from html import escape as _escape

    def _change(line, decision):
        def update(current):
            updated = current.copy()
            if decision is None:
                updated.pop(line, None)
            else:
                updated[line] = decision
            return updated

        set_overrides(update)

    def _table(title, content):
        return (
            f'<table aria-label="{title}" style="width:100%;border-collapse:collapse">'
            '<thead><tr><th scope="col">Rank</th><th scope="col">String</th>'
            '<th scope="col">Score</th><th scope="col">Occurrences</th>'
            '<th scope="col">Decision</th><th scope="col">Action</th></tr></thead>'
            f'<tbody>{content}</tbody></table>'
        )

    def _row(rank, line, score, decision, action):
        # The escaped string goes through marimo's batch template before rendering.
        _line = _escape(repr(line)).replace("{", "&#123;").replace("}", "&#125;")
        return (
            f'<tr><td>{rank}</td>'
            f'<td><code style="overflow-wrap:anywhere;white-space:pre-wrap">{_line}</code></td>'
            f'<td>{score:.6g}</td><td>{_occurrences[line]}</td><td>{decision}</td>'
            f'<td>{{{action}}}</td></tr>'
        )

    review_controls = None
    if boundary is not None:
        _cut = boundary.value
        _radius = 4
        _occurrences = _Counter(prepared.lines)
        _overrides = get_overrides()
        _ranked = list(enumerate(ranked, 1))
        _widgets = {}
        _options = {"Use slider": None, "Always keep": True, "Always remove": False}
        _labels = {value: label for label, value in _options.items()}

        def _window_rows(entries, default, empty):
            _rows = []
            for _rank, (_line, _score, _) in entries:
                _key = f"decision_{_rank}"
                _manual = _overrides.get(_line)
                _widgets[_key] = mo.ui.dropdown(
                    _options,
                    value=_labels[_manual],
                    label=f"Decision for row {_rank}",
                    on_change=lambda value, line=_line: _change(line, value),
                )
                _decision = "Keep" if _overrides.get(_line, default) else "Remove"
                _rows.append(_row(_rank, _line, _score, _decision, _key))
            return "".join(_rows) or f'<tr><td colspan="6">{empty}</td></tr>'

        def _exception_table(title, value):
            _rows = []
            for _rank, (_line, _score, _) in _ranked:
                if _overrides.get(_line) is value:
                    _key = f"undo_{_rank}"
                    _widgets[_key] = mo.ui.button(
                        on_click=lambda _, line=_line: _change(line, None),
                        label="Undo",
                        tooltip=f"Return row {_rank} to the slider decision",
                    )
                    _rows.append(_row(_rank, _line, _score, "Keep" if value else "Remove", _key))
            _content = "".join(_rows) or '<tr><td colspan="6">No exceptions</td></tr>'
            return f"<h3>{title}</h3>" + _table(title, _content)

        _above = _window_rows(_ranked[max(0, _cut - _radius):_cut], True, "No rows above the boundary")
        _below = _window_rows(_ranked[_cut:_cut + _radius], False, "No rows below the boundary")
        _divider = (
            '<tr><th colspan="6" style="border-block:1px solid currentColor;padding:0.25rem">'
            'Slider boundary</th></tr>'
        )
        review_controls = mo.Html(
            _table("Rows around the slider boundary", _above + _divider + _below)
            + _exception_table("Always keep", True)
            + _exception_table("Always remove", False)
        ).batch(**_widgets)
        mo.output.replace(review_controls)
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
        set_final(_result)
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
