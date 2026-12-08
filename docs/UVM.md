# Built-in UVM test phases (partial)

`import uvm_pkg::*;` enables four built-in class symbols: `uvm_object`,
`uvm_component`, `uvm_test`, and `uvm_phase`. A user test class can extend
`uvm_test`, implement `function void build_phase(uvm_phase phase)`,
`function void connect_phase(uvm_phase phase)` and
`virtual task run_phase(uvm_phase phase)`, then call `run_test("TestName")` from
an `initial` block. The optional `+UVM_TESTNAME=TestName` plusarg selects a
test for `run_test()`; if exactly one user test exists it can be selected
without a name. Missing or ambiguous names fail.

Build and connect functions execute in order at simulation time zero. The
run-phase task is a real kernel process: it can wait for `#` delays while
`phase.raise_objection(this)` holds the phase open, and
`phase.drop_objection(this)` ends it when the count reaches zero. Objection
underflow, an unheld wait and an undropped objection are diagnosed. The
`uvm_test_phases` source audit probe matches this narrow expectation;
`tests/test_uvm.py` also exercises test selection, error paths, phase time
and `vcs`/`simv` snapshot re-elaboration.

This is **not** an IEEE 1800.2 UVM library implementation. There is no full
`uvm_pkg` source library, `uvm_*_utils` registration macros, constructor
arguments, type/instance factory overrides, component hierarchies, config
database, TLM, sequences, objections from multiple components, standard
reporting, RAL, full phase graph, or UVM seed/reference parity. By-name test
selection is not a substitute for the UVM factory. Do not assume a standard
UVM testbench compiles; unsupported constructs fail explicitly. The installed
Windows application has not been rebuilt with this subset.
