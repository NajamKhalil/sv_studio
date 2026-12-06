# User-defined integral types (partial)

The current source implementation supports module-scoped `typedef` aliases of
integral packed types, enums and packed structs/unions. It supports enum
constants (including explicit values and subsequent increments), packed
aggregate layout, whole-value assignment/copy, member reads/writes, nested
packed members, and change sensitivity on member reads. The `struct_enum`
source audit probe matches. There has been no licensed VCS differential check.

```systemverilog
module tb;
  typedef enum logic [1:0] {IDLE, RUN=2, DONE} state_t;
  typedef struct packed {logic [3:0] hi, lo;} word_t;
  state_t state;
  word_t word;
  initial begin
    state=RUN; word.hi=4'hA; word.lo=4'h5;
    $display("%0d %h", state, word); // 2 a5
    $finish;
  end
endmodule
```

**Not complete IEEE 1800/VCS support:** unpacked structs/unions, tagged
unions, differing-width packed union members, arrays of user-defined types,
aggregate ports and routine arguments, procedural typed declarations, enum
methods and enum type-safety/cast rules, full assignment patterns, default enum
initialization, aggregate two-state coercion, packed-member part-select lvalues, and native DVE type-aware
views remain missing. Unsupported unpacked aggregate layouts and typed arrays
are diagnosed, not implemented via placeholder parsing.

Regressions: `tests/test_user_types.py`. The source audit is
`scripts/audit_compatibility.py --strict`; strict mode remains failing for
other known gaps.
