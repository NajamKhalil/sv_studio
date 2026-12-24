# DVE U-2023.03-SP1 native UI reference

The user-provided `G:\ProfessionalBackup\DVE-Documentation\dve_ug.pdf` is
**VCS DVE (Discovery Visualization Environment) User Guide,
U-2023.03-SP1, June 2023**. The accompanying DVE Release Notes and
Installation Guide are also U-2023.03-SP1. This matches the version of
the supplied VCS guide. It does not by itself establish the version of a
locally installed DVE executable. Do not redistribute the reference PDFs.

The user also supplied `Synopsys_VCS_DVE_Screenshots/` (29 PNGs plus
`SOURCES.csv` and `README.txt`). Those images are the visual baseline for
the current native Tk layout: classic gray dense chrome, compact fonts,
13x13 pixel-art toolbar icons, black waveform canvas with green scalar
traces / gray-cyan buses / red X regions, and the dialogs listed below.
The screenshots are not tracked as runtime resources; parity remains
**DVE-style and partial**, not pixel-exact Synopsys DVE.

| Document section | Described DVE behavior | Native status |
| --- | --- | --- |
| Ch. 2, pp. 2-2–2-5, Fig. 2-1 (PDF pp. 84–87) | One default TopLevel window: Hierarchy at left, Data next to it, Console at bottom, Source in remaining right workspace; Wave, List, Schematic, Watch, Stack, etc. are additional views/panes; active scope and simulation status in status bar | Partial: DVE-style TopLevel with nine-menu bar, two compact icon toolbars, Hierarchy and Variables panes, right notebook (Source, Wave, Schematic, Assertions, List, plus hidden-by-default Memory/Threads/Objects tabs), bottom console Log/History and `dve>` prompt, status bar. No Stack pane or exact pixel parity. |
| Ch. 2, pp. 2-8–2-14 (PDF pp. 90–96) | Multiple TopLevel windows, targeted new views, docking/undocking, drag/drop/maximization | Partial: Open Database opens a separate native Tk waveform window; views are notebook tabs, not dockable/maximizable targeted DVE windows. |
| Ch. 2, pp. 2-14–2-15 (PDF pp. 96–97) | Console Log and History tabs plus command line; DVE Tcl and UCLI | Partial: Log, submitted-command History, recall and `dve>` command entry; restricted native command subset, not a Tcl/UCLI interpreter or action history. |
| Ch. 2, p. 2-16 (PDF p. 98) | Watch pane appears when signals are added, shows current value and scope, remains independent of active scope | Partial: Data > Add to Watches opens native Watch tab; values refresh during simulation and survive restart; context menu and watcher toolbar added. No typed objects, per-thread watches or multiple Watch pages. |
| Ch. 2 / Ch. 9 (Memory, Objects, Threads) | Memory/MDA browser and editor, class object inspector, process/thread list | Partial: hidden-by-default native Memory tab (static arrays, radix formatting, cell edit dialog/console), Threads tab (kernel coroutine state/wait/location/steps), Objects tab (reachable module/local class handles and scalar field editing). No dynamic/associative/MDA structs, UVM/class arrays, call stacks, VCS thread IDs or VCS object-browser parity. See `docs/DVE_CONTROLS.md`. |
| Ch. 3, pp. 3-3–3-5 (PDF pp. 151–153) | Hierarchy scope navigation, type/text filters and linked Data pane | Partial: hierarchy tree with instance/module type column, case-insensitive filter preserving matching ancestors, context menu and Search for Signals/Instances dialog with wildcard/substring and scope-prefix search. No regular expressions, type categories or non-instance scope kinds. |
| Ch. 4, pp. 4-1–4-2 (PDF pp. 191–192) | Source view opened from selected scope, context menu or double-click | Partial: scope selection updates source; line-number gutter, clickable breakpoint gutter, current-statement highlight, keyword/comment/string/number coloring and context menu for breakpoint/scope/copy. No call-stack navigation or cross-probing. |
| Ch. 5, pp. 5-1–5-3 (PDF pp. 247–249) | Adding selected signals to the recent Wave view, or creating a Wave view | Partial: Wave tab with DVE-style Name/Value wave table, Group1/New Group rows, black canvas, green scalar traces, gray/cyan buses, red X/Z regions, markers A/B, zoom/scroll/cursor and view-save JSON. No VPD, independent multi-wave views or complete waveform feature set. |
| Appendix A, pp. A-1–A-8 (PDF pp. 1285–1292) | File, Edit, View, Simulator, Signal, Scope, Trace, Window, Help menus; File sessions/databases, View zoom, Window view management | Partial: all nine menus appear in documented order with working bounded actions: File (Open Database, Open File, sessions, view save, Execute Tcl Script, close/exit), Edit (search, filter, copy, clear log), View (zoom, pane toggles, refresh), Simulator (Setup, restart/run/stop/step, breakpoints, force/deposit/release, VCD dump), Signal (waves/lists/groups/watches, radix, bus, expressions, compare, breakpoints, force), Scope (filter/expand/collapse/source/schematic/search), Trace (conservative drivers/loads/value-change), Window (views/pane toggles) and Help (Contents/About). Not full DVE command coverage, docking or exact icon/theme parity; VPD/FSDB/FST dumps are rejected. |

This is a **DVE-style behavioral and layout baseline**, not a visual
pixel-match claim. The public [UT Austin DVE walkthrough](https://users.ece.utexas.edu/~patt/20s.382N/tools/vcs_manual.html)
independently confirms the hierarchy/signal/wave workflow but describes an
older installation. Future work: reconcile release-specific layout and
icon differences from the supplied screenshot set, then implement dockable
targeted views, complete preferences, VPD/FSDB support, deeper memory/MDA and
class-object semantics, call-stack/thread debugging and full DVE Tcl command
coverage.
