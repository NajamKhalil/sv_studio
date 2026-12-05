# Dynamic arrays, queues and associative arrays

SV Studio implements the following one-dimensional, integral-element subset.
The language reference is IEEE 1800's dynamic arrays, associative arrays,
queues and array-query sections; no licensed VCS differential run has been made.

| Kind | Supported syntax and behavior |
| --- | --- |
| Dynamic | `int a[];`, `new[n]`, `new[n](old)`, indexed reads/writes, whole-array value copy, `size()`, `delete()` |
| Queue | `int q[$];`, bounded `q[$:max_index]`, `size`, `insert`, `delete`, `push_front`, `push_back`, `pop_front`, `pop_back` |
| Associative | `int a[int];`, integer-family keys, `a[string]`, `a[*]`, indexed reads/writes, copy with matching key types, `num`, `size`, `exists`, `delete` |
| Traversal | Associative `first`, `last`, `next`, `prev` update their index argument and return success; integer and string keys sort in key order |
| Shared | Module and procedural declarations, `foreach`, assignment patterns `'{1,2}`, queue concatenation and `[lo:hi]` slices, `$size`, `$bits`, captured NBA values/indices, change events and combinational sensitivity |

Elements may be `bit`, `logic`, `reg`, `byte`, `shortint`, `int`, `integer`,
`longint` or `time`, including a packed vector range. Signedness and width are
retained. Two-state elements initialize/coerce to zero; four-state elements
default to X. Missing associative reads do not create entries. Invalid or
unknown indices return the element default and do not write; a queue write at
its current size appends. Bounded queues retain indices zero through their
declared maximum, discarding excess elements at the back.

Allocation discards old values unless an initializer is supplied. The
initializer is copied, truncated or padded with element defaults to the new
size. Whole-array copies do not alias storage. Allocation is currently capped
at 1,000,000 elements and invalid/unknown sizes are diagnosed.

`foreach` introduces a local index variable. String-key traversal uses basic
`string` variables and string literals; full SystemVerilog string methods are
not implemented. Wildcard associative keys support lookup/insert/delete but
reject ordered traversal and `foreach`, consistent with their untyped indices.

```systemverilog
module tb;
  int samples[];
  int pending[$];
  int totals[string];
  initial begin
    samples = new[3];
    foreach (samples[i]) samples[i] = i + 1;
    foreach (samples[i]) pending.push_back(samples[i]);
    totals["first"] = pending.pop_front();
    $display("samples=%0d pending=%0d first=%0d",
             samples.size(), pending.size(), totals["first"]);
    $finish;
  end
endmodule
```

Expected output: `samples=3 pending=2 first=1`.

## Remaining gaps

This feature inventory remains **partial**, not full array conformance:

- Multidimensional/jagged arrays, arbitrary user-defined key/element types,
  string-valued elements, typed unsigned/packed associative indices.
- Array ports and task/function array arguments/returns, hierarchical container
  access, complete static/automatic lifetime and reference semantics.
- Locator, reduction, sorting and other advanced array methods; keyed/default
  assignment patterns; queue slice lvalues; packed-element subselect writes.
- Full mutation-during-iteration semantics (`foreach` currently snapshots keys),
  complete event-region conformance and all array query functions.
- Native DVE container inspection and waveform dumping of container contents.

Unknown methods/invalid arities and unsupported multidimensional declarations
are diagnosed. Tests live in `tests/test_collections.py`; audit probes cover
allocation, queue operations and associative lookup independently.
