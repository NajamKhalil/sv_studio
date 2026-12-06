# Library source resolution (partial)

The source compiler searches for *missing module definitions* after compiling
explicit source files:

- `-y <directory>` searches `<module><extension>` in the specified directory.
  The default extension is `.v`.
- `+libext+.sv+.v` sets the ordered suffixes searched for each `-y` directory.
- `-v <file>` searches modules inside that source; only requested module
  definitions are added to the design.

Library locations are searched in command-line order. Explicit source modules
take precedence; recursive dependencies are resolved until no new module can
be loaded. Unused `-y` files are not parsed. Paths in `-f` filelists can use
`-y relative_directory` and `-v relative_file`; these are resolved relative
to the filelist. The `vcs` snapshot retains absolute library paths and suffixes
for re-elaboration by `simv`.

```sh
svstudio run tb.sv -s tb -y rtl/lib +libext+.sv+.v
vcs tb.sv -s tb -v rtl/primitives.v -o simv
```

This is **partial**, not full VCS library compatibility: config/map libraries,
`libmap`, `-work`, `-L`, library cell precedence across compilation units,
conditional library search rules, macro state across compilation units,
encrypted sources, and reference-VCS-equivalent diagnostics are not yet
implemented. Libraries are parsed using the same subset frontend as ordinary
sources. No installed binary was rebuilt for this milestone.

Evidence: `tests/test_libraries.py` and the `library_cli`,
`library_file_cli`, and `library_extension_cli` audit probes.
