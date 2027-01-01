"""Render only schema and aggregate results."""

from html import escape


def render(data):
    counts = ["unchanged", "changed", "inserted", "deleted"]
    colors = ["#157766", "#c66516", "#335fbc", "#b43852"]
    total = sum(data[k] for k in counts)
    matched = data["unchanged"] + data["changed"]
    drift = (
        total != data["unchanged"] or data["removed_columns"] or data["added_columns"]
    )
    cards = "".join(
        f'<div style="border-color:{color}">{name.title()}'
        f"<strong>{data[name]:,}</strong></div>"
        for name, color in zip(counts, colors)
    )
    bars = "".join(
        f'<i style="background:{color};width:{100 * data[name] / max(total, 1)}%"></i>'
        for name, color in zip(counts, colors)
    )
    rows = []
    for name, n in sorted(data["changed_cells"].items(), key=lambda x: -x[1]):
        if not n:
            continue
        share = f"{n / matched:.1%}" if matched else "n/a"
        rows.append(f"<tr><td>{escape(name)}</td><td>{n:,}</td><td>{share}</td></tr>")
    fields = "".join(rows)
    schema = "".join(
        f"<p>{label} · {escape(name)}</p>"
        for label in ["Added", "Removed"]
        for name in data[label.lower() + "_columns"]
    )
    heading = "Differences found" if drift else "Snapshots match"
    changed_section = fields and (
        "<table><tr><th>Column</th><th>Changed cells</th><th>Share</th></tr>"
        f"{fields}</table>"
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>RowWitness · Reconciliation</title>
<style>
body{{margin:8vh auto;padding:0 6vw;max-width:820px;background:#f6f5ef;color:#162f2a;
font:16px/1.55 system-ui;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}}
header{{font:600 14px monospace;text-transform:uppercase;letter-spacing:.1em}}
h1{{font:normal clamp(40px,6vw,68px) Georgia;letter-spacing:-.05em;margin:32px 0 12px}}
article{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));
gap:16px;margin:32px 0}}
article div{{padding-top:12px;border-top:3px solid}}
strong{{display:block;font-size:32px}}
section{{display:flex;height:14px;gap:2px}}
table{{width:100%;border-collapse:collapse}}
td,th{{padding:12px 0;border-bottom:1px solid #ccd4cb;text-align:right}}
td:first-child,th:first-child{{text-align:left}}
h2{{margin-top:48px;font-size:20px}}
</style>
</head>
<body>
<header>RowWitness / Migration report</header>
<h1>{heading}</h1>
<p>{total:,} distinct keys across both files · {matched:,} present in both</p>
<article>{cards}</article>
<section>{bars}</section>
<h2>Changes across matched rows</h2>
{changed_section or "<p>No shared values changed.</p>"}
<h2>Schema</h2>
{schema or "<p>Both files have the same columns.</p>"}
</body>
</html>
"""
