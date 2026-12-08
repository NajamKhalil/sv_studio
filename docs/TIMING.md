# Specify timing checks (partial)

Within a module's `specify ... endspecify`, the source simulator supports
`$setup(data, posedge clk, limit);` and
`$hold(posedge clk, data, limit);` with either `posedge` or `negedge`.
`data` and the reference must be declared local signals; the limit must
be a known, nonnegative constant in the design's time unit. Setup compares
the latest data transition with the selected reference edge; hold checks
data changes during the window following that edge. A violation emits a
source-located **warning** and does not terminate simulation or change
the data signal. The exact limit boundary is not a violation.

The `timing_setup` and `timing_hold` source audit probes match their narrow
expectations; `tests/test_timing.py` covers violations, boundaries, multiple
checks, falling edges, malformed references and unsupported constructs.

**Not implemented:** specify path delays/conditions, interconnect delays,
`specparam`, min:typ:max, `$setuphold`, `$recovery`, `$removal`, `$width`,
`$period`, `$skew`, notifiers or X injection, SDF parsing/annotation, pulse
rejection or transport/pulse modes, and full IEEE timing-region semantics.
Specify paths are rejected rather than skipped. `$sdf_annotate` fails;
recognized unsupported `+sdf_verbose`, `+sdf_nocheck_celltype`, `+pulse_e`
and `+pulse_r` options are rejected. Remaining plusargs are still general
user plusargs, not evidence of tool-option support.

Timing checks currently observe signal transitions through the existing
event queues. Multiple transitions within one delta slot and VCS-specific
diagnostic/no-notifier behavior have **not** been differentially validated.
The installed Windows application has not been rebuilt with this subset.
