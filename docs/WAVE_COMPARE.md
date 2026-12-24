# Native waveform comparison (VCD subset)

`svstudio wave-compare <ref.vcd> <actual.vcd> [<other.vcd>...]` compares
one baseline VCD against one or more actual VCD traces and prints a
deterministic difference report. Exit code is `0` for match and `1` for
differences.

Options:

- `--signal NAME` compare only selected signal(s); repeatable. Default compares
  signals present in both files.
- `--start TICK` / `--end TICK` limit the compared time window (VCD ticks).
- `--report FILE` also write the text report to a file.

With one actual file the paired report format is unchanged. With multiple
actual files, each database is compared pairwise against the baseline and the
report lists a prefixed `[actual.vcd]` section plus total difference count,
header `Waveform compare set: ...`; exit code is `1` if any database differs.

The native VCD post-processing window also has a **Compare...** action that
accepts one or more VCD files and compares the loaded trace against them using
selected signals when any are selected, otherwise common signals, showing the
multi-database report. The programmatic `compare_wave_database_set` and
`WaveCompareSet` helpers expose the same pairwise comparison.

## Limitations

- VCD only. VPD/FSDB/FST native read/write/live tracking are not implemented.
- Comparison samples recorded values at change timestamps; it is not a
  VCS waveform-compare engine, has no timing tolerance/glitch equivalence,
  and does not compare analog/transaction databases.
- No hierarchy rename/mapping rules, no diff waveform overlay, no GUI
  side-by-side diff view beyond the text report.
