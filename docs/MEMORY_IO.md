# Memory load tasks (partial)

## Supported

- `$readmemh("file", mem)` and `$readmemb("file", mem)` load text tokens into a
  declared memory (`reg`/`logic` unpacked memory declared as `mem [left:right]`).
- Optional start/finish address arguments are accepted: `$readmemh("file", mem, start)` and
  `$readmemh("file", mem, start, finish)`.
- Hex tokens are accepted by `$readmemh`; binary tokens by `$readmemb`.
- `@<hex-address>` sets the next write address.
- `//` line comments and `/* ... */` block comments are ignored.
- Unknown/underscore digits follow the normal bit parsing (`x`/`z` supported in tokens where representable).
- Missing files, invalid tokens, and non-memory targets are diagnosed (non-silent errors).

## Not supported / not claimed

- `$writememh` / `$writememb`.
- Hierarchical path string forms and VCS-specific search/path semantics beyond normal file open.
- Full VCS memory initialization semantics (multi-dimensional packed/unpacked edge cases, default start address rules for all declaration forms, out-of-range behavior parity, warnings).
- SDF/plusarg-driven memory initialization workflows.
- VCS differential validation of memory image contents.

This is a narrow compatibility subset. The `readmemh_load` and `missing_memory_file_diagnostic` source audit probes pass.
