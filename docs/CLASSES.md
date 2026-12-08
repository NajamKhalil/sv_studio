# Class handles, inheritance and methods (partial)

Supported: simple top-level `class C; ... endclass` declarations, including
declarations from another explicit source file; integral scalar/vector fields;
`C c; c = new();` or `c = new;`; independent allocations, reference aliasing,
null handles and handle equality; compatible derived-to-base assignment;
single inheritance (`extends`); and integral-returning methods with input
arguments. `virtual function` methods dispatch to a derived override through
a base-typed handle; nonvirtual methods use the declared handle type.
Instance fields use standard `bit` zero and `logic`/`int` unknown defaults.
Unknown bases, inheritance cycles, incompatible assignments and unsupported
class members are diagnosed. `tests/test_classes.py` exercises the object
model and `class_handles_virtual` is a matching source audit probe.

**Not yet supported:** constructors with arguments/custom `new` methods,
full `rand`/`randc` and constraint semantics beyond the bounded subset in
[`RANDOMIZATION.md`](RANDOMIZATION.md), static/protected/local members,
class handles as fields or ports, arrays of objects, package-scoped/nested
classes, parameterized classes, class tasks or timed methods, complete
overriding/access/`super` rules, object-property event sensitivity, VCD/DVE
object inspection, or native object compilation. The existing
`class_randomization` now **MATCHES** its narrow expectation, but full class
randomization and the complete UVM library are not implemented. A narrow
built-in [UVM test-phase subset](UVM.md) exists, but this is not general
class/UVM compatibility.
