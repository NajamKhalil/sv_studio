# VCS and native DVE parity

**2026-12-04 audit verdict: full parity is not achieved.** See
[the detailed audit](VCS_DVE_AUDIT.md) for 41 reproduced probes, the documented
command inventory, correctness defects and the VCS/DVE feature matrix.

## Required product

The user requires an exact VCS replica: actual simulator behavior, compilation,
CLI, scripting, and a proper native desktop DVE with full feature coverage.
HTML viewers, browser shells, ignored switches, simulated UI controls, and
substituting VCD for a requested binary format do not satisfy this requirement.
The existing dependency-free Python architecture describes today's code, not
an architectural justification for reducing the requested product.

This document is an initial research baseline, not an exhaustive command
catalog or a claim that parity has been implemented.

## References discovered on 2026-12-03

| Reference | Use and evidence status |
| --- | --- |
| [Synopsys VCS product page](https://www.synopsys.com/verification/simulation/vcs.html) | Read. Current high-level feature inventory; not a command specification. |
| [UT Austin VCS/DVE tutorial](https://users.ece.utexas.edu/~patt/22s.382N/tools/vcs_manual.html) | Read. Native compilation, interactive/post-processing modes, hierarchy, signals, wave windows, source navigation, saved configuration. Contains historical VirSim material as well as DVE instructions; check against a release-specific DVE guide. |
| [VCS/VCSi user guide hosted by UT Austin](https://users.ece.utexas.edu/~patt/10s.382N/handouts/vcs.pdf) | Located through search; full manual not yet reviewed. Historical command/behavior reference, not proof of current-release behavior. |
| [Washington University VCS tutorial](https://classes.engineering.wustl.edu/ese461/Tutorial/synopsys_vcs_tutorial.pdf) | Located through search; screenshots and stepping workflows to review. |
| [Washington State Synopsys tutorial](https://eecs.wsu.edu/~ee587/HomeWork/Synopsys%20basic%20steps.pdf) | Located through search; identifies installed DVE manual as `doc/UserGuide/pdf/dve_ug.pdf`. Full DVE manual still to acquire/review. |
| [IEEE 1800-2023](https://standards.ieee.org/ieee/1800/7743) | SystemVerilog language specification; identified through search, full standard not yet reviewed. |
| [Accellera IEEE standards access](https://www.accellera.org/downloads/ieee) | Official access route for SystemVerilog, SDF, UPF, and related standards. |

IEEE 1800 defines language syntax and semantics. VCS user/command guides define
product switches and extensions. DVE guides define debugger/UI behavior.
Keep these sources separate and attach document version/section references to
individual requirements as they are researched.

## User-provided reference set (2026-12-06)

`G:\ProfessionalBackup\VCS\VCS-Documentation` contains the Synopsys
**VCS User Guide, U-2023.03-SP1** and **VCS Release Notes, U-2023.03-SP1**
(PDF document titles), plus UCLI, coverage and other manuals. This identifies
the version of the supplied VCS documents, not necessarily the installed VCS
or DVE. No dedicated `dve_ug.pdf` or release-matched DVE screenshots were
found in that VCS folder. The user subsequently supplied
`G:\ProfessionalBackup\DVE-Documentation`, which **does** include the
U-2023.03-SP1 DVE User Guide, Release Notes and Installation Guide.
See [the guide-specific UI inventory](DVE_UI_REFERENCE.md). The
[UT Austin DVE walkthrough](https://users.ece.utexas.edu/~patt/20s.382N/tools/vcs_manual.html)
documents File > Open Database, hierarchy/signal browsers, Signal > Add to
Waves, waveform zoom/time controls, Simulator step time and source navigation;
it is historical, not U-2023.03-SP1 UI evidence.

The native debugger now has working Simulator/Signal/View menus, resizable
hierarchy and objects panes, instance-linked source display, waveform zoom,
horizontal scrolling and a time cursor. These are incremental controls, **not**
release-matched DVE layout, styling, database handling or full workflows.
Next compare the guide's actual figures and menu/toolbar reference against
each native view/control and confirm the installed reference tool version.

## Initial capability inventory

Implementation update: `desktop.py` now provides native Tk interactive and
post-processing windows. `Kernel.advance()` preserves state across bounded
execution batches and time boundaries. CLI GUI commands use these windows.
The initial inventory below records the pre-implementation baseline; full
UCLI, breakpoints, native compilation, binary databases and exact visual parity
are still outstanding. The small debugger console is not a Tcl interpreter.

| Area | Required coverage | Current baseline |
| --- | --- | --- |
| Compilation and CLI | VCS compile/elaborate/run flow, filelists, libraries, defines, debug instrumentation, diagnostics, incremental/native build artifacts | Python pipeline; partial options; source/options snapshot re-elaborated at startup |
| Language/runtime | IEEE scheduling regions, types, arrays, packages, interfaces, classes, processes, timing, system tasks | Practical subset only |
| Verification | UVM, constraints/randomization, full SVA, functional and code coverage, coverage merging/reporting | Basic assertions, bounded class constraint solver and a minimal built-in UVM test-phase subset; full library/solver missing |
| Native DVE | Desktop menus/toolbars, dockable hierarchy, objects, source, waveform windows, console, session configuration | Static HTML/SVG waveform viewer |
| Interactive debug | Pause/run/stop, time and source stepping, breakpoints, inspection, force/release, restart, synchronized source/waves, driver tracing | Batch run; no integrated debugger |
| UCLI/Tcl | Real interpreter, scripts and interactive commands controlling the simulator | Minimal dumpfile extraction |
| Waveform databases | Correct format readers/writers, hierarchy, precision, large traces, cursors, search, radix, groups and saved views | VCD; viewer caps displayed signals at 24 |
| Gate-level timing | Specify/timing checks, SDF annotation, delay selection and timing diagnostics | Not implemented to parity |
| Foreign/mixed-language interfaces | DPI/PLI/VPI and relevant VCS mixed-language flows | Requires detailed audit and implementation |
| Advanced simulation | Save/restore, X propagation, low-power/UPF, multicore simulation, partition/distributed compilation | Not implemented to parity |
| Current product capabilities | Dynamic test loading, dynamic performance optimization, intelligent coverage optimization, SDC-aware verification and external-tool integrations | Product page identifies these; detailed specifications still needed |

## Implementation criteria

1. Build a versioned requirements matrix from the full manuals: command,
   arguments, defaults, side effects, errors, artifacts and reference section.
2. Implement a controllable simulation/debug service shared by CLI and native
   DVE. GUI actions must affect actual simulator state.
3. Implement the desktop UI with native desktop widgets/rendering, matching
   documented DVE layout and interactions. Select the toolkit explicitly.
4. Develop the compiler/runtime toward actual native executable generation and
   language conformance; a launcher that reparses source is not native parity.
5. Validate requirements using meaningful semantic and end-to-end tests.
   Existing tests establish only the implemented subset. Where available,
   compare against the selected VCS release and record observed differences.
6. Track unsupported behavior explicitly. Do not count no-op flags, renamed
   file extensions, or decorative controls as completed capabilities.

Exact release-specific parity remains unverified until a reference release and
its detailed manuals/behavior have been established. Public research can
continue in the meantime.
