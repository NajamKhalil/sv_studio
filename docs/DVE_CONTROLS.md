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

## Memory, process/thread and object inspection (partial)

The native debugger has hidden-by-default **Memory**, **Threads** and
**Objects** tabs, reachable from the Window menu, toolbar or console:

- **Memory** lists elaborated static memory arrays (up to 4096 cells in the
  table) with address, value and width columns. Choose a radix (binary, octal,
  hexadecimal, unsigned, signed) to change display formatting. Double-click a
  row or click **Edit Cell...** to write an address; the address must be in
  range and the literal is resized to the memory width. Console commands:
  `memory list`, `memory show PATH`, `memory get PATH INDEX` and
  `memory set PATH INDEX VALUE`. Values accept Verilog literals and leading
  `+`/`-` decimal integers (for example `-3` on an 8-bit memory writes
  `11111101`). `write_memory_cell` provides the same checked write API.
  Dynamic/associative/multi-dimensional memories, struct/MDA fields and
  VCS memory-browser semantics are **not** implemented.
- **Threads** lists native kernel coroutine processes with ID, name, region,
  partition, conservative state, wait description, last source location and
  step count. `Threads`/`threads` refreshes the view. These are not VCS/UVM
  thread IDs and there is no call-stack browser or thread-scoped watch.
- **Objects** tree finds reachable native `ClassObject` handles from module
  scopes and suspended process locals (including `yield from` nested statement
  generators). Expand an object to inspect its integral fields, width and raw
  bits; double-click or **Edit Field...** updates an existing scalar field.
  Console commands `objects` and `object set ID FIELD VALUE` (ID or a unique
  handle) edit fields in place using width-checked literals, including signed
  negative decimals. Class arrays, nested handles, access control, method
  invocation, randomize state and UVM factory/object semantics are **not**
  implemented.

The native `dve -session FILE` entry point validates a bounded native session
JSON or restricted Tcl-list console script. With a VCD argument and JSON
session it applies the representable subset (waves, zoom, radices); without a
waveform it validates and exits without opening a GUI; console script commands
are not applied to a VCD-only window. It is not a full DVE Tcl session or
simulation-state restore mechanism. See `docs/UTILITIES.md` for exact bounds
and environment variables.

Installed Windows package and VCS/DVE command compatibility have not been
audited for these additions beyond the bounded native tests and audit probes.
