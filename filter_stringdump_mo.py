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


def main():
    import argparse
    import json
    import sys
    from pathlib import Path

    from stringdump_filter import filter_dump

    if len(sys.argv) == 1:
        app.run()
        return
    parser = argparse.ArgumentParser(description="Filter an executable string dump.")
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = filter_dump(args.model, args.input, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
