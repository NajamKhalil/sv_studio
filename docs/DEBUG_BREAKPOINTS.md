# Native debugger execution control (partial)

The native Tk simulation debugger now offers a **Step Source** toolbar/menu
action (F11). A paused process resumes, executes one procedural AST statement
and stops before the next; the current source line is highlighted. The
console supports:

```text
break line 12          # line in the selected hierarchy instance's source
break signal tb.ready  # pause on a resolved signal change
break time 100         # pause at 100 simulation time units
source-step
where
run
```

Line breakpoints suspend before a procedural statement, with its signal
side effects still pending. Signal and time breakpoints pause the kernel
after the corresponding event/callback. Breakpoints survive Restart,
which re-elaborates source and creates a new kernel. An opt-in
`DebugController` implements these stops; ordinary batch simulation does
not acquire debugger pause behavior.

**Missing:** source `next`/`finish`, subroutine call-stack frames and local
variable inspection, task entry/exit and assertion breakpoints, conditional
breakpoints, persistent breakpoint sessions, and exact VCS/DVE scheduler
ordering and UI. Source Step operates at AST statement granularity (including
delay statements), not necessarily one line per step or an IEEE scheduling
region. No installed Windows GUI audit has been run for this milestone.
