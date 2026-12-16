# Native debugger controls and sessions (partial)

The native Tk debugger console accepts `deposit SIGNAL VALUE`,
`force SIGNAL VALUE` and `release SIGNAL`. Values use SystemVerilog integral
literal syntax (`1`, `8'hFF`, `1'bx`). Deposit writes a variable once; the next
HDL assignment supersedes it. Deposit on nets or while forced fails.
Force overrides the resolved value until release; release restores its HDL
driver. This is **not** full VCS force/deposit timing and net-strength parity.

The console now parses **one Tcl-list-style command per line**: quoted or
braced arguments can contain spaces. It does not evaluate Tcl substitutions,
loops, variables, procedures, semicolon chains, or DVE Tcl APIs. `source
{file.tcl}` executes a small, bounded script of console commands, stopping
at the first error. Nested `source` and asynchronous simulation-control
commands in scripts are rejected. It is a restricted native command subset,
not a DVE Tcl interpreter.

`group create NAME SIGNAL...`, `group add NAME SIGNAL...`, and `group show
NAME` create named waveform signal groups. `session save {path.json}` and
`session load {path.json}` (also in File menu) persist groups, selected waves,
watches, active scope, zoom, window geometry, active view, and configured
breakpoints. Session files use `svstudio-native-session-v1` JSON, not DVE
session/Tcl formats. The loader validates referenced signals/scopes and
breakpoints. Simulation time, memory, force state and process state are
**not** saved; loading a session configures the current debugger only.

Installed Windows package and VCS/DVE command compatibility have not been
audited for these additions.
