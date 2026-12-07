"""Generate root STATUS.html and synchronize the packaged feature inventory.

Run with --watch during development, or --check in CI. No web server needed.
"""

from __future__ import annotations

import argparse
from html import escape
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from svstudio.feature_dashboard import score_matrix, STATUS_LABELS


def render_status(matrix: dict, handoff: str, probes: dict) -> str:
    score = score_matrix(matrix)
    cards = "".join(
        f'<div class="card"><strong>{count}</strong>{escape(STATUS_LABELS[status])}</div>'
        for status, count in score["counts"].items()
    )
    sections = []
    for area, summary in zip(matrix["areas"], score["areas"]):
        rows = "".join(
            f'<tr data-status="{escape(item["status"], quote=True)}">'
            f'<th scope="row">{escape(item["name"])}</th>'
            f'<td><span class="badge {escape(item["status"], quote=True)}">'
            f'{escape(STATUS_LABELS[item["status"]])}</span></td>'
            f'<td>{escape(item.get("note", ""))}</td></tr>'
            for item in area["features"]
        )
        sections.append(
            f'<section><h2>{escape(area["name"])}'
            f' <small>{summary["percent"]}% weighted inventory score</small></h2>'
            '<div class="table-wrap"><table><thead><tr><th>Feature</th>'
            f'<th>Status</th><th>Evidence / limitations</th></tr></thead><tbody>{rows}'
            '</tbody></table></div></section>'
        )
    counts: dict[str, int] = {}
    for result in probes.get("results", []):
        status = result.get("status", "UNKNOWN")
        counts[status] = counts.get(status, 0) + 1
    probe_text = " · ".join(f"{key}: {value}" for key, value in sorted(counts.items()))
    current_work = handoff.split("## Current work", 1)[-1].strip()
    latest = current_work.split("\n### ", 1)[0]
    # Preserve the full handoff verbatim rather than approximating Markdown and
    # accidentally hiding pending checks, historical failures or code blocks.
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>SV Studio — Development status</title>
<style>
:root {{ color-scheme: light; font-family: system-ui, sans-serif; color:#18283d; background:#f1f5fa }}
body {{ max-width:1400px; margin:auto; padding:28px }}
header, section, details {{ background:white; border:1px solid #dae2ec; border-radius:12px; padding:24px; margin-bottom:20px }}
h1 {{ margin:0 0 12px }} h2 {{ font-size:1.2rem }}
a {{ color:#1557ad }} nav {{ display:flex; gap:20px; flex-wrap:wrap }}
.cards {{ display:flex; flex-wrap:wrap; gap:12px; margin:20px 0 }}
.card {{ background:white; border:1px solid #dae2ec; border-radius:10px; padding:16px; flex:1 }}
.card strong {{ display:block; font-size:2rem }}
.notice {{ border-left:4px solid #c48108; padding:12px; background:#fff5df }}
small {{ font-size:.8rem; color:#52647b; font-weight:normal }}
.table-wrap {{ overflow:auto }} table {{ width:100%; border-collapse:collapse; text-align:left }}
th, td {{ padding:12px; border-bottom:1px solid #e4eaf1; vertical-align:top }}
tbody th {{ width:30%; font-weight:500 }}
.badge {{ display:inline-block; padding:4px 8px; border-radius:5px; white-space:nowrap; background:#e5e7eb }}
.implemented {{ background:#d6f5e1 }} .partial {{ background:#fff0c2 }}
.broken,.missing {{ background:#ffe0df }} .no_op {{ background:#eee0ff }}
pre {{ white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.5 }}
input,select {{ padding:10px; max-width:100%; margin:6px; border:1px solid #aab8cb; border-radius:6px }}
summary {{ cursor:pointer; font-weight:600 }}
</style></head><body>
<header><h1>SV Studio — Development status</h1>
<p>Feature inventory dated {escape(matrix["meta"]["date"])} · {score["total_features"]} tracked features</p>
<p class="notice">{escape(matrix["meta"]["warning"])}
<strong>Full VCS/DVE parity is not achieved.</strong></p>
<p><strong>{score["overall"]}% weighted inventory score</strong> — implemented = 1,
partial = 0.5, broken = 0.25, missing / no-op / unverified = 0.</p>
<nav><a href="README.md">README</a><a href="DEVELOPMENT_STATUS.md">Development handoff</a>
<a href="docs/PROJECT_LAYOUT.md">Folder guide</a><a href="docs/INSTALL.md">Installation</a>
<a href="docs/VCS_DVE_AUDIT.md">Compatibility audit</a>
<a href="docs/DVE_UI_REFERENCE.md">DVE UI reference and gaps</a></nav>
<p><small>Generated from the feature matrix, handoff and recorded audit evidence.
With the development watcher running, edits regenerate this file within one second.
This page reloads every 30 seconds. Installed binary status is recorded in the handoff.</small></p>
</header>
<div class="cards">{cards}</div>
<section><h2>Recorded audit probes</h2><p>{escape(probe_text or "No recorded results")}</p>
<p>These are saved probe results, not a new test run or a completeness percentage.
See <a href="docs/audit/probe_results.json">source probe evidence</a> and
<a href="docs/audit/installed_probe_results.json">installed-build evidence</a>.</p></section>
<section><h2>Latest milestone</h2><pre>{escape(latest)}</pre></section>
<details><summary>Full development handoff — milestones, verification and next steps</summary>
<pre>{escape(handoff)}</pre></details>
<section><label>Search features <input id="search" type="search" placeholder="Name or evidence"></label>
<label>Status <select id="status"><option value="">All statuses</option>
{''.join(f'<option value="{key}">{value}</option>' for key, value in STATUS_LABELS.items())}
</select></label></section>
{''.join(sections)}
<script>
function filter() {{
 const query = document.querySelector('#search').value.toLowerCase();
 const status = document.querySelector('#status').value;
 document.querySelectorAll('tbody tr').forEach(row => {{
   row.hidden = !row.textContent.toLowerCase().includes(query) ||
     (status !== '' && row.dataset.status !== status);
 }});
}}
document.querySelector('#search').addEventListener('input', filter);
document.querySelector('#status').addEventListener('change', filter);
</script></body></html>
"""


def update(root: Path = ROOT, check: bool = False) -> bool:
    matrix_text = (root / "docs/audit/feature_matrix.json").read_text(encoding="utf-8")
    handoff = (root / "DEVELOPMENT_STATUS.md").read_text(encoding="utf-8")
    probes = json.loads((root / "docs/audit/probe_results.json").read_text(encoding="utf-8"))
    outputs = {
        root / "STATUS.html": render_status(json.loads(matrix_text), handoff, probes),
        root / "svstudio/resources/feature_matrix.json": matrix_text,
    }
    current = True
    for path, content in outputs.items():
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        current = False
        if check:
            print(f"Stale generated file: {path}")
        else:
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(content, encoding="utf-8", newline="\n")
            temporary.replace(path)
            print(f"Updated {path}", flush=True)
    return current


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Fail if generated files are stale")
    mode.add_argument("--watch", action="store_true", help="Regenerate on input changes until Ctrl+C")
    args = parser.parse_args()
    if args.check:
        return 0 if update(check=True) else 1
    update()
    if args.watch:
        print("Watching status sources; press Ctrl+C to stop.", flush=True)
        try:
            while True:
                time.sleep(1)
                try:
                    update()
                except (OSError, ValueError) as exc:
                    print(f"Waiting for a valid source update: {exc}", flush=True)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
