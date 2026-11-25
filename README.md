# sv_studio

`sv_studio` is an open-source, dependency-free SystemVerilog simulator. The
project goal is to provide a usable, extensible alternative to Synopsys VCS for
learning, small designs, CI smoke tests, and HDL tooling experiments.

> Status: early alpha. The simulator runs real event-driven simulations, but it
> intentionally supports a practical subset of IEEE 1800 rather than the full
> language. See [Supported subset](#supported-subset) and
> [Current limitations](#current-limitations).

## Features

- Event-driven kernel with active, nonblocking-assignment (NBA), and timed queues
- Four-state (`0`, `1`, `x`, `z`) logic and Verilog operator semantics
- Hierarchical module elaboration with parameters, ports, and generate blocks
- `initial`, `always`, `always_ff`, `always_comb`, `always_latch`, and `final`
- Blocks, `if`, `case`/`casex`/`casez`, `for`, `while`, `repeat`, `forever`
- Continuous assignments and blocking/nonblocking procedural assignments
- Immediate and clocked concurrent assertions (`|->`, `|=>`, `##N`)
- System tasks: `$display`, `$write`, `$monitor`, `$finish`, `$time`, `$random`,
  `$test$plusargs`, VCD dump tasks, and more
- VCD waveform output
- Preprocessor: `` `define ``, `` `include ``, `` `ifdef ``/`` `ifndef ``/`` `else ``,
  `` `timescale ``, macros with arguments
- VCS-style driver: `vcs` compiles a snapshot, `simv` runs it, and `dve` opens waveforms

## Requirements

Python 3.10 or newer. No third-party packages are required.

## Quick start

Run the bundled counter example directly:

```bash
python -m svstudio run -f examples/files.f -s tb --stats
```

Expected output:

```text
count=6 at time=72
assertions: 7 passed, 0 failed
```

Compile first, then run the generated simulator:

```bash
python -m svstudio vcs -f examples/files.f -s tb -o simv
python simv                 # Windows: simv.cmd
```

After installing the package with `pip install .`, the console commands
`svstudio`, `vcs`, `simv`, and `dve` are available:

```bash
svstudio run tb.sv -s tb
vcs -sverilog -full64 -debug_all -f files.f -s tb -o simv -timescale=1ns/1ps
./simv +TESTCASE=smoke -vcd waves.vcd        # Windows: simv.cmd
./simv -gui=dve                              # generate/open the HTML waveform
dve -vpd waves.vpd                           # open a dumped waveform
```

Run `python -m svstudio --help` for the full option list.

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

The GUI and dump modes both produce HTML waveform viewers:

```bash
./simv -gui=dve                  # simulate and open the waveform GUI
./simv -ucli -i scripts/dump.tcl # write waves.vcd from a UCLI script
dve -vpd waves.vpd               # open that VCD as a waveform GUI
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
| `-gui[=dve\|verdi]` | Generate and open an HTML waveform GUI |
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
  gui.py            self-contained HTML waveform viewer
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
- Interfaces, classes, UVM, constrained randomization, and most advanced SVA
  are not implemented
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
