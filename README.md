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
- VCS-style driver: `vcs` compiles a snapshot and `simv` runs it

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
`svstudio`, `vcs`, and `simv` are available:

```bash
svstudio run tb.sv -s tb
vcs -f files.f -s tb -o simv
simv +TESTCASE=smoke --vcd waves.vcd
```

Run `python -m svstudio --help` for the full option list.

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
| `-timescale 1ns/1ps` | Set the default timescale |

### Runtime

| Option | Meaning |
| --- | --- |
| `-vcd <file>` | Write a VCD waveform |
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
  compiler.py       preprocess -> lex -> parse -> elaborate pipeline
  cli.py            svstudio / vcs / simv command line drivers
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
