# PLI / ACC / VPI / DPI / DirectC (missing)

sv_studio does **not** implement VCS foreign-language interfaces.

## Current explicit behavior

- `-P NAME=VALUE` / `--param NAME=VALUE` is a **parameter override** only.
- `-pvalue+NAME=VALUE+...` is accepted as VCS-style parameter override syntax.
- `-P <file>` (PLI/VPI table file form) is rejected explicitly to avoid confusion with parameter overrides.
- `import "DPI-C" ...` and `export "DPI-C" ...` declarations are diagnosed as unsupported (not silently accepted).

## Not implemented

- PLI 1.0 / PLI 2.0 (VPI) / ACC APIs, registration, callbacks, handles, or native ABI.
- DPI-C/DPI imports/exports, argument marshaling, context/non-context semantics, link/load flow.
- DirectC.
- VCS `-P pli.tab` runtime table loading, PLI object loading, VPI shared libraries, or `vpi_startup` discovery.

This remains a missing parity area. Do not treat parameter override support as PLI/VPI/DPI support.
