# Packages and compilation-unit imports (partial)

Supported: `package p; parameter N=7; localparam M=N+1; endpackage`,
`import p::N;`, `import p::*;`, and qualified constant references (`p::N`)
inside modules. A top-level `import` applies to later modules in **the same
source file only**; other files have separate compilation-unit import state.
Packages may be defined in another explicitly supplied source file. Constant
expressions can use earlier constants in the same package. Missing packages,
members, ambiguous wildcard imports, duplicate packages, and unsupported
package items are diagnosed; package bodies are no longer silently skipped.

Not yet supported: package typedefs, enums, variables, classes, functions,
tasks, imports inside packages, `$unit` declarations, complete SystemVerilog
import shadowing/ambiguity and compilation-unit order rules, cross-file
compilation-unit mode switches, or automatic package lookup in library
directories. This subset does not establish general package conformance.
The built-in `uvm_pkg` symbols used by the [UVM test-phase subset](UVM.md)
are a special case, not general package class declarations.
