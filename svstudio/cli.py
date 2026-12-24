"""Command line drivers: ``svstudio``, ``vcs`` and ``simv`` compatibility flow.

The compile step writes a small JSON snapshot next to the generated simulator.
The snapshot records the source files and options; ``simv`` re-elaborates the
design on startup, which keeps the executable portable across machines that
have sv_studio installed while still giving VCS-like ``vcs``/``simv`` usage.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, TextIO

from . import __version__
from .compiler import CompilationOptions, compile_sources
from .diagnostics import DiagnosticBag
from .environment import EnvironmentConfigError, apply_environment
from .kernel import Kernel

SNAPSHOT_SUFFIX = ".svstudio.json"
SOURCE_SUFFIXES = (".sv", ".v", ".svh", ".vh", ".vhd", ".vhdl")
# Common VCS switches that do not change this simulator's behaviour. Accepting
# them lets the same compile script drive VCS and sv_studio.
IGNORED_FLAGS = frozenset((
    "-sverilog", "-full64", "-debug_all", "-debug_acc+all", "-debug_pp",
    "-kdb", "-ntb", "-lca", "-licwait", "-assert", "-diag",
    "-ucli", "--ucli", "+vcs+lic+wait", "+vcs+lic+wait+10",
))

HELP = """sv_studio {version} - open-source SystemVerilog simulator

Usage:
  svstudio desktop                     Open the native desktop application
  svstudio demo [-gui=dve]              Run the installed counter example
  svstudio examples <directory>         Copy examples into a new project
  svstudio dashboard                    Open the live VCS/DVE feature dashboard
  svstudio coverage-merge <out> <db> <db>...  Merge compatible svstudio coverage JSON
  svstudio wave-compare <ref.vcd> <actual.vcd> [<other.vcd>...] [--signal n] [--start n] [--end n] [--report file]
                                       Compare VCD traces against a baseline and print a difference report
  svstudio doctor [--desktop]           Check the installed runtime and resources
  svstudio benchmark [options]         Run correctness-gated performance microbenchmarks
  vcs [VCS-style options] <file>...      Compile to a VCS-style simv executable
  ./simv [runtime options]               Run a previously compiled snapshot
  dve -vpd <waveform>                    Open a waveform GUI
  dve -session <file> [waveform.vcd]     Validate a bounded native DVE session and open an optional VCD
  vlogan [options] <file>...             Analyze/elaborate sources and write a native analysis summary
  urg [options] <db-or-dir>              Render a text/JSON coverage report from svstudio coverage JSON
  vcd2vpd / vpd2vcd                      Explicitly unsupported: proprietary VPD conversion is not implemented
  svstudio run [options] <file>...       Compile and simulate immediately
  svstudio <file>...                     Same as `svstudio run`

Compile options:
  -f, --filelist <file>    Read a Verilog/VCS style file list (may be nested)
  -s, --top <module>       Top-level module name
  -o, --output <name>      Generated simulator name (default: simv)
  -l, --log <file>         Write compile/simulation messages to a log file
  -P, --param NAME=VALUE   Override a top-level parameter (NOT PLI/VPI table file)
  -pvalue+NAME=VALUE+...   VCS-style parameter override syntax
  -sv_lib <path>           Load a DPI-C shared library (int input/return subset)
  --protect-key NAME=PEM   Authorized SVStudio IEEE 1735 v1 key (required again by simv)
  -cm line+tgl             Source-kernel line/toggle coverage subset
  --coverage-db <file>     Write svstudio JSON coverage (not a VCS VDB)
  +incdir+dir1+dir2        Add include search directories
  +define+NAME[=VALUE]     Define preprocessor macros
  -y <directory>           Search module-name files on demand
  -v <file>                Search modules in a library source file
  +libext+.v+.sv           File suffixes for -y (default: .v)
  -timescale <unit>/<prec> Set the default timescale (also `-timescale=...`)
  -sverilog, -full64, -debug_all, -kdb, -ntb, -lca
                           Accepted and ignored for VCS compatibility

Runtime options:
  -xprop[=tmerge|xmerge|vmerge]  Conditional X propagation (checked blocking subset)
  --sdc <file>             Check SDC create_clock periods (nanoseconds; subset)
  --upf <file>             Apply a strict low-power UPF subset (not IEEE 1801)
  --save-state <file>      Write a deterministic replay checkpoint after the run
  --restore-state <file>   Replay/verify a checkpoint, then continue (source kernel)
  --partitions <n>         Deterministic partitioned simulation lanes (source kernel; batches only)
  -vcd, --vcd <file>       Write a VCD waveform (alias: -vpd)
  -gui[=dve]               Open the native interactive simulation debugger
  -ucli -i <script.tcl>    Apply a minimal UCLI dump script
  -max_time, --max-time <n> Stop after n time units
  -seed <n>                Random seed for $random/$urandom
  +NAME[=VALUE]            Plus argument visible to $test$plusargs
  -R, --run                Run immediately after `vcs` compiles
  --native                 Compile checked two-state subset to C/object/native executable
  --cc <compiler>          C compiler path for --native (zig/clang/gcc)
  -Mupdate                 Reuse unchanged native object/executable (--native only)
  --native-partition       Compile each supported initial process separately (--native only)
  --stats                  Print assertion statistics
  --assert-exit            Exit non-zero when an assertion fails
  -h, --help               Show this help
  --version                Show the version
""".format(version=__version__)


class CliError(Exception):
    """Raised for invalid command-line usage."""


@dataclass
class CliConfig:
    files: list[str] = field(default_factory=list)
    defines: dict[str, str] = field(default_factory=dict)
    include_dirs: list[str] = field(default_factory=list)
    libraries: list[tuple[str, str]] = field(default_factory=list)
    libext: list[str] = field(default_factory=list)
    top: str | None = None
    params: dict[str | int, int] = field(default_factory=dict)
    timescale: tuple[int, str, int, str] | None = None
    output: str = "simv"
    log: str | None = None
    vcd: str | None = None
    max_time: float | None = None
    seed: int = 1
    plusargs: set[str] = field(default_factory=set)
    run_after_compile: bool = False
    stats: bool = False
    assert_exit: bool = False
    snapshot: str | None = None
    gui: bool = False
    ucli_script: str | None = None
    native: bool = False
    cc: str | None = None
    incremental: bool = False
    native_partition: bool = False
    dpi_libraries: list[str] = field(default_factory=list)
    protected_keys: dict[str, str] = field(default_factory=dict)
    coverage_modes: set[str] = field(default_factory=set)
    coverage_db: str | None = None
    xprop: str = "vmerge"
    xprop_explicit: bool = False
    sdc_files: list[str] = field(default_factory=list)
    upf_files: list[str] = field(default_factory=list)
    save_state: str | None = None
    restore_state: str | None = None
    partition_count: int = 1
    work: str | None = None


class Tee:
    """A minimal file-like object that writes to several streams."""

    def __init__(self, *streams: TextIO):
        self.streams = list(streams)

    def write(self, text: str) -> int:
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


def _parse_int(text: str, what: str) -> int:
    try:
        return int(text, 0)
    except ValueError as exc:
        raise CliError(f"invalid {what}: {text!r}") from exc


def _parse_timescale(text: str) -> tuple[int, str, int, str]:
    match = re.fullmatch(r"\s*(\d+)\s*(s|ms|us|ns|ps|fs)\s*/\s*(\d+)\s*(s|ms|us|ns|ps|fs)\s*", text)
    if not match:
        raise CliError(f"invalid timescale: {text!r}")
    return int(match.group(1)), match.group(2), int(match.group(3)), match.group(4)


def _read_filelist(path: str | Path, seen: set[Path] | None = None) -> list[str]:
    """Read a file list, expanding nested ``-f`` entries."""
    file = Path(path).resolve()
    seen = seen if seen is not None else set()
    if file in seen:
        return []
    seen.add(file)
    if not file.is_file():
        raise CliError(f"file list not found: {path}")
    tokens: list[str] = []
    for raw in file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or line.startswith("#"):
            continue
        nested = re.match(r"^-[fF]\s+(.+)$", line)
        if nested:
            nested_path = Path(nested.group(1))
            if not nested_path.is_absolute():
                nested_path = file.parent / nested_path
            tokens.extend(_read_filelist(nested_path, seen))
            continue
        library = re.match(r"^(-y|-v)\s+(.+)$", line)
        if library:
            candidate = Path(library.group(2).strip())
            if not candidate.is_absolute():
                candidate = file.parent / candidate
            tokens.extend([library.group(1), str(candidate.resolve())])
            continue
        if (
            not line.startswith("-")
            and not line.startswith("+")
            and Path(line).suffix.lower() in SOURCE_SUFFIXES
            and not Path(line).is_absolute()
        ):
            line = str((file.parent / line).resolve())
        tokens.append(line)
    return tokens


def parse_options(argv: Iterable[str], *, allow_work: bool = False) -> CliConfig:
    """Parse a mixture of svstudio and VCS-style options.

    ``-work`` is accepted only by bounded utility entry points such as
    ``vlogan``; compile/simulation commands reject it instead of ignoring it.
    """
    cfg = CliConfig()
    queue = list(argv)
    index = 0

    def next_value(option: str) -> str:
        nonlocal index
        if index + 1 >= len(queue):
            raise CliError(f"missing value for {option}")
        index += 1
        return queue[index]

    while index < len(queue):
        token = queue[index]
        if token in IGNORED_FLAGS:
            index += 1
            continue
        if token in ("-h", "--help"):
            cfg.files.append("--help-requested")
        elif token == "--version":
            cfg.files.append("--version-requested")
        elif token in ("-f", "-F", "--filelist"):
            expanded = _read_filelist(next_value(token))
            start = index - 1
            queue[start : index + 1] = expanded
            index = start
            continue
        elif token.startswith("-f=") or token.startswith("-F="):
            expanded = _read_filelist(token.split("=", 1)[1])
            queue[index : index + 1] = expanded
            continue
        elif token in ("-s", "--top", "-top"):
            cfg.top = next_value(token)
        elif token.startswith("-top="):
            cfg.top = token.split("=", 1)[1]
        elif token in ("-o", "--output"):
            cfg.output = next_value(token)
        elif token.startswith("-o=") or token.startswith("--output="):
            cfg.output = token.split("=", 1)[1]
        elif token in ("-l", "--log"):
            cfg.log = next_value(token)
        elif token in ("-P", "-p", "--param"):
            assignment = next_value(token)
            if token in ("-P",) and "=" not in assignment:
                raise CliError(
                    "PLI/ACC/VPI table files via -P <file> are unsupported; "
                    "use -P NAME=VALUE (or -pvalue+NAME=VALUE) for parameter overrides")
            key, value = parse_param(assignment)
            cfg.params[key] = value
        elif token.startswith("--param=") or token.startswith("-P="):
            key, value = parse_param(token.split("=", 1)[1])
            cfg.params[key] = value
        elif token.startswith("-pvalue+"):
            for item in token[len("-pvalue+") :].split("+"):
                if not item:
                    continue
                key, value = parse_param(item)
                cfg.params[key] = value
        elif token in ("-sv_lib", "--dpi-lib"):
            cfg.dpi_libraries.append(next_value(token))
        elif token.startswith(("-sv_lib=", "--dpi-lib=")):
            cfg.dpi_libraries.append(token.split("=", 1)[1])
        elif token == "--protect-key":
            key, sep, path = next_value(token).partition("=")
            if not sep or not key or not path:
                raise CliError("--protect-key requires NAME=PEM_FILE")
            cfg.protected_keys[key] = path
        elif token == "-cm":
            modes = set(next_value(token).split("+"))
            if not modes or not modes <= {"line", "tgl"}:
                raise CliError("-cm currently supports only line+tgl; cond/branch/FSM are not implemented")
            cfg.coverage_modes |= modes
        elif token.startswith("-cm="):
            modes = set(token[4:].split("+"))
            if not modes or not modes <= {"line", "tgl"}:
                raise CliError("-cm currently supports only line+tgl; cond/branch/FSM are not implemented")
            cfg.coverage_modes |= modes
        elif token == "--coverage-db":
            cfg.coverage_db = next_value(token)
        elif token.startswith("--coverage-db="):
            cfg.coverage_db = token.split("=", 1)[1]
        elif token.startswith("--protect-key="):
            key, sep, path = token[len("--protect-key="):].partition("=")
            if not sep or not key or not path:
                raise CliError("--protect-key requires NAME=PEM_FILE")
            cfg.protected_keys[key] = path
        elif token == "--sdc":
            cfg.sdc_files.append(next_value(token))
        elif token.startswith("--sdc="):
            cfg.sdc_files.append(token.split("=", 1)[1])
        elif token == "--upf":
            cfg.upf_files.append(next_value(token))
        elif token.startswith("--upf="):
            cfg.upf_files.append(token.split("=", 1)[1])
        elif token == "--save-state":
            cfg.save_state = next_value(token)
        elif token.startswith("--save-state="):
            cfg.save_state = token.split("=", 1)[1]
        elif token == "--restore-state":
            cfg.restore_state = next_value(token)
        elif token.startswith("--restore-state="):
            cfg.restore_state = token.split("=", 1)[1]
        elif token == "--partitions":
            cfg.partition_count = _parse_int(next_value(token), "--partitions")
            if cfg.partition_count < 1:
                raise CliError("--partitions must be a positive integer")
        elif token.startswith("--partitions="):
            cfg.partition_count = _parse_int(token.split("=", 1)[1], "--partitions")
            if cfg.partition_count < 1:
                raise CliError("--partitions must be a positive integer")
        elif token == "-xprop" or token.startswith("-xprop="):
            cfg.xprop_explicit = True
            cfg.xprop = token.split("=", 1)[1] if "=" in token else "tmerge"
            if cfg.xprop not in ("tmerge", "xmerge", "vmerge"):
                raise CliError("-xprop requires tmerge, xmerge or vmerge; config files unsupported")
        elif token in ("-timescale", "--timescale"):
            cfg.timescale = _parse_timescale(next_value(token))
        elif token.startswith(("--timescale=", "-timescale=")):
            cfg.timescale = _parse_timescale(token.split("=", 1)[1])
        elif token in ("-vcd", "--vcd"):
            cfg.vcd = next_value(token)
        elif token.startswith("--vcd="):
            cfg.vcd = token.split("=", 1)[1]
        elif token in ("-vpd", "--vpd"):
            cfg.vcd = next_value(token)
        elif token.startswith(("-vpd=", "--vpd=")):
            cfg.vcd = token.split("=", 1)[1]
        elif token in ("-gui", "--gui") or token.startswith(("-gui=", "--gui=")):
            if "=" in token and token.split("=", 1)[1] != "dve":
                raise CliError("only the native DVE-style debugger is implemented; use -gui=dve")
            cfg.gui = True
        elif token in ("-i", "--ucli-script", "-ucli-script"):
            cfg.ucli_script = next_value(token)
        elif token.startswith(("--ucli-script=", "-ucli-script=")):
            cfg.ucli_script = token.split("=", 1)[1]
        elif token in ("-max_time", "--max-time", "-max-time"):
            cfg.max_time = float(_parse_int(next_value(token), "max time"))
        elif token.startswith("--max-time="):
            cfg.max_time = float(_parse_int(token.split("=", 1)[1], "max time"))
        elif token == "-seed":
            cfg.seed = _parse_int(next_value(token), "seed")
        elif token.startswith("--seed="):
            cfg.seed = _parse_int(token.split("=", 1)[1], "seed")
        elif token in ("-R", "--run"):
            cfg.run_after_compile = True
        elif token == "--native":
            cfg.native = True
        elif token == "--cc":
            cfg.cc = next_value(token)
        elif token == "-Mupdate":
            cfg.incremental = True
        elif token == "--native-partition":
            cfg.native_partition = True
        elif token == "--stats":
            cfg.stats = True
        elif token == "--assert-exit":
            cfg.assert_exit = True
        elif token == "--snapshot":
            cfg.snapshot = next_value(token)
        elif token.startswith("--snapshot="):
            cfg.snapshot = token.split("=", 1)[1]
        elif allow_work and token in ("-work", "--work"):
            cfg.work = next_value(token)
        elif allow_work and token.startswith(("-work=", "--work=")):
            cfg.work = token.split("=", 1)[1]
            if not cfg.work:
                raise CliError("-work requires a library name")
        elif token.startswith("+incdir+"):
            cfg.include_dirs.extend(part for part in token[len("+incdir+") :].split("+") if part)
        elif token in ("-y", "-v"):
            cfg.libraries.append((token, next_value(token)))
        elif token.startswith("+libext+"):
            extensions = token[len("+libext+") :].split("+")
            if not extensions or any(not ext.startswith(".") or len(ext) < 2
                                     or "/" in ext or "\\" in ext for ext in extensions):
                raise CliError(f"invalid +libext specification: {token}")
            cfg.libext.extend(extensions)
        elif token.startswith("+define+"):
            for definition in token[len("+define+") :].split("+"):
                if not definition:
                    continue
                name, sep, value = definition.partition("=")
                cfg.defines[name] = value if sep else "1"
        elif token in ("+sdf_verbose", "+sdf_nocheck_celltype", "+pulse_e", "+pulse_r"):
            raise CliError(f"{token} requires SDF/pulse support, which is not implemented")
        elif token.startswith("+"):
            arg = token[1:]
            cfg.plusargs.add(arg)
            if arg.startswith("ntb_random_seed="):
                cfg.seed = _parse_int(arg.split("=", 1)[1], "ntb_random_seed")
            elif arg.startswith("ntb_random_seed+"):
                cfg.seed = _parse_int(arg.split("+", 1)[1], "ntb_random_seed")
        elif token.startswith("-"):
            raise CliError(f"unknown option: {token}")
        else:
            cfg.files.append(token)
        index += 1
    if cfg.cc and not cfg.native:
        raise CliError("--cc requires --native")
    if cfg.incremental and not cfg.native:
        raise CliError("-Mupdate requires --native; snapshot compilation is not incremental")
    if cfg.native_partition and not cfg.native:
        raise CliError("--native-partition requires --native")
    if cfg.coverage_db and not cfg.coverage_modes:
        raise CliError("--coverage-db requires -cm line or -cm tgl")
    try:
        apply_environment(cfg)
    except EnvironmentConfigError as exc:
        raise CliError(str(exc)) from exc
    return cfg


def parse_param(assignment: str) -> tuple[str | int, int]:
    name, sep, value = assignment.partition("=")
    if not sep:
        raise CliError(f"parameter override must be NAME=VALUE: {assignment!r}")
    number = _parse_int(value, "parameter value")
    if name.isdigit():
        return int(name), number
    return name, number


def compilation_options(cfg: CliConfig) -> CompilationOptions:
    return CompilationOptions(
        files=list(cfg.files),
        defines=dict(cfg.defines),
        include_dirs=list(cfg.include_dirs),
        libraries=list(cfg.libraries),
        extensions=list(cfg.libext),
        top=cfg.top,
        params=dict(cfg.params),
        timescale=cfg.timescale,
        protected_keys=dict(cfg.protected_keys),
    )


def kernel_options(cfg: CliConfig) -> dict:
    options: dict = {"seed": cfg.seed, "plusargs": set(cfg.plusargs),
                     "xprop": cfg.xprop,
                     "sdc_files": list(cfg.sdc_files),
                     "upf_files": list(cfg.upf_files),
                     "partition_count": cfg.partition_count,
                     "dpi_libraries": list(cfg.dpi_libraries),
                     "coverage_modes": sorted(cfg.coverage_modes)}
    if cfg.vcd:
        options["vcd"] = cfg.vcd
    if cfg.max_time is not None:
        options["max_time"] = cfg.max_time
    if cfg.save_state:
        options["save_state"] = cfg.save_state
        options["save_state_snapshot"] = snapshot_data(cfg)
    return options


def make_output(cfg: CliConfig) -> Tee | TextIO:
    if not cfg.log:
        return sys.stdout
    log = Path(cfg.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    return Tee(sys.stdout, log.open("w", encoding="utf-8"))


def report_diagnostics(bag: DiagnosticBag, stream: TextIO) -> None:
    for diag in bag.items:
        stream.write(diag.format() + "\n")
    stream.flush()


def compile_design(cfg: CliConfig, stream: TextIO):
    diag = DiagnosticBag()
    try:
        compilation = compile_sources(compilation_options(cfg), diag)
        if cfg.sdc_files:
            from .sdc import read_clocks
            read_clocks(cfg.sdc_files, compilation.design)
        if cfg.upf_files:
            from .power import read_power_intent
            read_power_intent(cfg.upf_files, compilation.design)
        return compilation
    except Exception as exc:
        report_diagnostics(diag, stream)
        if not diag.has_errors():
            stream.write(f"error: {exc}\n")
        return None


def simulate(cfg: CliConfig, stream: TextIO) -> int:
    if cfg.vcd and Path(cfg.vcd).suffix.lower() in (".vpd", ".fsdb", ".fst"):
        stream.write("error: native VPD/FSDB/FST dump output is not implemented; use a .vcd path\n")
        return 2
    checkpoint = None
    if cfg.restore_state:
        from .state import StateError, read_state

        try:
            checkpoint = read_state(cfg.restore_state)
            replay_cfg = config_from_snapshot_data(checkpoint["snapshot"])
        except (CliError, StateError) as exc:
            stream.write(f"error: {exc}\n")
            return 2
        replay_cfg.log = cfg.log
        replay_cfg.output = cfg.output
        replay_cfg.save_state = cfg.save_state
        cfg = replay_cfg
    compilation = compile_design(cfg, stream)
    if compilation is None:
        return 1
    report_diagnostics(compilation.diag, stream)
    try:
        kernel = Kernel(compilation.design, options=kernel_options(cfg), stdout=stream, diag=compilation.diag)
    except ValueError as exc:
        stream.write(f"error: {exc}\n")
        return 1
    if checkpoint is None:
        code = kernel.run()
    else:
        from .state import StateError, verify_state

        try:
            while kernel.advance(until_fs=checkpoint["time_fs"]):
                pass
            if kernel.exit_code or kernel.finish_requested:
                raise StateError("checkpoint time was not reached cleanly")
            verify_state(kernel, checkpoint)
        except (RuntimeError, StateError) as exc:
            kernel.close()
            stream.write(f"error: {exc}\n")
            return 1
        stream.write(f"checkpoint: replayed and verified {checkpoint['time_fs']} fs\n")
        kernel.finished = False
        kernel.finish_requested = False
        kernel.max_time_fs = None
        code = kernel.run()
    if cfg.save_state and kernel.saved_state is not None:
        from .state import write_state

        try:
            write_state(cfg.save_state, kernel.saved_state)
        except OSError as exc:
            stream.write(f"error: cannot write checkpoint {cfg.save_state!r}: {exc}\n")
            return 1
    if kernel.functional_coverage.groups:
        try:
            kernel.functional_coverage.write("functional_coverage.svstudio.json")
        except OSError as exc:
            stream.write(f"error: cannot write functional coverage database: {exc}\n")
            return 1
    if kernel.coverage is not None:
        filename = cfg.coverage_db or "coverage.svstudio.json"
        try:
            kernel.coverage.write(filename)
        except OSError as exc:
            stream.write(f"error: cannot write coverage database {filename!r}: {exc}\n")
            return 1
    passes = sum(stats.get("pass", 0) for stats in kernel.assertion_stats.values())
    failures = sum(stats.get("fail", 0) for stats in kernel.assertion_stats.values())
    if cfg.stats or failures:
        stream.write(f"assertions: {passes} passed, {failures} failed\n")
    if cfg.assert_exit and failures:
        code = 1
    stream.flush()
    return code


def apply_ucli_script(cfg: CliConfig, script: str | Path) -> None:
    """Apply a minimal subset of UCLI commands.

    Supported: run [time], quit/exit/finish, dumpfile <path>, dumpvars.
    Unsupported commands are diagnosed instead of silently ignored.
    """
    try:
        text = Path(script).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise CliError(f"cannot read UCLI script {script!r}: {exc}") from exc
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        lowered = line.lower().rstrip(";")
        if lowered in ("quit", "exit", "finish"):
            cfg.max_time = cfg.max_time if cfg.max_time is not None else 0
            continue
        run_match = re.match(r"run(?:\s+(\d+))?$", lowered)
        if run_match:
            if run_match.group(1) is not None:
                cfg.max_time = int(run_match.group(1))
            continue
        dump_match = re.search(r"dumpfile\s+(?:-format\s+\S+\s+)?([^\s;]+)", line, re.I)
        if dump_match:
            candidate = Path(dump_match.group(1)).expanduser()
            if candidate.suffix.lower() in (".vpd", ".fst", ".fsdb"):
                raise CliError("native VPD/FSDB/FST dump output is not implemented; use a .vcd path")
            cfg.vcd = str(candidate)
            continue
        if lowered.startswith("dumpvars"):
            continue
        raise CliError(f"unsupported or invalid UCLI command: {line}")


def run_with_gui(cfg: CliConfig, stream: TextIO) -> int:
    """Launch the native debugger before simulation, or run in batch mode."""
    if cfg.gui:
        if cfg.xprop != "vmerge":
            stream.write("error: xprop with the interactive debugger is not implemented\n")
            return 2
        if cfg.coverage_modes:
            stream.write("error: coverage database writing from the interactive debugger is not implemented\n")
            return 2
        if cfg.save_state or cfg.restore_state:
            stream.write("error: replay checkpoints require the batch source kernel\n")
            return 2
        if cfg.upf_files:
            stream.write("error: UPF low-power checks require the batch source kernel\n")
            return 2
        if cfg.partition_count > 1:
            stream.write("error: partitioned simulation requires the batch source kernel\n")
            return 2
        compilation = compile_design(cfg, stream)
        if compilation is None:
            return 1
        if any(instance.covergroups for instance in compilation.design.instances):
            stream.write("error: interactive functional coverage database writing is not implemented\n")
            return 2
        report_diagnostics(compilation.diag, stream)
        from .desktop import launch
        return launch(compilation, {**kernel_options(cfg), "assert_exit": cfg.assert_exit})
    return simulate(cfg, stream)


def snapshot_data(cfg: CliConfig) -> dict:
    params = {str(key): value for key, value in cfg.params.items()}
    return {
        "format": 1,
        "version": __version__,
        "compile": {
            "files": [str(Path(path).resolve()) for path in cfg.files],
            "defines": cfg.defines,
            "include_dirs": [str(Path(path).resolve()) for path in cfg.include_dirs],
            "libraries": [[kind, str(Path(path).resolve())] for kind, path in cfg.libraries],
            "extensions": cfg.libext,
            "top": cfg.top,
            "params": params,
            "timescale": list(cfg.timescale) if cfg.timescale else None,
        },
        "run": {
            "vcd": cfg.vcd,
            "max_time": cfg.max_time,
            "seed": cfg.seed,
            "plusargs": sorted(cfg.plusargs),
            "stats": cfg.stats,
            "assert_exit": cfg.assert_exit,
            "dpi_libraries": [str(Path(path).resolve()) for path in cfg.dpi_libraries],
            "coverage_modes": sorted(cfg.coverage_modes),
            "coverage_db": cfg.coverage_db,
            "xprop": cfg.xprop,
            "sdc_files": [str(Path(path).resolve()) for path in cfg.sdc_files],
            "upf_files": [str(Path(path).resolve()) for path in cfg.upf_files],
            "partition_count": cfg.partition_count,
        },
    }


def config_from_snapshot_data(data: dict) -> CliConfig:
    if data.get("format") != 1:
        raise CliError("unsupported snapshot format")
    compile_data = data.get("compile", {})
    run_data = data.get("run", {})
    cfg = CliConfig()
    cfg.files = list(compile_data.get("files", []))
    cfg.defines = dict(compile_data.get("defines", {}))
    cfg.include_dirs = list(compile_data.get("include_dirs", []))
    cfg.libraries = [tuple(entry) for entry in compile_data.get("libraries", [])]
    cfg.libext = list(compile_data.get("extensions", []))
    cfg.top = compile_data.get("top")
    timescale = compile_data.get("timescale")
    if timescale:
        cfg.timescale = tuple(timescale)  # type: ignore[assignment]
    for key, value in compile_data.get("params", {}).items():
        cfg.params[int(key) if str(key).isdigit() else str(key)] = int(value)
    cfg.vcd = run_data.get("vcd")
    cfg.max_time = run_data.get("max_time")
    cfg.seed = int(run_data.get("seed", 1))
    cfg.plusargs = set(run_data.get("plusargs", []))
    cfg.stats = bool(run_data.get("stats", False))
    cfg.assert_exit = bool(run_data.get("assert_exit", False))
    cfg.dpi_libraries = list(run_data.get("dpi_libraries", []))
    cfg.coverage_modes = set(run_data.get("coverage_modes", []))
    cfg.coverage_db = run_data.get("coverage_db")
    cfg.xprop = run_data.get("xprop", "vmerge")
    cfg.sdc_files = list(run_data.get("sdc_files", []))
    cfg.upf_files = list(run_data.get("upf_files", []))
    cfg.partition_count = int(run_data.get("partition_count", 1))
    if cfg.partition_count < 1:
        cfg.partition_count = 1
    if cfg.xprop not in ("vmerge", "tmerge", "xmerge"):
        raise CliError(f"unsupported snapshot xprop mode: {cfg.xprop}")
    return cfg


def config_from_snapshot(snapshot_path: Path) -> CliConfig:
    try:
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(f"cannot read snapshot {snapshot_path}: {exc}") from exc
    try:
        return config_from_snapshot_data(data)
    except CliError as exc:
        raise CliError(f"{snapshot_path}: {exc}") from exc


def write_simulator(cfg: CliConfig, snapshot_path: Path) -> Path:
    """Write a small Python launcher with a .cmd sibling on Windows."""
    output = Path(cfg.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        # Use the installed runtime, not a Python interpreter or a checkout.
        output.with_suffix(".cmd").write_text(
            f'@echo off\n"{sys.executable}" simv --snapshot "{snapshot_path}" %*\n',
            encoding="utf-8",
        )
        return output.with_suffix(".cmd")
    package_root = Path(__file__).resolve().parent.parent
    launcher = (
        f"#!{sys.executable}\n"
        f"import sys\n"
        f"sys.path.insert(0, {str(package_root)!r})\n"
        f"from svstudio.cli import simv_main\n"
        f"if __name__ == '__main__':\n"
        f"    raise SystemExit(simv_main({str(snapshot_path)!r}, sys.argv[1:]))\n"
    )
    output.write_text(launcher, encoding="utf-8")
    if sys.platform == "win32":
        cmd = output.with_suffix(".cmd")
        cmd.write_text(
            f'@echo off\n"{sys.executable}" "{output}" %*\n',
            encoding="utf-8",
        )
    try:
        output.chmod(0o755)
    except OSError:
        pass
    return output


def native_main(cfg: CliConfig, run: bool = False) -> int:
    """Compile the checked subset directly into an object and native binary."""
    from .native import NativeError, build_native

    if cfg.sdc_files:
        sys.stderr.write("native: SDC clock checks require the source kernel\n")
        return 2
    if cfg.upf_files:
        sys.stderr.write("native: UPF low-power checks require the source kernel\n")
        return 2
    if cfg.save_state or cfg.restore_state:
        sys.stderr.write("native: replay checkpoints require the source kernel\n")
        return 2
    if cfg.xprop != "vmerge":
        sys.stderr.write("native: xprop requires the source kernel\n")
        return 2
    if cfg.partition_count > 1:
        sys.stderr.write("native: partitioned simulation requires the source kernel\n")
        return 2

    if cfg.coverage_modes:
        sys.stderr.write("native: coverage instrumentation is supported only in the source kernel\n")
        return 2
    if cfg.protected_keys:
        sys.stderr.write("native: protected-source compilation is unsupported; "
                         "native generated files may expose plaintext\n")
        return 2
    if (cfg.gui or cfg.vcd or cfg.ucli_script or cfg.plusargs or cfg.stats
            or cfg.assert_exit or cfg.max_time is not None or cfg.seed != 1
            or cfg.timescale is not None):
        sys.stderr.write("native: requested runtime/debug/timescale option is unsupported\n")
        return 2
    with ExitStack() as stack:
        stream = make_output(cfg)
        if hasattr(stream, "close") and stream is not sys.stdout:
            stack.callback(stream.close)  # type: ignore[attr-defined]
        compilation = compile_design(cfg, stream)
        if compilation is None:
            return 1
        report_diagnostics(compilation.diag, stream)
        try:
            build = build_native(compilation, Path(cfg.output).resolve(), cfg.cc,
                                 incremental=cfg.incremental, partition=cfg.native_partition)
        except NativeError as exc:
            stream.write(f"native: error: {exc}\n")
            return 1
        executable = build.executable
        for obj in build.objects:
            stream.write(f"sv_studio: native object {obj}\n")
        stream.write(f"sv_studio: native executable {executable}\n")
        if cfg.incremental:
            if cfg.native_partition:
                stream.write(f"sv_studio: objects {len(build.objects) - build.compiled_count} reused, "
                             f"{build.compiled_count} compiled, "
                             f"link {'reused' if build.link_reused else 'performed'}\n")
            else:
                stream.write(f"sv_studio: object {'reused' if build.object_reused else 'compiled'}, "
                             f"link {'reused' if build.link_reused else 'performed'}\n")
        stream.flush()
        if run:
            try:
                result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as exc:
                stream.write(f"native: error running executable: {exc}\n")
                return 1
            stream.write(result.stdout)
            stream.write(result.stderr)
            stream.flush()
            return result.returncode
    return 0


def vcs_main(argv: Iterable[str] | None = None) -> int:
    try:
        cfg = parse_options(argv if argv is not None else sys.argv[1:])
    except CliError as exc:
        sys.stderr.write(f"vcs: {exc}\n")
        return 2
    if "--help-requested" in cfg.files or "--version-requested" in cfg.files:
        sys.stdout.write(HELP)
        return 0
    if cfg.native:
        return native_main(cfg, run=cfg.run_after_compile)
    output = Path(cfg.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path = output.parent / (output.name + SNAPSHOT_SUFFIX)
    with ExitStack() as stack:
        stream = make_output(cfg)
        if hasattr(stream, "close") and stream is not sys.stdout:
            stack.callback(stream.close)  # type: ignore[attr-defined]
        diagnostics = DiagnosticBag()
        try:
            compilation = compile_sources(compilation_options(cfg), diagnostics)
            if cfg.sdc_files:
                from .sdc import read_clocks
                read_clocks(cfg.sdc_files, compilation.design)
        except Exception as exc:
            report_diagnostics(diagnostics, stream)
            if not diagnostics.has_errors():
                stream.write(f"error: {exc}\n")
            return 1
        report_diagnostics(diagnostics, stream)
        snapshot_path.write_text(json.dumps(snapshot_data(cfg), indent=2), encoding="utf-8")
        launcher = write_simulator(cfg, snapshot_path)
        stream.write(f"sv_studio: generated {launcher.resolve()}\n")
        stream.flush()
        if cfg.run_after_compile:
            return run_with_gui(cfg, stream)
    return 0


def simv_main(snapshot: str | None = None, argv: Iterable[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        runtime = parse_options(argv)
        if "--help-requested" in runtime.files:
            sys.stdout.write(HELP)
            return 0
        if "--version-requested" in runtime.files:
            sys.stdout.write(f"sv_studio {__version__}\n")
            return 0
        if runtime.files:
            # simv takes no source files; treat them as a usage mistake.
            raise CliError(f"unexpected argument: {runtime.files[0]}")
        if runtime.restore_state:
            allowed = CliConfig()
            allowed.restore_state = runtime.restore_state
            allowed.save_state = runtime.save_state
            allowed.log = runtime.log
            allowed.output = runtime.output
            if runtime != allowed:
                raise CliError("--restore-state uses the embedded snapshot and cannot be combined "
                               "with other runtime options")
            cfg = CliConfig()
            cfg.restore_state = runtime.restore_state
            cfg.save_state = runtime.save_state
            cfg.log = runtime.log
            cfg.output = runtime.output
        else:
            snapshot_path = Path(snapshot or runtime.snapshot or ("simv" + SNAPSHOT_SUFFIX))
            cfg = config_from_snapshot(snapshot_path.resolve())
            cfg.log = runtime.log
            cfg.output = runtime.output
        # Runtime options override the values captured at compile time.
        if runtime.xprop_explicit:
            cfg.xprop = runtime.xprop
        if runtime.sdc_files:
            cfg.sdc_files = runtime.sdc_files
        if runtime.upf_files:
            cfg.upf_files = runtime.upf_files
        if runtime.partition_count != 1:
            cfg.partition_count = runtime.partition_count
        if runtime.vcd:
            cfg.vcd = runtime.vcd
        if runtime.max_time is not None:
            cfg.max_time = runtime.max_time
        if runtime.seed != 1:
            cfg.seed = runtime.seed
        if runtime.plusargs:
            cfg.plusargs |= runtime.plusargs
        if runtime.dpi_libraries:
            cfg.dpi_libraries.extend(runtime.dpi_libraries)
        cfg.protected_keys.update(runtime.protected_keys)
        if runtime.coverage_modes:
            cfg.coverage_modes = runtime.coverage_modes
        if runtime.coverage_db:
            cfg.coverage_db = runtime.coverage_db
        cfg.stats = cfg.stats or runtime.stats
        cfg.assert_exit = cfg.assert_exit or runtime.assert_exit
        cfg.gui = cfg.gui or runtime.gui
        cfg.ucli_script = runtime.ucli_script or cfg.ucli_script
        if cfg.ucli_script:
            apply_ucli_script(cfg, cfg.ucli_script)
    except CliError as exc:
        sys.stderr.write(f"simv: {exc}\n")
        return 2
    with ExitStack() as stack:
        stream = make_output(cfg)
        if hasattr(stream, "close") and stream is not sys.stdout:
            stack.callback(stream.close)  # type: ignore[attr-defined]
        return run_with_gui(cfg, stream)


def run_main(argv: Iterable[str] | None = None) -> int:
    try:
        cfg = parse_options(argv if argv is not None else sys.argv[1:])
    except CliError as exc:
        sys.stderr.write(f"svstudio: {exc}\n")
        return 2
    if "--help-requested" in cfg.files:
        sys.stdout.write(HELP)
        return 0
    if "--version-requested" in cfg.files:
        sys.stdout.write(f"sv_studio {__version__}\n")
        return 0
    cfg.files = [path for path in cfg.files if path not in ("--help-requested", "--version-requested")]
    if cfg.restore_state:
        if cfg.files:
            sys.stderr.write("svstudio: --restore-state uses the embedded snapshot; omit source files\n")
            return 2
        cfg.files = ["--restore-state-requested"]
    elif not cfg.files:
        sys.stderr.write("svstudio: no source files given\n")
        return 2
    if cfg.native:
        return native_main(cfg, run=True)
    with ExitStack() as stack:
        stream = make_output(cfg)
        if hasattr(stream, "close") and stream is not sys.stdout:
            stack.callback(stream.close)  # type: ignore[attr-defined]
        return run_with_gui(cfg, stream)


def dve_main(argv: Iterable[str] | None = None) -> int:
    """Open a waveform GUI, accepting VCS's ``dve -vpd`` and ``-session`` syntax."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    session_file = None
    args = []
    index = 0
    while index < len(raw_args):
        token = raw_args[index]
        if token == "-session":
            if index + 1 >= len(raw_args):
                sys.stderr.write("dve: missing value for -session\n")
                return 2
            session_file = raw_args[index + 1]
            index += 2
            continue
        if token.startswith("-session="):
            session_file = token.split("=", 1)[1]
            index += 1
            continue
        args.append(token)
        index += 1
    session = None
    if session_file is not None:
        from .debug_session import validate_session_startup
        try:
            session = validate_session_startup(session_file)
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"dve: {exc}\n")
            return 2
    if not args:
        if session is not None:
            # A bounded session file is validated in place. Without a design or
            # waveform database there is no debugger window to restore state in.
            return 0
        from .desktop import launch_home
        return launch_home()
    try:
        cfg = parse_options(args)
    except CliError as exc:
        sys.stderr.write(f"dve: {exc}\n")
        return 2
    if "--help-requested" in cfg.files:
        sys.stdout.write(HELP)
        return 0

    if "--version-requested" in cfg.files:
        sys.stdout.write(f"sv_studio {__version__}\n")
        return 0
    candidate = cfg.vcd or (cfg.files[-1] if cfg.files else None)
    path = Path(candidate) if candidate else None
    if path is None:
        from .desktop import launch_home
        return launch_home()
    if not path.is_file():
        sys.stderr.write(f"dve: waveform not found: {candidate}\n")
        return 2

    if path.suffix.lower() != ".vcd":
        sys.stderr.write("dve: native database support currently requires VCD; VPD/FSDB/FST readers are not implemented\n")
        return 2
    from .desktop import launch_waveform
    session_data = None
    if session is not None:
        if session["kind"] == "json":
            session_data = session["data"]
        elif session["kind"] == "script" and session["commands"]:
            sys.stderr.write(
                "dve: console session commands require a loaded design; "
                "launching the VCD viewer without applying them\n")
    if session_data is not None:
        launch_waveform(path, session_data=session_data)
    else:
        launch_waveform(path)
    return 0


def vlogan_main(argv: Iterable[str] | None = None) -> int:
    """Bounded VCS-style analyzer entry point using the native frontend."""
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        cfg = parse_options(args, allow_work=True)
    except CliError as exc:
        sys.stderr.write(f"vlogan: {exc}\n")
        return 2
    if "--help-requested" in cfg.files:
        sys.stdout.write(
            f"vlogan (SV Studio {__version__}) — bounded native analyzer\n"
            "Usage: vlogan [options] <source files...>\n"
            "Accepts svstudio/vcs compile options (-f, -s/--top, +define+, +incdir+,\n"
            "-y/-v, +libext+, -work <name>) and writes <work>.svstudio.json.\n"
            "This is a native analyzer summary, not a Synopsys VCS work library.\n")
        return 0
    if "--version-requested" in cfg.files:
        sys.stdout.write(f"vlogan (SV Studio) {__version__}\n")
        return 0
    if not cfg.files:
        sys.stderr.write("vlogan: no source files given\n")
        return 2
    if (cfg.run_after_compile or cfg.vcd or cfg.gui or cfg.coverage_modes
            or cfg.native or cfg.ucli_script or cfg.stats or cfg.assert_exit):
        sys.stderr.write("vlogan: simulation/runtime options are unsupported in analysis-only mode\n")
        return 2
    diag = DiagnosticBag()
    try:
        compilation = compile_sources(compilation_options(cfg), diag)
    except Exception as exc:
        report_diagnostics(diag, sys.stdout)
        if not diag.has_errors():
            sys.stdout.write(f"vlogan: error: {exc}\n")
        return 1
    report_diagnostics(diag, sys.stdout)
    work = cfg.work or "vlogan"
    artifact = Path(f"{work}.svstudio.json")
    summary = {
        "format": "svstudio-analysis-v1",
        "note": "Native analyzer summary; not a Synopsys VCS work library or AN.DB",
        "files": [str(Path(path).resolve()) for path in cfg.files],
        "top": compilation.design.top.name,
        "modules": sorted(compilation.design.modules),
        "defines": dict(cfg.defines),
        "include_dirs": [str(Path(path).resolve()) for path in cfg.include_dirs],
    }
    try:
        artifact.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        sys.stdout.write(f"vlogan: error: cannot write analysis summary {artifact}: {exc}\n")
        return 1
    sys.stdout.write(
        f"vlogan: analyzed {len(cfg.files)} source file(s), "
        f"{len(summary['modules'])} module(s), top {summary['top']}; wrote {artifact}\n")
    return 0


def urg_main(argv: Iterable[str] | None = None) -> int:
    """Render a native text/JSON coverage report from svstudio coverage JSON."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        sys.stderr.write(
            "usage: urg [-dir] <db-or-directory>... [-format text|json] [-report <directory>]\n")
        return 2
    if args[0] in ("-h", "--help"):
        sys.stdout.write(
            f"urg (SV Studio {__version__}) — native coverage report generator\n"
            "Usage: urg [-dir] <db-or-directory>... [-format text|json] [-report <directory>]\n"
            "Reads svstudio-coverage-v1 JSON (explicit files or *.json in a directory).\n"
            "Writes a native text/JSON report, not Synopsys URG HTML or VDB output.\n")
        return 0
    if args[0] == "--version":
        sys.stdout.write(f"urg (SV Studio) {__version__}\n")
        return 0
    inputs: list[str] = []
    output_format = "text"
    report_dir = None
    index = 0
    while index < len(args):
        token = args[index]
        if token in ("-dir", "--dir"):
            if index + 1 >= len(args):
                sys.stderr.write("urg: missing value for -dir\n")
                return 2
            inputs.append(args[index + 1])
            index += 2
        elif token in ("-format", "--format"):
            if index + 1 >= len(args):
                sys.stderr.write("urg: missing value for -format\n")
                return 2
            output_format = args[index + 1].lower()
            index += 2
        elif token.startswith(("-format=", "--format=")):
            output_format = token.split("=", 1)[1].lower()
            index += 1
        elif token.startswith("-format"):
            output_format = token[len("-format"):].lstrip("+").lower()
            index += 1
        elif token in ("-report", "--report"):
            if index + 1 >= len(args):
                sys.stderr.write("urg: missing value for -report\n")
                return 2
            report_dir = args[index + 1]
            index += 2
        elif token.startswith(("-report=", "--report=")):
            report_dir = token.split("=", 1)[1]
            index += 1
        elif token.startswith("-"):
            sys.stderr.write(f"urg: unknown option: {token}\n")
            return 2
        else:
            inputs.append(token)
            index += 1
    if output_format not in ("text", "json"):
        sys.stderr.write(f"urg: unsupported report format: {output_format}\n")
        return 2
    if not inputs:
        sys.stderr.write("urg: no coverage database or directory given\n")
        return 2
    from .coverage import (
        build_coverage_report, collect_coverage_files, format_coverage_report,
    )
    try:
        files = collect_coverage_files(inputs)
        report = build_coverage_report(files)
        text = format_coverage_report(report, output_format)
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"urg: {exc}\n")
        return 1
    if report_dir:
        directory = Path(report_dir)
        filename = "urg_report.json" if output_format == "json" else "urg_report.txt"
        try:
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / filename
            target.write_text(text, encoding="utf-8")
        except OSError as exc:
            sys.stderr.write(f"urg: cannot write report: {exc}\n")
            return 1
        sys.stdout.write(f"urg: wrote {target}\n")
    else:
        sys.stdout.write(text)
    return 0


def vcd2vpd_main(argv: Iterable[str] | None = None) -> int:
    """Explicitly unsupported VCD-to-VPD conversion entry point."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        sys.stdout.write(
            "vcd2vpd (SV Studio): proprietary Synopsys VPD binary format is not "
            "implemented; use VCD output and svstudio waveform tools.\n")
        return 0
    sys.stderr.write(
        "vcd2vpd: VPD binary read/write is not implemented; converting VCD to a "
        "proprietary Synopsys VPD file is unsupported\n")
    return 2


def vpd2vcd_main(argv: Iterable[str] | None = None) -> int:
    """Explicitly unsupported VPD-to-VCD conversion entry point."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        sys.stdout.write(
            "vpd2vcd (SV Studio): proprietary Synopsys VPD binary format is not "
            "implemented; native waveform databases are VCD.\n")
        return 0
    sys.stderr.write(
        "vpd2vcd: VPD binary read/write is not implemented and unsupported; "
        "native waveform databases are VCD only\n")
    return 2


def main(argv: Iterable[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        sys.stdout.write(HELP)
        return 0
    command = args[0]
    if command == "benchmark":
        from .benchmark import main as benchmark_main
        return benchmark_main(args[1:])
    if command == "coverage-merge":
        from .coverage import merge_databases
        if len(args) < 4:
            sys.stderr.write("usage: svstudio coverage-merge <output> <db> <db>...\n")
            return 2
        try:
            merge_databases(args[2:], args[1])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            sys.stderr.write(f"coverage-merge: {exc}\n")
            return 1
        return 0
    if command == "wave-compare":
        from .waveform import (
            compare_wave_database_set, format_compare_set, read_vcd,
        )
        if len(args) < 3:
            sys.stderr.write(
                "usage: svstudio wave-compare <ref.vcd> <actual.vcd> "
                "[<other.vcd>...] [--signal name] [--start n] [--end n] "
                "[--report file]\n")
            return 2
        paths: list[str] = []
        signals: list[str] = []
        start = 0
        end = None
        report_path = None
        index = 1
        while index < len(args):
            token = args[index]
            if not token.startswith("--"):
                paths.append(token)
                index += 1
            elif token == "--signal" and index + 1 < len(args):
                signals.append(args[index + 1])
                index += 2
            elif token == "--start" and index + 1 < len(args):
                try:
                    start = int(args[index + 1])
                except ValueError:
                    sys.stderr.write("wave-compare: --start requires an integer\n")
                    return 2
                index += 2
            elif token == "--end" and index + 1 < len(args):
                try:
                    end = int(args[index + 1])
                except ValueError:
                    sys.stderr.write("wave-compare: --end requires an integer\n")
                    return 2
                index += 2
            elif token == "--report" and index + 1 < len(args):
                report_path = args[index + 1]; index += 2
            else:
                sys.stderr.write(f"wave-compare: unknown or incomplete argument: {token}\n")
                return 2
        if len(paths) < 2:
            sys.stderr.write("wave-compare: at least a reference and one actual VCD are required\n")
            return 2
        try:
            baseline = read_vcd(paths[0])
            others = [(path, read_vcd(path)) for path in paths[1:]]
            report = compare_wave_database_set(
                paths[0], baseline, others, signals=signals or None,
                start=start, end=end)
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"wave-compare: {exc}\n")
            return 1
        text = format_compare_set(report)
        if report_path:
            Path(report_path).write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return 0 if report.ok else 1
    if command == "doctor":
        from .product import doctor
        return doctor(args[1:])
    if command == "desktop":
        from .desktop import launch_home
        return launch_home()
    if command == "dashboard":
        from .feature_dashboard import launch_feature_dashboard
        return launch_feature_dashboard()
    if command == "demo":
        from .product import example_files
        return run_main([*example_files(), "-s", "tb", "--stats", *args[1:]])
    if command == "examples":
        from .product import export_examples
        if len(args) != 2:
            sys.stderr.write("usage: svstudio examples <destination-directory>\n")
            return 2
        try:
            target = export_examples(args[1])
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"svstudio: {exc}\n")
            return 2
        sys.stdout.write(f"Examples created in {target}\n")
        return 0
    if command in ("-h", "--help", "help"):
        sys.stdout.write(HELP)
        return 0
    if command == "--version":
        sys.stdout.write(f"sv_studio {__version__}\n")
        return 0
    if command == "vcs":
        return vcs_main(args[1:])
    if command == "simv":
        return simv_main(None, args[1:])
    if command == "dve":
        return dve_main(args[1:])
    if command == "vlogan":
        return vlogan_main(args[1:])
    if command == "urg":
        return urg_main(args[1:])
    if command == "vcd2vpd":
        return vcd2vpd_main(args[1:])
    if command == "vpd2vcd":
        return vpd2vcd_main(args[1:])
    if command == "run":
        return run_main(args[1:])
    return run_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
