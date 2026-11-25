# Minimal UCLI dump script accepted by sv_studio.
# `waves.vpd` is mapped to `waves.vcd` for the built-in VCD writer.
dumpfile -format vpd+ waves.vpd
dumpvars
run
quit
