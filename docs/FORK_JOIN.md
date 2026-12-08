# Forked process groups (partial)

`fork ... join`, `fork ... join_any`, and `fork ... join_none` spawn one kernel
process per statement directly inside the fork. A `begin ... end` branch is
one process. `join` resumes the parent after all branches complete;
`join_any` resumes after the first without terminating siblings; `join_none`
continues immediately, and children can outlive the parent process. Forks
can nest and use matching `fork : name` / `join : name` labels. Branch scopes
share parent variables and preserve their lifetime while children remain
scheduled. Child processes respect actual delays and signal events.

Timing-sensitive `fork_join`, `fork_join_any` and `fork_join_none` source audit
probes match their narrow expectations. `tests/test_fork.py` checks all three
policies, nested groups, shared values, empty forks and syntax diagnostics.

**Missing:** `wait fork`, `disable fork` and named-block cancellation, process
handles/status and suspend/resume/kill, complete automatic-variable capture
and lifetime rules, full IEEE scheduling region ordering, race-resolution
guarantees and VCS differential validation. Unsupported cancellation syntax
is rejected; it does not silently do nothing. The installed Windows build
has not been rebuilt with this feature.
