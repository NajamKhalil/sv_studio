"""Generate a self-contained HTML waveform viewer from a VCD file.

The viewer is plain HTML/CSS/JavaScript with no external assets, so it works
from a local file and can be opened by ``simv -gui`` or the ``dve`` command.
"""

from __future__ import annotations

import html
import json
import webbrowser
from collections import defaultdict
from pathlib import Path

MAX_SIGNALS = 24


def parse_vcd(path: str | Path) -> tuple[dict[str, list[tuple[int, str]]], dict[str, int]]:
    """Return ``(changes, widths)`` keyed by VCD signal name."""
    names: dict[str, tuple[str, int]] = {}
    changes: dict[str, list[tuple[int, str]]] = defaultdict(list)
    time_ps = 0
    for raw_line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("$var"):
            parts = line.split()
            if len(parts) >= 5:
                names[parts[3]] = (parts[4], int(parts[2]))
        elif line.startswith("#"):
            time_ps = int(line[1:])
        elif line.startswith("b") and " " in line:
            bits, ident = line[1:].split(maxsplit=1)
            if ident in names:
                changes[names[ident][0]].append((time_ps, bits))
        elif line[0] in "01xz" and not line.startswith("$"):
            ident = line[1:]
            if ident in names:
                changes[names[ident][0]].append((time_ps, line[0]))
    widths = {name: width for name, width in names.values()}
    return changes, widths


def format_value(width: int, bits: str) -> str:
    if any(char in "xz" for char in bits):
        return bits
    if width <= 1:
        return bits
    return "0x" + format(int(bits, 2), "x")


def build_segments(changes: list[tuple[int, str]], width: int,
                   end_ps: int) -> list[dict[str, object]]:
    collapsed: list[tuple[int, str]] = []
    for time_ps, bits in changes:
        if collapsed and collapsed[-1][0] == time_ps:
            collapsed[-1] = (time_ps, bits)
        else:
            collapsed.append((time_ps, bits))
    segments: list[dict[str, object]] = []
    for index, (time_ps, bits) in enumerate(collapsed):
        next_time = collapsed[index + 1][0] if index + 1 < len(collapsed) else end_ps
        if next_time <= time_ps:
            continue
        segments.append({
            "start_ns": time_ps // 1000,
            "end_ns": next_time // 1000,
            "value": format_value(width, bits),
        })
    return segments


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { color-scheme: dark; --bg:#0b1020; --card:#151c31; --line:#2a3555;
          --ink:#e8edff; --muted:#9aa8cf; --accent:#67e8f9; }
  * { box-sizing:border-box; }
  body { margin:0; background:radial-gradient(circle at 20% 0%,#172443 0,var(--bg) 55%);
         color:var(--ink); font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
  main { max-width:1120px; margin:0 auto; padding:28px 22px 48px; }
  h1 { margin:0 0 4px; font-size:26px; }
  h2 { margin:0 0 12px; font-size:16px; color:var(--accent); }
  .sub { color:var(--muted); margin-bottom:18px; }
  .badge { display:inline-block; border:1px solid var(--line); background:#10182c;
           border-radius:999px; padding:5px 12px; font-size:12px; margin-right:8px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:14px;
          padding:16px 18px; box-shadow:0 8px 28px rgba(0,0,0,.22); }
  svg { width:100%; height:auto; display:block; }
  .gridline { stroke:#263254; stroke-width:1; }
  .tick { fill:var(--muted); font-size:11px; }
  .rail { stroke:#2f3b60; stroke-width:1; }
  .sig-label { fill:#d9e2ff; font:600 12px ui-monospace,Consolas,monospace; }
  .wave { stroke:var(--accent); stroke-width:2; fill:none; }
  .edge { stroke:var(--accent); stroke-width:2; }
  .bus-value, .logic-value { fill:#dbe7ff; font:11px ui-monospace,Consolas,monospace; }
  pre { margin:8px 0 0; overflow:auto; background:#0a1020; border:1px solid var(--line);
        border-radius:10px; padding:12px; font:12px/1.55 ui-monospace,Consolas,monospace; }
  details { margin-top:10px; }
  summary { cursor:pointer; color:var(--muted); }
</style>
</head>
<body>
<main>
  <h1>__TITLE__</h1>
  <div class="sub">Waveform generated from <code>__VCD_NAME__</code> by sv_studio.</div>
  <div class="badges">
    <span class="badge">__SIGNAL_COUNT__ signals shown</span>
    <span class="badge">__TIMESPAN__ ns</span>
    <span class="badge">timescale 1 ps</span>
  </div>
  <section class="card">
    <h2>Waveform</h2>
    <svg id="waveform" role="img" aria-label="Simulation waveform"></svg>
  </section>
  __SOURCES__
</main>
<script type="application/json" id="gui-data">__DATA_JSON__</script>
<script>
const data = JSON.parse(document.getElementById("gui-data").textContent);
const NS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  return node;
}
const svg = document.getElementById("waveform");
const width = 960, labelW = 190, plotW = width - labelW - 24;
const rowH = 58, axisTop = 36;
const height = axisTop + data.signals.length * rowH + 16;
svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
const maxTime = Math.max(1, data.end_ns);
const x = time => labelW + (time / maxTime) * plotW;
for (let time = 0; time <= maxTime; time++) {
  svg.appendChild(svgEl("line", {x1:x(time), y1:axisTop-14, x2:x(time), y2:height-14, class:"gridline"}));
  svg.appendChild(svgEl("text", {x:x(time), y:axisTop-20, "text-anchor":"middle", class:"tick"}, `${time} ns`));
}
data.signals.forEach((sig, index) => {
  const y = axisTop + index * rowH;
  const mid = y + rowH / 2;
  svg.appendChild(svgEl("text", {x:12, y:mid+4, class:"sig-label"}, sig.label));
  svg.appendChild(svgEl("line", {x1:labelW, y1:mid, x2:width-24, y2:mid, class:"rail"}));
  sig.segments.forEach((seg, segIndex) => {
    const x1 = x(seg.start_ns), x2 = x(seg.end_ns);
    const last = segIndex === sig.segments.length - 1;
    if (sig.kind === "bus") {
      svg.appendChild(svgEl("line", {x1, y1:mid, x2, y2:mid, class:"wave"}));
      svg.appendChild(svgEl("line", {x1, y1:mid-9, x2:x1, y2:mid+9, class:"edge"}));
      if (last) svg.appendChild(svgEl("line", {x1:x2, y1:mid-9, x2:x2, y2:mid+9, class:"edge"}));
      svg.appendChild(svgEl("text", {x:(x1+x2)/2, y:mid-13, "text-anchor":"middle", class:"bus-value"}, seg.value));
    } else {
      const high = String(seg.value) === "1";
      const vy = high ? mid-12 : mid+12;
      svg.appendChild(svgEl("line", {x1, y1:vy, x2, y2:vy, class:"wave"}));
      svg.appendChild(svgEl("line", {x1, y1:mid-12, x2:x1, y2:mid+12, class:"edge"}));
      if (last) svg.appendChild(svgEl("line", {x1:x2, y1:mid-12, x2:x2, y2:mid+12, class:"edge"}));
      svg.appendChild(svgEl("text", {x:(x1+x2)/2, y:high?mid-18:mid+25, "text-anchor":"middle", class:"logic-value"}, seg.value));
    }
  });
});
</script>
</body>
</html>
"""


def open_html(path: str | Path) -> bool:
    """Best-effort open of *path* in the user's browser."""
    try:
        return webbrowser.open(Path(path).resolve().as_uri())
    except Exception:
        return False


def generate_html(
    vcd_path: str | Path,
    output_html: str | Path | None = None,
    title: str = "sv_studio waveform",
    sources: dict[str, str] | None = None,
) -> Path:
    """Write an HTML waveform viewer for *vcd_path* and return its path."""
    vcd = Path(vcd_path)
    if not vcd.is_file():
        raise FileNotFoundError(f"VCD file not found: {vcd}")
    output = Path(output_html) if output_html else vcd.with_suffix(".html")
    changes, widths = parse_vcd(vcd)
    names = list(widths)[:MAX_SIGNALS]
    max_ps = max((time for entries in changes.values() for time, _ in entries), default=0)
    end_ns = max_ps // 1000 + 1
    signals = [
        {
            "name": name,
            "label": name,
            "kind": "logic" if widths[name] <= 1 else "bus",
            "segments": build_segments(changes.get(name, []), widths[name], end_ns * 1000),
        }
        for name in names
    ]
    data = {
        "title": title,
        "vcd": vcd.name,
        "end_ns": end_ns,
        "signals": signals,
    }
    payload = json.dumps(data, indent=2).replace("<", "\\u003c")

    source_html = ""
    if sources:
        blocks = []
        for label, text in sources.items():
            blocks.append(
                "<details><summary>" + html.escape(label) + "</summary>"
                "<pre>" + html.escape(text) + "</pre></details>"
            )
        source_html = "<section class=\"card\"><h2>Source</h2>" + "".join(blocks) + "</section>"

    document = (TEMPLATE
                .replace("__TITLE__", title.replace("<", "&lt;"))
                .replace("__VCD_NAME__", vcd.name.replace("<", "&lt;"))
                .replace("__SIGNAL_COUNT__", str(len(signals)))
                .replace("__TIMESPAN__", str(end_ns))
                .replace("__SOURCES__", source_html)
                .replace("__DATA_JSON__", payload))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    return output
