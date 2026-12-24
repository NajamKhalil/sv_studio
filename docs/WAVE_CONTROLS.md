# Native waveform measurements and integral display (partial)

The native live debugger and VCD post-processing window support two named
markers (A and B), a signed B−A time delta and forward transition search.
Click the waveform to position its cursor, then set A and B with the toolbar.
Markers remain visible while zooming. The live debugger additionally accepts:

```text
marker A 2             # design time units; omit time to use cursor
marker B 5
delta                   # prints signed B - A
find tb.data rise       # edge, rise, fall or value
find tb.data value 8'h0f
find tb.data edge 2     # search strictly after time 2
radix tb.data signed    # binary, hex, octal, unsigned, signed
```

The offline VCD window has a signal selection, search-kind selector, raw
bit-pattern search field and per-selected-signal radix selector. Search
advances strictly *after* the cursor; value search can find an initial
value with no cursor. Display preserves X/Z in binary and uses unknown
digits for groups containing X/Z in hex/octal; unknown decimal/signed values
are shown as X or Z, not converted to zero. Live value formatting also
applies to the Data and Watch panes. Per-signal live radix choices persist
in native JSON sessions; marker positions do not.

The live debugger also supports a narrow bus/virtual waveform model:

```text
expand tb.data          # add tb.data plus per-bit rows for a multi-bit bus
slice tb.data [7:0]     # add an explicit bus slice row
virtual top tb.data[7]  # add a named expression row
radix expr:top hex
find expr:top value 1
```

Virtual expressions currently support signal references, `[bit]` / `[msb:lsb]`
selection, `~`, `&`, `|`, `^`, `==` and `!=` over recorded waveform history.
Saved JSON sessions restore virtual rows and bus slices.

**Limitations:** these are recorded-value searches, not DVE expressions,
pattern/regex search, glitch detection or conditional triggers. The live
waveform collapses multiple changes in the same simulator tick. The VCD
viewer uses VCD ticks; the debugger uses design time units in console
commands. Virtual/slice rows are native-live-debugger only (not the VCD
post-processing window), and the expression subset is not DVE-compatible.
Enum-name mapping and analog/real plotting remain **Missing**.
There is no DVE waveform format parity or installed Windows GUI audit yet.

## VCD hierarchy, precision and history

Simulation VCD output now emits ordinary signal hierarchy as nested scopes
instead of flattening paths. Timestamps use `1fs`, preserving integer kernel
time without picosecond truncation. This changes raw tick numbers relative
to older exports; consumers must honor the timescale header. Full escaped
scope names, declaration ranges/types and writer alias fidelity remain unverified.

In the native VCD window, select signals and click **Value history** to open
a scrollable time/signal/raw-value table. Same-tick records are retained in
per-signal source order; ordering between signals does not imply scheduler
ordering. This is a static post-processing table, without a live list,
pagination, linked cursor or editing.

The reader now tokenizes line-by-line, `value_at` uses binary search over the
ordered transition list, and the VCD waveform canvas redraws only transitions
that intersect the current scrolled/zoomed viewport (scrolling triggers a
redraw). This reduces lookup and canvas-item work but still keeps every
transition in memory; persistent on-disk indexing, lazy history loading and
incremental parsing remain pending.
