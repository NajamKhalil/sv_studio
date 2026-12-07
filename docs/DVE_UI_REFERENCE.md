# DVE U-2023.03-SP1 native UI reference

The user-provided `G:\ProfessionalBackup\DVE-Documentation\dve_ug.pdf` is
**VCS DVE (Discovery Visualization Environment) User Guide,
U-2023.03-SP1, June 2023**. The accompanying DVE Release Notes and
Installation Guide are also U-2023.03-SP1. This matches the version of
the supplied VCS guide. It does not by itself establish the version of a
locally installed DVE executable. Do not redistribute the reference PDFs.

| Document section | Described DVE behavior | Native status |
| --- | --- | --- |
| Ch. 2, pp. 2-2–2-5, Fig. 2-1 (PDF pp. 84–87) | One default TopLevel window: Hierarchy at left, Data next to it, Console at bottom, Source in remaining right workspace; Wave, List, Schematic, Watch, Stack, etc. are additional views/panes; active scope and simulation status in status bar | Partial: horizontal Hierarchy/Data/Source arrangement, bottom Console and status bar; Wave becomes a view when signals are added. Other view types absent. |
| Ch. 2, pp. 2-8–2-14 (PDF pp. 90–96) | Multiple TopLevel windows, targeted new views, docking/undocking, drag/drop/maximization | Missing; Tk splitters resize existing panes, but no docking or multiple TopLevel support. |
| Ch. 2, pp. 2-14–2-15 (PDF pp. 96–97) | Console Log and History tabs plus command line; DVE Tcl and UCLI | Partial: Log, submitted-command History and limited command entry; not a Tcl/UCLI interpreter or action history. |
| Ch. 2, p. 2-16 (PDF p. 98) | Watch pane appears when signals are added, shows current value and scope, remains independent of active scope | Partial: Data > Add to Watches opens native Watch tab; values refresh during simulation and survive restart. No typed objects, per-thread watches or multiple Watch pages. |
| Ch. 3, pp. 3-3–3-5 (PDF pp. 151–153) | Hierarchy scope navigation, type/text filters and linked Data pane | Partial: case-insensitive text filter on instance paths and module types, preserving matching ancestors; selection populates Data. No regular expressions, wildcard syntax, type categories or other scope kinds. |
| Ch. 4, pp. 4-1–4-2 (PDF pp. 191–192) | Source view opened from selected scope, context menu or double-click | Partial: scope selection updates source; Scope > Show Source focuses it. No execution location, breakpoints or full source interactions. |
| Ch. 5, pp. 5-1–5-3 (PDF pp. 247–249) | Adding selected signals to the recent Wave view, or creating a Wave view | Partial: selected Data signals open/activate native Wave view; zoom, scroll and cursor present. No independent/new views, VPD, complete waveform features. |
| Appendix A, pp. A-1–A-8 (PDF pp. 1285–1292) | File, Edit, View, Simulator, Signal, Scope, Trace, Window, Help menus; File sessions/databases, View zoom, Window view management | Partial: supported functional menu groups appear in documented order; File Exit, Edit Hierarchy focus, View waveform zoom, Simulator controls, Signal/Scope selection and Window Source/Wave. Unsupported actions and entire Trace/Help menus are not displayed as fake functionality. No DVE session/DB handling or exact command coverage. |

This is a **behavioral and layout baseline**, not a visual pixel-match
claim. The public [UT Austin DVE walkthrough](https://users.ece.utexas.edu/~patt/20s.382N/tools/vcs_manual.html)
independently confirms the hierarchy/signal/wave workflow but describes an
older installation. Future work: inspect the guide's menu/toolbar reference
appendix and figures at target resolution, then implement verified menus,
targeting, docking, session persistence and synchronized view interactions
with tests.
