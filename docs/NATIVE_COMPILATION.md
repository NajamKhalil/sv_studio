# Native object/executable generation (partial)

`vcs --native -o simv tb.sv -s tb` compiles a **checked, limited**
SystemVerilog subset to C, then a real native object (`simv.obj` on Windows)
and standalone executable (`simv.exe` on Windows). `simv.c` is retained for
inspection. `-R` runs the executable after compilation; `svstudio run --native`
compiles and runs it. The executable does **not** reparse source, launch Python,
or load a JSON snapshot. No automatic fallback is used for unsupported HDL.

The native mode currently requires an external C compiler: Zig (`zig cc`),
Clang, or GCC on `PATH`, `SVSTUDIO_CC`, or `--cc <path>`. A portable Zig
installation was used to test the Windows artifacts; it is **not bundled**
with the existing Windows installer. Native mode is therefore not yet an
installable, no-toolchain-required VCS replacement.

`-Mupdate` with `--native` caches the native build by generated-C content,
compiler path/version/binary stamp and object/executable hashes. A repeat build
reuses both object and link output; changing generated code recompiles and
relinks, while a damaged executable is relinked from the retained object.
HDL is **still preprocessed, parsed and elaborated on every invocation**; the
cache covers only native C compilation and linking. A `.native-build.json`
manifest is kept beside the executable.

`--native-partition` with `--native` generates one C/object translation unit
for the runtime and one for each supported `initial` process. Combine with
`-Mupdate` to recompile only affected process objects and relink. This is
local per-process native object partitioning, **not** VCS design partitions,
distributed compilation or parallel worker execution.

The implemented subset is a single module with no ports or children,
unsigned two-state `bit` scalars/vectors (1–64 bits), constant declarations,
multiple `initial` processes, positive constant `#` delays, blocking and
nonblocking whole-variable assignment, basic integral arithmetic/logic,
literal-format `$display`/`$write` (`%d`, `%0d`, `%b`, `%0b`, `%h`) and
`$finish`. A generated active/NBA loop captures nonblocking values before
committing them at the time boundary. Unsupported language or runtime options
are diagnosed at build time.

```powershell
vcs --native --cc C:\tools\zig.exe tb.sv -s tb -o simv
.\simv.exe
```

**Missing:** four-state values, strengths, net resolution, ports/hierarchy,
continuous assignments, sensitivity/events, `always`/`final`, dynamic control
flow, arrays, classes/UVM, assertions, coverage, complete expression sizing
and signedness, waveform dumps, DVE/UCLI, native debug metadata, general HDL
incremental/distributed compilation, and automatic toolchain provisioning. The legacy `vcs` command without
`--native` still writes the JSON/Python snapshot flow. Native mode does not
claim general HDL compatibility or VCS-equivalent build artifacts.

`tests/test_native.py` checks the produced PE executable and COFF object,
standalone execution after deleting HDL source, captured NBA scheduling,
and explicit rejection. Compiler-dependent cases run only when a compiler is
available; codegen/rejection cases run regardless.
