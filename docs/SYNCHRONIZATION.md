# Named events, mailboxes and semaphores (partial)

`event e;` declares a named event. `@(e)` waits for a subsequent `->e`
trigger; prior triggers are not remembered. Module-level and procedural
declarations are supported, including sharing a module event across initial
processes. Event changes are delivered through the simulator's signal event
listeners, not through a fixed time delay.

`mailbox m = new();` creates an unbounded integral-value mailbox;
`new(N)` sets a positive capacity (`new(0)` is unbounded). `put(v)` blocks
when full, and `get(v)` / `peek(v)` block when empty. `num()` reports the
current depth; `try_put`, `try_get` and `try_peek` return 1 on success and
0 otherwise. Output arguments are written only on a successful read.
`semaphore s = new(N);` creates N keys. `get(n)` blocks until n keys are
available, `put(n)` returns keys, and `try_get(n)` returns success/failure.
Counts must be known and nonnegative at construction and positive on
individual semaphore operations.

Handles must be initialized in their declaration, at module or procedural
scope. Waiters remain in separate kernel processes and are rechecked when
resources change, including when multiple waiters wake together. The
`named_event`, `mailbox_blocking` and `semaphore_blocking` probes match
their narrow timing expectations; `tests/test_synchronization.py` tests
blocking, nonblocking, early triggers and error paths.

**Not supported:** event aliases, `wait(e.triggered)`, nonblocking `->>`,
event variables passed through ports/tasks, mailbox/semaphore handle
assignment or aliasing, typed mailboxes and non-integral payloads, complete
fairness/race ordering, process cancellation, and full IEEE/VCS scheduling
parity. Unsupported methods and malformed operations fail visibly. The
installed Windows application has not been rebuilt with this subset.
