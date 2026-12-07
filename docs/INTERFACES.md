# Interface instances (partial)

Supported: a simple `interface bus_if; logic a; ... endinterface`
definition with signal declarations and procedural blocks can be instantiated
(`bus_if b();`) within a module. Each instance owns its signals and processes;
`b.a` reads and writes the actual hierarchical signal. Interfaces are excluded
from automatic top-module selection. The `interface` audit probe exercises a
hierarchical write and read; separate tests cover a process inside an
interface affecting a module's observation.

Not supported: interface-typed module ports, modport direction and visibility
rules, virtual interface handles or assignment, parameterized interface
connections, clocking blocks, interface arrays and full compilation-unit
semantics. `modport` and `virtual` declarations are rejected, **not**
implemented by accepting syntax without behavior. This is not general VCS
interface compatibility.
