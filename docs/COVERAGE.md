# Code coverage and merge (partial)

The source simulation kernel supports measured `-cm line`, `-cm tgl`, and
`-cm line+tgl`. It instruments procedural statement source lines and counts
known 0→1 and 1→0 transitions on elaborated signals, including transitions
that occur within a simulation time slot. Runs write a JSON database
(`coverage.svstudio.json` by default), or use `--coverage-db <file>`:

```text
svstudio run tb.sv -cm line+tgl --coverage-db run1.json
vcs tb.sv -cm line+tgl -o simv
simv --coverage-db run2.json
svstudio coverage-merge merged.json run1.json run2.json
```

The `vcs` snapshot records the requested modes; `simv` re-elaborates the
source and instruments the resulting simulation. The merger sums hits and
toggle directions only when modes and line/signal inventories match. No
VCS `.vdb` is written or read. `-cm cond`, `branch`, `fsm` and other modes
fail explicitly; the separate native backend and interactive debugger
reject coverage requests rather than silently omitting the database.

The installed `urg` entry point renders a native text or JSON report from one
or more `svstudio-coverage-v1` JSON files (or a directory containing them):

```text
urg run1.json run2.json
urg -dir coverage-dbs -format json -report report-dir
```

It sums compatible line/toggle inventories directly (it does not require
pre-merging with `coverage-merge`) and writes `svstudio-urg-report-v1` JSON or
a text summary. It is a bounded native report generator, **not** Synopsys URG
HTML/VDB output and does not read `.vdb` files. `-format html` is rejected.

**Limits:** line counts refer to parsed procedural statements, not VCS
source-line coverage (multiple statements on one line add multiple hits).
No expression/condition, branch, FSM, instance-filtering, exclusion,
hierarchy-based aggregation, source-revision fingerprint, or 4-state/X/Z
toggle bins. The merger and `urg` cannot prove unchanged source contents if
line and signal inventories happen to match. No Synopsys URG HTML/VDB,
test planning or closure workflow, VCS coverage database interoperability, or
installed Windows audit. Functional covergroups/crosses have a separate,
narrow JSON runtime and are not included in this code-coverage DB or merger;
see `docs/FUNCTIONAL_COVERAGE.md`. See `docs/UTILITIES.md` for the `urg` CLI
subset and limitations.
