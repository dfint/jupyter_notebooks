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
    return (
        get_feedback,
        get_final,
        get_prepared,
        set_feedback,
        set_final,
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
def _(Path, mo, process_form, set_feedback, set_final, set_prepared):
    from stringdump_filter import (
        DEFAULT_MODEL_FILENAME as _model_name,
        prepare_filter as _prepare_filter,
        run_with_uploads as _run_with_uploads,
    )

    if process_form.value is not None:
        set_feedback(None)
        set_final(None)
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
    boundary = force_keep = force_remove = None

    if prepared is not None and prepared.review:
        ranked = sorted(prepared.review, key=lambda row: (-row[1], row[0]))
        _options = {f"{index}. {line!r}": line for index, (line, _, _) in enumerate(ranked, 1)}
        boundary = mo.ui.slider(
            0,
            len(ranked),
            step=1,
            value=sum(decision == "keep" for _, _, decision in ranked),
            label="Keep this many top-ranked rows",
            show_value=True,
            full_width=True,
        )
        force_keep = mo.ui.multiselect(_options, label="Always keep", full_width=True)
        force_remove = mo.ui.multiselect(_options, label="Always remove", full_width=True)
        mo.output.replace(mo.vstack([mo.md("## Review borderline strings"), boundary]))
    return boundary, force_keep, force_remove, prepared, ranked


@app.cell
def _(boundary, force_keep, force_remove, mo, ranked):
    from html import escape as _escape

    if boundary is not None:
        _cut = boundary.value
        _radius = 4
        _kept = set(force_keep.value)
        _removed = set(force_remove.value)
        _manual = dict.fromkeys(_kept, "Keep (manual)") | dict.fromkeys(_removed, "Remove (manual)")
        _manual.update(dict.fromkeys(_kept & _removed, "Conflicting choices"))

        def _rows(start, stop, default_decision, empty_message):
            _items = []
            for _rank, (_line, _score, _) in enumerate(ranked[start:stop], start + 1):
                _decision = _manual.get(_line, default_decision)
                _items.append(
                    f'<tr><td>{_rank}</td>'
                    f'<td><code style="overflow-wrap:anywhere;white-space:pre-wrap">{_escape(repr(_line))}</code></td>'
                    f'<td>{_score:.6g}</td><td>{_decision}</td></tr>'
                )
            return "".join(_items) or f'<tr><td colspan="4">{empty_message}</td></tr>'

        _above = _rows(max(0, _cut - _radius), _cut, "Keep", "No rows above the boundary")
        _below = _rows(_cut, _cut + _radius, "Remove", "No rows below the boundary")
        mo.output.replace(mo.Html(
            '<table aria-label="Rows around the slider boundary" style="width:100%;border-collapse:collapse">'
            '<thead><tr><th scope="col">Rank</th><th scope="col">String</th>'
            '<th scope="col">Score</th><th scope="col">Decision</th></tr></thead>'
            f'<tbody>{_above}'
            '<tr><th colspan="4" style="border-block:1px solid currentColor;padding:0.25rem">'
            'Slider boundary</th></tr>'
            f'{_below}</tbody></table>'
        ))
    return


@app.cell
def _(force_keep, force_remove, mo):
    if force_keep is not None:
        mo.output.replace(mo.vstack([force_keep, force_remove]))
    return

@app.cell
def _(
    boundary,
    force_keep,
    force_remove,
    mo,
    prepared,
    ranked,
    set_feedback,
    set_final,
):
    from collections import Counter as _Counter

    from stringdump_filter import finalize_filter as _finalize_filter

    review_table = None
    set_feedback(None)
    if prepared is None:
        set_final(None)
    else:
        _manual_keep = set(force_keep.value) if force_keep is not None else set()
        _manual_remove = set(force_remove.value) if force_remove is not None else set()
        if _manual_keep & _manual_remove:
            set_final(None)
            mo.output.replace(mo.callout("Remove each conflicting string from one of the two override lists.", kind="danger"))
        else:
            _cut = boundary.value if boundary is not None else 0
            _overrides = {
                line: line in _manual_keep or (index < _cut and line not in _manual_remove)
                for index, (line, _, _) in enumerate(ranked)
            }
            _result = _finalize_filter(prepared, _overrides)
            set_final(_result)
            _, _final_rows, _report = _result
            _output = [mo.md(f"**{_report['kept']:,}** lines to keep · **{_report['rejected']:,}** lines to remove")]
            if ranked:
                _occurrences = _Counter(prepared.lines)
                _decisions = {line: decision for line, _, decision in _final_rows}
                _manual = _manual_keep | _manual_remove
                _table_order = sorted(enumerate(ranked, 1), key=lambda row: row[1][0] not in _manual)
                review_table = mo.ui.table([
                    {
                        "Rank": index,
                        "String": repr(line),
                        "Score": round(score, 6),
                        "Occurrences": _occurrences[line],
                        "Decision": "Keep" if _decisions[line] == "keep" else "Remove",
                        "Decision source": "Manual" if line in _manual else "Slider",
                    }
                    for index, (line, score, _) in _table_order
                ], selection=None, show_download=False, page_size=20)
                _output.append(review_table)
            else:
                _output.append(mo.md("There are no borderline strings to review."))
            mo.output.replace(mo.vstack(_output))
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
