# Foreign-language interfaces (partial DPI-C)

Native DPI-C import calls work for a deliberately small ABI: module-local
`import "DPI-C" function int name(input int arg, ...);` and
`import "DPI-C" function void name(...);` / `task name(...)`. `integer`
is accepted as an alias for `int`; input arguments and results are signed
32-bit C `int`. Calls execute synchronously through a loaded native shared
library. For example:

```systemverilog
module tb;
  import "DPI-C" function int abs(input int value);
  initial begin
    $display("%0d", abs(-7));
    $finish;
  end
endmodule
```

Run with `svstudio run tb.sv -sv_lib <absolute-path-to-C-library>` or compile
with `vcs tb.sv -sv_lib <library> -o simv` and then run `simv`. The snapshot
records the resolved library path, **not** a copy of the library: it must be
available on the runtime machine. Multiple `-sv_lib` options are searched in
order. Missing libraries and missing symbols fail visibly; X/Z input integers
are rejected instead of marshaled as arbitrary values.

This is a native C ABI call, not a Python function substitute. The source
simulator uses `ctypes` to load the library; the separate `--native` backend
still rejects DPI declarations. Only load libraries you trust: native library
code runs in the simulator process.

**Still missing:** PLI 1.0/2.0, ACC, VPI callbacks/handles/registration,
DirectC, DPI exports, packed vectors, strings, arrays, output/inout/ref args,
context/pure imports, C aliases, scope APIs, open arrays, chandle, two-state
and four-state marshaling beyond signed int, task scheduling semantics,
native-backend integration, VCS library-name resolution and differential
ABI verification. Unsupported declarations produce diagnostics.

`-P NAME=VALUE` remains a parameter override, not a PLI table; `-P <file>`
is rejected. `-pvalue+NAME=VALUE` overrides a parameter. The installed
Windows package has not yet been rebuilt/audited for this subset.
