# Bounded VCS utilities and environment compatibility (partial)

The installed product provides additional VCS-style entry points for the
limited workflows below. They are **native subsets**, not Synopsys tool
implementations and not a basis for claiming VCS utility parity.

| Entry point | Implemented behavior | Explicitly not implemented |
| --- | --- | --- |
| `vlogan` | Runs the native frontend and writes an analysis summary JSON | VCS work libraries, `AN.DB`, incremental compilation libraries, `vhdlan`, vendor options |
| `urg` | Builds native text/JSON reports from `svstudio-coverage-v1` JSON databases | VCS `.vdb`, Synopsys URG HTML, planning/closure, exclusion, source fingerprints |
| `vcd2vpd` | Prints an unsupported diagnostic (exit 2); `--help` explains the limit | Proprietary VPD encoding/conversion |
| `vpd2vcd` | Prints an unsupported diagnostic (exit 2); `--help` explains the limit | Proprietary VPD decoding/conversion |

## vlogan

```text
vlogan [options] <source files...>
```

`vlogan` accepts the native compile option subset (`-f`, `-s/--top`,
`+define+`, `+incdir+`, `-y`/`-v`, `+libext+`) plus `-work NAME`/`--work NAME`
or `-work=NAME`. It analyzes and elaborates the sources using the same Python
frontend as `svstudio`, prints diagnostics, and writes
`<NAME>.svstudio.json` (default `vlogan.svstudio.json`) in the current
directory. The artifact format is `svstudio-analysis-v1` and lists source
files, selected top, module names, defines and include directories.

Simulation and runtime switches (`-gui`, `-vcd`, `-cm`, `-ucli`, `--stats`,
`--native`, etc.) are rejected in analysis-only mode with exit code 2.
`vlogan` does not create a Synopsys VCS work library or `AN.DB`, does not
support incremental library updates, and rejects unsupported options instead of
silently ignoring them. `-work` is rejected by `vcs`/`simv`/`svstudio run`
because it has no implemented meaning there.

## urg

```text
urg [-dir] <db-or-directory>... [-format text|json] [-report <directory>]
```

Each input is either an explicit `svstudio-coverage-v1` JSON database or a
directory whose direct `*.json` children include at least one such database.
All inputs are combined by summing line hit counts per `(file, line)` and
toggle counts per `(signal, direction)`. The native report format is
`svstudio-urg-report-v1`; text output summarizes line/toggle coverage, per-file
coverage, uncovered lines and toggle bins. `-report DIR` writes
`urg_report.txt` or `urg_report.json` inside that directory.

Only `line` and `tgl` data produced by the native source kernel is understood.
`-format html` and other formats are rejected (exit 2). The tool does not read
VCS `.vdb` databases and does not generate Synopsys URG HTML reports. See
`docs/COVERAGE.md` for the coverage data limitations.

## VPD converters

`vcd2vpd` and `vpd2vcd` are installed as explicit compatibility entry points.
They exit with code 2 and explain that proprietary VPD binary conversion is
not implemented; they never write a fake VPD file. With `--help` they exit 0
and print the same limitation. Native waveform reading/writing remains VCD
only (see `docs/VCS_DVE_AUDIT.md`).

## dve -session startup

`dve -session FILE` accepts a bounded startup session:

- Native JSON session files using `svstudio-native-session-v1` are validated
  against the required session keys. When a VCD database is also supplied, the
  VCD viewer applies the subset it can represent: selected waves that exist in
  the VCD, zoom, and integral radices. Live-design fields and breakpoints are
  ignored in the VCD viewer.
- Restricted Tcl-list-style console scripts are parsed and bounded to 64 KB /
  1000 lines, 1 MB for JSON. Empty and comment-only files are accepted.
  Simulation-control commands (`run`, `step`, `source-step`, `restart`) and
  nested `source` are rejected during validation.
- With no waveform argument, `-session` validates the file and exits 0 without
  opening a window. With a VCD and a script containing commands, the VCD
  viewer launches but the commands are not applied; a diagnostic explains that
  the console commands require a loaded design.

This is **not** a DVE Tcl interpreter or session-restoration implementation:
there is no full Tcl evaluation, GUI session state restore, simulation-state
restore, or `.vpd` session support.

## Environment variables

The following environment variables are interpreted; all other vendor
variables are ignored. `svstudio doctor` prints the current values and their
bounded meanings.

| Variable | Native behavior |
| --- | --- |
| `VCS_HOME` | Reported by `doctor` only; no Synopsys vendor libraries or tools are loaded |
| `VC_HOME` | Reported by `doctor` only; no vendor content is loaded |
| `VCS_LOG` | Supplies the default compile/simulation log file when `-l` is omitted |
| `VCS_CC` | Supplies the default C compiler for `--native` when `--cc` is omitted |
| `SNPS_SIM_DEFAULT_GUI` | `dve` enables the native debugger by default; `none`, `0`, `false` and `off` disable it; any other value is rejected |

Explicit command-line values win over environment defaults. An unsupported
`SNPS_SIM_DEFAULT_GUI` value fails option parsing (exit code 2) instead of
being silently ignored. Setting `VCS_HOME` or `VC_HOME` does not establish
vendor tool, VIP, PLI/VPI, or library interoperability.

## Installed commands

Python package installs expose `vlogan`, `urg`, `vcd2vpd` and `vpd2vcd` as
console scripts. The Windows portable/standalone release adds matching
`vlogan.cmd`, `urg.cmd`, `vcd2vpd.cmd` and `vpd2vcd.cmd` wrappers/launchers.
