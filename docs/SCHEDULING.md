# Scheduling and program blocks (partial)

The simulator has separate active, inactive, NBA, reactive, re-inactive,
re-NBA, postponed and timed queues. Module processes run in active; a
`program ... endprogram` may be instantiated and its `initial` process
runs in reactive after the design's current active/inactive/NBA work.
Program processes awakened by an edge remain reactive. `#0` in a program
enters re-inactive; nonblocking assignments made by a program go through
re-NBA. Fork children of program processes retain reactive scheduling.
Existing `$strobe` output uses postponed processing.

The `program_reactive_nba` and `program_reactive_event` source audit probes
MATCH their targeted ordering expectations, and `tests/test_program_regions.py`
tests program `#0`, re-NBA and rejection of unsupported program processes.
The `clocking_block` audit probe is still REJECTED: clocking blocks and
skews are diagnosed rather than silently treated as ordinary nets.

This is **not full IEEE 1800 scheduling**. Preponed, observed and pre/post
NBA regions, clocking input sampling/output skew, full program port and
termination semantics, VCS race ordering, and interactions with all
assertion processes are not implemented. Source tests are not a licensed
VCS differential run; the installed Windows build has not been rebuilt.
