# Native waveform comparison (VCD subset)

`svstudio wave-compare <ref.vcd> <actual.vcd>` compares two VCD traces and
prints a deterministic difference report. Exit code is `0` for match and `1`
for differences.

Options:

- `--signal NAME` compare only selected signal(s); repeatable. Default compares
  signals present in both files.
- `--start TICK` / `--end TICK` limit the compared time window (VCD ticks).
- `--report FILE` also write the text report to a file.

The native VCD post-processing window also has a **Compare...** action that
compares the loaded trace against another VCD (selected signals when any are
selected, otherwise common signals) and shows the report.

## Limitations

- VCD only. VPD/FSDB/FST native read/write/live tracking are not implemented.
- Comparison samples recorded values at change timestamps; it is not a
  VCS waveform-compare engine, has no timing tolerance/glitch equivalence,
  and does not compare analog/transaction databases.
- No hierarchy rename/mapping rules, no diff waveform overlay, no GUI
  side-by-side diff view beyond the text report.
