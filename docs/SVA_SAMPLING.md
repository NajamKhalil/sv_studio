# SVA sampled-value / disable iff subset (partial)

Clocked concurrent properties accept `disable iff (expr)` after an explicit
`@(posedge signal)` or `@(negedge signal)` and before the property expression.
When the condition evaluates true, the sample is ignored (no assertion
pass/fail counted); pending simple implication/sequence state is cleared.
Changes to the disable condition between clocks also cancel pending state.
Unknown disable conditions fail explicitly in the current implementation.

Within these clocked properties, one-argument integral `$past(expr)`,
`$rose(expr)`, `$fell(expr)`, `$stable(expr)`, `$changed(expr)` and
`$sampled(expr)` use per-property, per-instance sample history. `$past`
returns X with no previous sample; `$rose`/`$fell` test the least significant
bit. Calls in short-circuited branches are still sampled each active clock.
Unsupported argument counts and calls nested in sampled arguments fail
visibly. The sampled functions outside clocked properties fail visibly.

**Not IEEE 1800/VCS parity:** values are captured when this kernel resumes
the assertion after the clock transition, **not in the IEEE preponed
region**; same-time updates and nonblocking assignments can therefore
produce different results from VCS. Sample history is reset by disable,
and one outstanding implication/sequence attempt is tracked rather than
all overlapping attempts. Complex temporal operators, `$past` depth and
clock arguments, sampled-value region controls, multi-clock properties,
and full `disable iff` scheduling/race semantics are not implemented.
Reference-release and VCS differential tests remain pending. The installed
Windows product has not been rebuilt for this milestone.
