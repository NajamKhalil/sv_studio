# sv_studio

**[Project status (HTML)](STATUS.html)** ·
**[Folder guide](docs/PROJECT_LAYOUT.md)** ·
**[Development handoff](DEVELOPMENT_STATUS.md)**

`sv_studio` is an open-source, dependency-free SystemVerilog simulator. The
project target is full Synopsys VCS behavioral, command-line, and workflow
parity, including a proper native desktop DVE and comprehensive feature
coverage. See [VCS parity requirements](docs/VCS_PARITY.md) for the research
baseline and implementation criteria.

> Status: early alpha. The simulator runs real event-driven simulations, but it
> currently supports only a practical subset of IEEE 1800. A native desktop
> debugger is implemented, but full DVE behavior and visual parity remain goals.
> See [Supported subset](#supported-subset) and
> [Current limitations](#current-limitations).

**Compatibility audit:** [VCS/DVE audit](docs/VCS_DVE_AUDIT.md) identifies
incorrect behavior in accepted constructs as well as missing features.
Passing the current test suite does not establish VCS compatibility.

## Features

- Event-driven kernel with active, nonblocking-assignment (NBA), and timed queues
- Four-state (`0`, `1`, `x`, `z`) logic and Verilog operator semantics
- Hierarchical module elaboration with parameters, ports, and generate blocks
- `initial`, `always`, `always_ff`, `always_comb`, `always_latch`, and `final`
- Blocks, `if`, `case`/`casex`/`casez`, `for`, `while`, `repeat`, `forever`
- Forked processes with `join`, `join_any` and `join_none` (no `wait fork` or
  `disable fork`). See [process-group limits](docs/FORK_JOIN.md).
- Named-event waits/triggers, integral mailboxes and counting semaphores with
  blocking kernel waits. See [synchronization limits](docs/SYNCHRONIZATION.md).
- Limited program blocks with reactive/re-inactive/re-NBA scheduling; clocking
  blocks and complete IEEE regions remain missing. See [scheduling limits](docs/SCHEDULING.md).
- Narrow specify `$setup`/`$hold` timing checks with source-located warnings;
  path delays, SDF and pulse control remain missing. See [timing limits](docs/TIMING.md).
- Continuous assignments and blocking/nonblocking procedural assignments
- One-dimensional dynamic arrays, queues and associative arrays: allocation,
  copying, indexing, container methods and `foreach`.
  See [supported array behavior and limitations](docs/ARRAYS.md).
- Module-scoped integral typedefs, enums, packed structs/unions and member
  access. See [supported user types and limitations](docs/USER_TYPES.md).
- Constant-only packages, qualified constants, module imports and file-local
  compilation-unit imports. See [package limitations](docs/PACKAGES.md).
- Simple interface instances with hierarchical signal access and processes;
  modports and virtual interfaces remain unsupported.
  See [interface limitations](docs/INTERFACES.md).
- Basic class handles, integral fields, inheritance and virtual method
  dispatch. Bounded class-constraint solving for small integral `rand` fields;
  no general solver.
  See [class limitations](docs/CLASSES.md).
  See [randomization limits](docs/RANDOMIZATION.md).
- Built-in `uvm_pkg` test-phase subset with `run_test`, build/connect/run
  callbacks and objections; **not** the complete UVM library.
  See [UVM limitations](docs/UVM.md).
- On-demand module lookup through `-y`, `-v`, and `+libext` in run/compile
  and snapshot workflows. See [library resolution limits](docs/LIBRARIES.md).
- Opt-in `--native` compilation of a checked two-state subset into a real C
  object and standalone executable (external compiler required). `-Mupdate`
  reuses verified native objects/link output; `--native-partition` separates
  supported `initial` processes into object files. HDL parsing remains
  non-incremental; distributed compilation is not supported.
  See [native compilation limits](docs/NATIVE_COMPILATION.md).
- Immediate and clocked concurrent assertions (`|->`, `|=>`, `##N`)
- System tasks: `$display`, `$write`, `$monitor`, `$finish`, `$time`, `$random`,
  `$test$plusargs`, VCD dump tasks, and more
- VCD waveform output
- Preprocessor: `` `define ``, `` `include ``, `` `ifdef ``/`` `ifndef ``/`` `else ``,
  `` `timescale ``, macros with arguments
  - Source-position-aware `` `default_nettype wire/tri/none `` with implicit-net
    elaboration and diagnostics; `` `resetall `` restores wire and default
    timescale state without clearing macros. Includes share directive state;
    separate source files remain separate preprocessing units. Other default
    net types are rejected. Inline directives, complete port/generate scoping,
    and per-instance mixed-timescale simulation remain incomplete.
- VCS-style driver: `vcs` compiles a snapshot, `simv` runs it, and `dve` opens waveforms;
  bounded `vlogan` analysis summaries and `urg` text/JSON coverage reports (see
  [utilities and environment limits](docs/UTILITIES.md)); `vcd2vpd`/`vpd2vcd`
  explicitly report that proprietary VPD conversion is unsupported
- Native debugger Memory/Threads/Objects views and console inspection for
  static memory arrays, kernel coroutine processes and reachable class objects
  (see [DVE controls](docs/DVE_CONTROLS.md)); multi-VCD baseline comparison
  (`wave-compare`, see [waveform comparison](docs/WAVE_COMPARE.md))

## Requirements

**Windows users:** install the standalone application; Python is bundled.
See [installation instructions](docs/INSTALL.md).

**Python package/source development:** Python 3.10 or newer.

The native desktop debugger requires Tkinter/Tk (included with standard Windows
Python installers; Linux distributions may require their `python3-tk` package).

### Native interactive debugger

After installation, open **SV Studio** from the Start Menu or run from any folder:

```bash
svstudio demo -gui=dve
svstudio examples counter-project
vcs -f counter-project/files.f -s tb -o simv
```

The debugger starts before simulation. Select an instance to inspect objects;
double-click signals to add live waveforms. Run, Pause, Step time, and Restart
control the real simulation. Step time is an integer in the design time unit.
The console supports `run [duration]`, `step [duration]`, `stop`, `restart`,
`time`, `get <signal>`, `add <signal>`, force/deposit/release, source/time/signal
breakpoints, markers, search, radix/bus/virtual waves, groups, native JSON
sessions, `memory list|show|get|set`, `threads`, `objects` and
`object set ID FIELD VALUE`; it is a restricted native command subset, not a
full UCLI/Tcl shell. The source pane has a line gutter, clickable breakpoints
and source-stepped statement highlighting. Post-processing supports VCD, signal
selection, zoom, markers, value history and one-to-many VCD comparison. Native
VPD/FSDB/FST readers are not implemented; `dve -session` validates a bounded
native JSON/console-script subset (see [utilities](docs/UTILITIES.md)).

## Quick start

Run the installed counter example from any directory:

```bash
svstudio demo
```

Expected output:

```text
count=6 at time=72
assertions: 7 passed, 0 failed
```

Create your own project, compile it, and run its generated simulator:

```bash
svstudio examples counter-project
cd counter-project
vcs -f files.f -s tb -o simv
# Windows:
.\simv.cmd
# Python package installation on Linux/macOS:
./simv
```

The installed commands are `svstudio`, `vcs`, `simv`, `dve`, `vlogan`, `urg`,
`vcd2vpd`, and `vpd2vcd` (the last two intentionally report that VPD
conversion is unsupported). The Windows installer handles PATH, desktop
shortcuts, runtime and uninstall. The Python wheel also supplies these commands
in Python's Scripts/bin directory.

```bash
svstudio run tb.sv -s tb
vcs -sverilog -full64 -debug_all -f files.f -s tb -o simv -timescale=1ns/1ps
./simv +TESTCASE=smoke -vcd waves.vcd        # Windows: simv.cmd
./simv -gui=dve                              # launch the native debugger
dve -vcd waves.vcd                           # open a native waveform window
```

Run `svstudio --help` for the full option list and `svstudio doctor --desktop`
to verify the runtime, resources and native desktop.

## Helper script (VCS-style flow)

`scripts/sim.sh` uses the same command shape as a VCS flow, so switching tools
does not require rewriting your compile script. It accepts the common VCS
switches (`-sverilog`, `-full64`, `-debug_all`, `-timescale=...`,
`+define+...`, `+incdir+...`, `+vcs+lic+wait`) and runs the generated `simv`
with familiar runtime options such as `-gui=dve` and `-ucli -i dump.tcl`.
It defaults to the bundled adder example. If the file is not executable, invoke
it with `bash scripts/sim.sh`.

```bash
./scripts/sim.sh clean    # remove generated artefacts
./scripts/sim.sh build    # compile a simv snapshot only
./scripts/sim.sh simple   # compile and run (default)
./scripts/sim.sh dump     # compile, run with UCLI dump, open DVE-style GUI
./scripts/sim.sh gui      # compile and run with -gui=dve
```

Useful environment overrides:

```bash
PYTHON=python3 TOP=tb FILELIST=files.f OUTPUT=simv LOG=sim.log \
TIMESCALE=1ns/1ps DEFINES="+define+RTL_SIM +define+DELAY=0.0" \
INCDIRS="+incdir+rtl/include" ./scripts/sim.sh simple
```

Launch the native debugger or open VCD waveforms:

```bash
./simv -gui=dve                  # interactively simulate in the native debugger
./simv -ucli -i scripts/dump.tcl # write waves.vcd from a UCLI script
dve -vcd waves.vcd               # open that VCD in the native waveform window
```

On Windows, run the script from Git Bash or WSL, or use the equivalent
`python -m svstudio ...` commands shown in [Quick start](#quick-start).

<details>
<summary>scripts/sim.sh</summary>

```bash
#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# sv_studio simulation helper - accepts the same VCS-style command shape as a
# commercial flow, so switching tools needs no script rewrite.
#
#   ./scripts/sim.sh clean    remove generated artefacts
#   ./scripts/sim.sh build    compile a snapshot, do not run
#   ./scripts/sim.sh simple   compile and run (default)
#   ./scripts/sim.sh dump     compile, run with UCLI dump, open DVE-style GUI
#   ./scripts/sim.sh gui      compile and run with -gui=dve
#
# Override PYTHON, TOP, FILELIST, OUTPUT, LOG, VCD, VPD, UCLI_SCRIPT,
# TIMESCALE, DEFINES or INCDIRS through the environment. Extra arguments after
# the mode are passed to the generated simulator (for example `+NAME=17`).
# ---------------------------------------------------------------------------
set -euo pipefail

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  PYTHON="python"
fi

TOP="${TOP:-adder_tb}"
FILELIST="${FILELIST:-examples/adder.f}"
OUTPUT="${OUTPUT:-simv}"
LOG="${LOG:-sim.log}"
VCD="${VCD:-waves.vcd}"
VPD="${VPD:-waves.vpd}"
UCLI_SCRIPT="${UCLI_SCRIPT:-scripts/dump.tcl}"
HTML="${HTML:-waves.html}"
TIMESCALE="${TIMESCALE:-1ns/1ps}"
DEFINES="${DEFINES:-+define+RTL_SIM +define+DELAY=0.0 +define+MPS_ONLY}"
INCDIRS="${INCDIRS:-+incdir+examples}"

# ---------------------------------------------------------------------------
# Required function: clean generated files from compilation and runtime.
# ---------------------------------------------------------------------------
cleaning_func() {
  rm -rf ./simv ./simv.cmd ./simv.svstudio.json
  rm -rf ./ucli.key ./.restartSimSession.tcl.old
  rm -rf ./csrc/ ./simv.daidir/ ./simv.vdb/ ./inter.vpd ./DVEfiles/
  rm -rf ./work/ ./transcript ./vsim.wlf ./jgproject
  rm -rf ./.synopsys_dve_rebuild.tcl
  rm -rf ./sim.log ./core.*
  rm -rf ./waves.vcd ./waves.vpd ./waves.html
  rm -rf ./wavedump.vcd ./wavedump.vpd ./wavedump.html
  rm -rf ./examples/adder.vcd ./examples/adder_gui.html
  rm -rf ./build/ ./dist/ ./sv_studio.egg-info/
  echo "!! Files and directories created during compilation and runtime cleaned !!"
}

# ---------------------------------------------------------------------------
# Main code
# ---------------------------------------------------------------------------
compile_func() {
  local -a define_args=()
  local -a incdir_args=()
  read -r -a define_args <<< "$DEFINES"
  read -r -a incdir_args <<< "$INCDIRS"

  "$PYTHON" -m svstudio vcs \
    -sverilog \
    -full64 \
    -debug_all \
    -f "$FILELIST" \
    -s "$TOP" \
    -o "$OUTPUT" \
    -l "$LOG" \
    -timescale="$TIMESCALE" \
    "${incdir_args[@]}" \
    "${define_args[@]}" \
    +vcs+lic+wait \
    --stats \
    --assert-exit
}

run_func() {
  "$PYTHON" "$OUTPUT" "$@"
}

dve_func() {
  "$PYTHON" -m svstudio dve -vpd "$VPD"
}

mode="${1:-simple}"
shift || true

case "$mode" in
  clean)
    cleaning_func
    ;;
  build)
    cleaning_func
    compile_func
    ;;
  dump)
    cleaning_func
    compile_func
    run_func -ucli -i "$UCLI_SCRIPT"
    dve_func
    ;;
  gui)
    cleaning_func
    compile_func
    run_func -gui=dve
    ;;
  simple | run | "")
    cleaning_func
    compile_func
    run_func "$@"
    ;;
  *)
    echo "usage: $0 {clean|build|simple|dump|gui} [runtime args...]" >&2
    exit 2
    ;;
esac
```

</details>

## Command line options

### Compile

| Option | Meaning |
| --- | --- |
| `-f <file>` / `--filelist <file>` | Read a VCS-style file list, including nested `-f` files |
| `-s <module>` / `--top <module>` | Select the top-level module |
| `-o <name>` / `--output <name>` | Generated simulator name (default `simv`) |
| `-l <file>` / `--log <file>` | Write messages to a log file |
| `-P NAME=VALUE` | Override a parameter by name |
| `+incdir+dir1+dir2` | Add include search paths |
| `+define+NAME=VALUE` | Define preprocessor macros |
| `-timescale 1ns/1ps` / `-timescale=1ns/1ps` | Set the default timescale |
| `-sverilog`, `-full64`, `-debug_all`, `-kdb`, `-ntb`, `-lca` | Accepted and ignored for VCS command compatibility |

### Runtime

| Option | Meaning |
| --- | --- |
| `-vcd <file>` / `-vpd <file>` | Write a VCD waveform |
| `-gui[=dve]` | Open the native interactive debugger |
| `-ucli -i <script.tcl>` | Apply a minimal VCS UCLI dump script |
| `-max_time <n>` | Stop after `n` time units |
| `-seed <n>` | Seed `$random` / `$urandom` |
| `+NAME[=VALUE]` | Plus argument readable with `$test$plusargs` |
| `-R` / `--run` | Run immediately after `vcs` compiles |
| `--stats` | Print assertion pass/fail counts |
| `--assert-exit` | Exit non-zero if an assertion fails |

## Using it as a library

```python
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel

compilation = compile_sources(
    CompilationOptions(files=["tb.sv"], top="tb")
)
kernel = Kernel(compilation.design, options={"max_time": 1000})
exit_code = kernel.run()
```

`compilation.design.signal_by_path("tb.dut.count").value` returns the final
four-state value of a signal.

## Project layout

```text
svstudio/
  ast.py            AST node definitions and walkers
  lexer.py          tokenisation with source locations
  preprocessor.py   macros, includes, conditionals, timescales
  parser.py         recursive-descent parser
  elaboration.py    instance tree, parameters, ports, generate expansion
  logic.py          4-state values and operators
  signals.py        driven signals with change notification
  context.py        lexical scopes and hierarchical name lookup
  expressions.py    expression evaluation and lvalue writes
  statements.py     procedural statement coroutines and processes
  kernel.py         delta cycles, NBA region, and timed event wheel
  assertions.py     immediate and sampled concurrent assertions
  system_tasks.py   $display, $finish, $time, plusargs, file I/O
  vcd.py            VCD writer
  desktop.py        native Tk desktop debugger and waveform window
  waveform.py       hierarchical VCD reader
  gui.py            legacy HTML exporter (not used by CLI GUI commands)
  compiler.py       preprocess -> lex -> parse -> elaborate pipeline
  cli.py            svstudio / vcs / simv / dve command line drivers
tests/              unittest suite
examples/           small runnable design and testbench
```

## Supported subset

The parser and elaborator currently cover:

- `module` declarations with ANSI and non-ANSI-style ports, parameter ports,
  `parameter` and `localparam`
- Net/variable declarations: `wire`, `reg`, `logic`, `bit`, `integer`, `time`,
  `real` (stored as vectors), with ranges and signedness
- `assign`, procedural blocks, functions/tasks, `generate`/`endgenerate`,
  `generate for`, `generate if`, and module instances
- Expressions: literals, identifiers, selects/slices, concatenation,
  replication, unary/binary/ternary operators, casts, and function/system calls
- Assertions: `assert`, `assume`, `cover`, and `restrict`, immediate or
  `property (@(posedge clk) ...)`

## Current limitations

This is an alpha implementation. Notable gaps include:

- No synthesis, linting, or formal verification
- Full interfaces and class semantics, complete UVM, general constrained randomization, and
  most advanced SVA are not implemented
- Real/floating-point arithmetic is approximated with integer vectors
- Generate `case` and unresolved branch labels are simplified
- Multiple drivers on variables are not diagnosed like a commercial LRM tool
- Timing checks, specify blocks, and backannotation are ignored
- The `simv` snapshot stores source paths and options, then re-elaborates at
  startup; it is not a compiled native binary

Contributions that close these gaps are very welcome.

## Development

```bash
python -m unittest discover -s tests -v
```

The suite includes data-driven golden regressions in
`tests/regression_cases.py`: each case compiles and simulates a small
SystemVerilog program end-to-end and compares its complete output (or assertion
statistics) with a checked-in expectation. CI runs the same suite on Linux and
Windows with Python 3.10–3.12.

On Windows, use the full path to your Python interpreter if `python` is not on
`PATH`. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.

## License

Apache License 2.0. See [LICENSE](LICENSE).
