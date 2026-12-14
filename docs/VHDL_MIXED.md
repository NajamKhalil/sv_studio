# VHDL and mixed-HDL subset (partial)

`.vhd` and `.vhdl` files are parsed as VHDL, not as Verilog. A strict frontend
supports one `entity` with `port` declarations and one matching `architecture`
with optional `signal` declarations and concurrent assignments. `in`/`out`
ports and signals can be `std_logic`, `bit`, `std_logic_vector` or `bit_vector`
with literal nonnegative `to`/`downto` ranges. Concurrent assignments accept
identifiers, single-bit and bit-string literals, parentheses, `not`, `and`,
`or`, `xor`, `nand`, `nor` and `xnor`. Case-insensitive VHDL names are normalized
to lower case.

For mixed HDL, list a Verilog/SystemVerilog source and a VHDL source together:

```text
vcs tb.sv gate.vhd -s tb -o simv
simv
```

A SystemVerilog module can instantiate a VHDL entity by its name and connect
ports through the ordinary instance scheduler. `vcs`/`simv` snapshots record
the VHDL source path and re-elaborate it on execution; both sources must
remain available. A VHDL entity can also be the top of a mixed project.
Unsupported constructs fail with a source-location diagnostic rather than
being ignored.

**Missing:** general VHDL grammar, processes, clocks, delta-cycle attributes,
generics, packages, configurations, VHDL component instantiation, resolved
IEEE `std_logic` nine-valued semantics and strengths, exact mixed-language
type/time conversion, full VHDL operator precedence, foreign VHDL calls,
SystemC and AMS language kernels or analog solver. VHDL is mapped to the
existing four-state digital simulation kernel; this subset is not IEEE VHDL
or VCS mixed-language parity. VCS differential validation and installed
Windows product verification remain outstanding.
