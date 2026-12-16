# Functional coverage subset (partial)

The source simulator supports module-local covergroup declarations with an
optional single `@(posedge clk)` or `@(negedge clk)` event, coverpoints over
declared integral signals, explicitly named bins with sets of known integral
constants, and crosses of two named coverpoints. Instantiate the covergroup
with `cg handle = new;` or `new()`; a group without an event can be sampled
with `handle.sample()`. For example:

```systemverilog
covergroup cg @(posedge clk);
  pa: coverpoint a { bins low = {0}; bins high = {1}; }
  pb: coverpoint b { bins low = {0}; bins high = {1}; }
  ab: cross pa, pb;
endgroup
cg coverage = new;
```

An active group writes `functional_coverage.svstudio.json` at the end of a
batch simulation. This records hit counts for each declared bin and each
Cartesian cross-bin combination, including zero-hit bins. `vcs`/`simv`
snapshots re-elaborate the group and sample at runtime. Unsupported syntax
(ranges, automatic bins, wildcard/illegal/ignore bins, bin expressions,
transitions, weights, filters, coverage goals, options, more than two cross
dimensions) produces diagnostics rather than silently collecting no data.

**Not VCS/IEEE functional coverage parity:** sampling currently occurs in
the source kernel after the clock event, not the specified sampling region,
and only declared signals with known values match bins. No covergroup class
methods beyond `sample()`, `get_coverage`, per-instance options, bin
select expressions, or cross filtering. This separate JSON format is not
VCS `.vdb`, cannot be merged by `coverage-merge`, and has no URG/planning
integration. The interactive debugger does not write a functional database
and rejects these runs. Installed Windows application and VCS differential
behavior have not been validated.
