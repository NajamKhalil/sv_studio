# Bounded class randomization (partial)

`rand` integral class fields and `constraint name { expression; ... }` blocks
participate in a finite, exhaustive search. The supported pure expressions
include field references (also `this.field`), integral literals, basic unary
operators, arithmetic/bitwise comparisons and Boolean combinations. Multiple
constraints, multiple fields and inherited class constraints are combined.
`object.randomize()` returns 1 on a satisfying assignment or 0 when the
finite domain is proven unsatisfiable; failure preserves the previous fields.
Selection order uses the simulator's seeded RNG. Unconstrained `randc` fields
up to 8 bits cycle through each value before repeating.

The search enumerates domains up to 12 bits (4096 values per field). A larger
field up to 32 bits requires a direct `field == constant` anchor; otherwise
randomization fails with a search-domain error. Search stops with an explicit
error after 100,000 candidates rather than reporting a false UNSAT.
Unrecognized constraint expressions, fields or `randc` mixed with constraints
are rejected, not silently ignored. The source `class_randomization` audit
probe now matches; `tests/test_randomization.py` exercises solving,
unsatisfiability, inheritance, seed reproducibility and limits.

**Missing:** general SAT/SMT solving, uniform solution distribution,
`inside`, `dist`, `solve ... before`, implication/foreach constraints,
soft constraints, arrays and nested objects, inline `with`, `std::randomize`,
`randcase`, complete `randc` interactions, process/thread RNG equivalence
and cross-simulator seed parity. `$random` remains a separate system task.
This is not full IEEE/VCS constrained randomization.
