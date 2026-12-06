# Development status and continuation handoff

Last updated: 2026-12-06.

## User requirements — preserve across sessions

- Build a complete Synopsys VCS-compatible simulator and proper native DVE,
  including CLI, scripting, behavior and UI parity.
- No HTML/browser UI substitutes, decorative features or silent no-op flags
  counted as implementation. Existing legacy compatibility shortcuts still need
  to be replaced.
- Deliver an installable application, not a repository-dependent workflow.
- Update this file as work progresses and before each handoff. The user may
  return after approximately five hours with "continue"; resume from here.
- Reference release not yet selected. Continue public manual research without
  blocking on that choice; distinguish verified behavior from intended parity.

## Current work

### 2026-12-06: on-demand HDL library source resolution

- Implemented PARTIAL `-y <directory>`, `-v <file>`, and ordered
  `+libext+.sv+.v` module lookup in `svstudio/cli.py` and `compiler.py`.
  Explicit source modules take precedence; missing dependencies are loaded
  recursively on demand, with unused directory files left unopened.
- Relative `-y`/`-v` paths in `-f` filelists resolve from that filelist.
  `vcs` snapshots store resolved library paths/suffixes for `simv` runtime
  re-elaboration. Invalid library locations and suffixes are diagnosed.
- Strengthened the old `library_cli` audit (formerly a no-op acceptance probe)
  to require an actual library-defined module, and added `-v` and `+libext`
  probes; all three MATCH. Current strict source audit: **35 MATCH,
  9 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **45 probes** (strict exit 1
  expected for remaining product gaps). **106 source tests pass** including
  seven new CLI library regressions.
- Matrix Missing → Partial, with limits in `docs/LIBRARIES.md`. No config/map
  libraries, work libraries, encrypted sources, complete compilation-unit
  precedence or VCS differential evidence. Installed Windows binaries were
  not rebuilt; source-side evidence only.
- Next: expand library semantics and error handling, then test against a
  licensed VCS release when available; other queued language and DVE gaps
  remain. Regenerate root status after metadata changes.

### 2026-12-06: module-scoped user-defined integral types

- Implemented a PARTIAL enum/typedef/packed struct/packed union subset.
  Module-scoped integral typedef aliases and enum constants (explicit values
  and implicit increments); packed member layouts, reads/writes, nested member
  traversal, whole aggregate copy, and combinational field sensitivity.
- `struct_enum` audit changed REJECTED → MATCH; source audit now **32 MATCH,
  10 REJECTED, 1 UNVERIFIED_ACCEPTANCE** (43 probes). Strict exit 1 remains
  expected for the remaining gaps. Added 7 end-to-end regressions.
- Fixed a prior container-milestone lexer regression: assignment patterns
  (`'{...}`) now tokenize; full suite **99 tests passed**. Installed Windows
  binaries were not rebuilt or independently audited.
- Feature inventory changed Missing → Partial; limitations in
  `docs/USER_TYPES.md`. Not yet supported: unpacked/tagged aggregates, typed
  arrays/ports/routine arguments, procedural typed declarations, enum methods,
  enum assignment/cast restrictions, full assignment patterns, DVE type views.
- Next: broaden typing across ports/procedural scopes and arrays, implement
  enum methods and type checking, then add reference-VCS differential checks.
  Previously queued macro defaults/token pasting and other parity gaps remain.

### 2026-12-05: dynamic arrays, queues and associative arrays

- User selected containers ahead of the previously queued macro-default task.
- Added runtime storage in `svstudio/collections.py`, AST/parser support,
  elaboration, evaluation, assignment and procedural execution integration.
- Implemented one-dimensional integral-element dynamic allocation (`new[n]`,
  retaining/resizing with `new[n](old)`), value copies, indexing, size and delete.
- Implemented bounded/unbounded queues, insertion/deletion, push/pop at both
  ends, `$` indexing, concatenation, assignment patterns and queue read slices.
- Implemented associative integer-family/string/wildcard keys, value copying,
  exists/num/size/delete and ordered first/last/next/prev for typed keys.
  Missing reads do not insert; unknown keys do not write.
- Added local container/scalar declarations, foreach indices, for-loop
  declarations, basic string variables for key traversal, NBA capture and
  change-event/combinational sensitivity. Fixed the pre-existing increment AST
  literal (i++ previously added zero) and signed decimal formatting.
- Full conformance remains PARTIAL. `docs/ARRAYS.md` lists the supported syntax
  and gaps: multidimensional/arbitrary types, ports/routine array arguments,
  advanced methods, full lifetime/ref semantics, hierarchical containers,
  iteration under mutation, packed-element writes and native DVE array views.
  Dynamic allocations currently have an explicit 1,000,000-element ceiling.
- Verification: **92 tests passed**, including **13 new container regressions**.
  Counter: count=6 at time=72, 7 assertion passes, 0 failures.
- Strict source audit: **31 MATCH, 11 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across
  43 probes; strict exit 1 is expected for remaining product gaps. Formerly
  rejected dynamic_array now MATCH; two added probes (queue_operations and
  associative_array) both MATCH. No mismatch/timeout/harness error.
- Feature inventory changed Missing → Partial; source and packaged evidence,
  native-dashboard inventory and root HTML are refreshed. Installed binaries
  remain older; rebuilding/upgrading them is still pending.
- Exact next work: complete array ports/routine arguments and hierarchical
  container lookup before claiming full support; add mutation/alias/lifetime
  regressions and multidimensional/type coverage. Macro defaults/token pasting
  remain queued, along with the other parity gaps. Regenerate status after
  each milestone; preserve historical installed-audit evidence.

### 2026-12-05: repository organization and live HTML status

- Root entry point: `STATUS.html`, generated from the authoritative feature
  matrix, this handoff and recorded probe evidence. Includes searchable feature
  tables, counts, weighted inventory scores, latest milestone and full handoff.
- `scripts/update_status.py` regenerates the page and synchronizes the packaged
  matrix. `--watch` refreshes saved metadata changes within one second; the HTML
  reloads every 30 seconds. `--check` detects stale output and now runs in CI.
  Feature statuses must still be updated honestly after implementation/testing.
- Folder layout documented in `docs/PROJECT_LAYOUT.md`, linked from README and
  HTML. Loose root VCD outputs moved to ignored `build/simulation-output/`.
  Existing build tools, release distributions and editable-install metadata
  retained in their appropriate locations.
- Workflow added to AGENTS.md and Makefile (`status`, `status-watch`).
- Verification: **79 tests passed**, including HTML escaping and stale-output
  detection when the handoff, feature matrix or probe evidence changes.
  `git diff --check` passed with only Windows line-ending notices.
- Development status watcher is intended for this session (maximum 24 hours);
  restart `python scripts/update_status.py --watch` in future sessions.
- Source-side directive work from the preceding milestone is included in the
  requested Git publication. Installed binaries still await rebuilding.
- Exact next implementation task remains macro default arguments, followed by
  token pasting/multiline calls; regenerate STATUS.html at each milestone.

### 2026-12-05 continuation: source-position-aware directive enforcement

- Implemented per-emitted-line directive metadata carried through lexer tokens
  to identifiers/ports and module timescales. Repeated includes retain distinct
  expansion state even when original file/line locations are identical.
- `default_nettype wire/tri/none` now controls scalar implicit nets in supported
  continuous-assignment destinations, module connections, primitive terminals
  and untyped ports. `none` produces source-located elaboration errors; unresolved
  bare RHS/procedural references under `none` are also diagnosed, with routine
  arguments and return variables recognized.
- `resetall` restores wire and clears current timescale for subsequent modules,
  preserving macros. Simulation selects the top module's captured timescale
  unless overridden on the command line. Mixed-instance timing remains missing.
- Active includes share state; inactive/commented directives do not alter it.
  Invalid directives and unsupported default net resolution types fail visibly.
  Separate input files retain the existing separate preprocessing-unit behavior.
- Preserved and used the pre-existing Parser default_nettype parameter change.
- Updated README, audit summary, dashboard source matrix and packaged fallback.
  Status stays partial and inventory scores stay unchanged: inline directives,
  complete ANSI/non-ANSI port-kind rules, implicit-net generate scoping,
  hierarchical name validation and other net resolution types remain incomplete.
  Other ignored directives do not gain semantics merely through `resetall`.
- Verification: **77 tests passed** (14 new frontend regressions); counter example
  printed count=6 at time=72, 7 assertion passes, 0 failures. `git diff --check`
  passed with only Windows line-ending notices.
- Installed binaries have not been rebuilt; this milestone is source-side.
  Historical probe JSON was not regenerated; new evidence is in
  `tests/test_frontend.py`. No background work is pending.
- Exact next task: continue step 9 with function-like macro default arguments,
  including empty/omitted actuals and source-located invalid-call regressions;
  then token pasting/multiline calls. Re-run the suite and counter, update both
  dashboard matrices and this handoff. Port/generate scope conformance and
  frozen dashboard audit execution remain follow-ups before installer rebuild.

### 2026-12-05 continuation: function-like macro correctness

- Fixed macro invocation offsets that discarded source following inline calls.
- Argument scanning now handles nested parentheses/brackets/braces and quoted
  commas/escapes; invalid/missing argument lists and arity are source-diagnosed.
- Function-like definitions require adjacent `(`; object macros with parenthesized
  bodies stay object-like. Formal substitution is simultaneous and preserves
  ordinary quoted strings.
- Dashboard source and bundled matrix notes updated; macro status remains partial
  and the existing inventory score is unchanged. That score is an inventory
  heuristic, not an overall VCS replication measurement.
- Verification: 63 tests passed, including an end-to-end nested macro simulation;
  counter example printed count=6 at time=72 with 7 assertion passes, 0 failures.
  `git diff --check` passed (only Windows line-ending notices).
- Next at that checkpoint (now implemented above for the supported subset):
  source-position-aware `default_nettype`/`resetall` state and elaboration.
- Still outstanding: macro defaults/token pasting/multiline invocations,
  dashboard frozen audit re-run support, installed rebuild, and deeper
  force/release conformance (variable release retention/RHS tracking/bit masks).
  Previous force/release probe passing does not establish complete semantics.

**VCS/DVE audit completed: full compatibility FAILS.** Read
`docs/VCS_DVE_AUDIT.md` before choosing the next implementation task.
The audit identified correctness bugs in accepted code, not just absent
advanced features. It supersedes the earlier implication that the passing
44-test suite established a sound simulation baseline.

### Post-audit fixes and live dashboard (2026-12-04, same session)

Implemented and regression-tested fixes for high-impact correctness defects
found by the audit (source-side; installed binaries not rebuilt):

- $fopen read modes no longer truncate existing files; invalid/missing opens return 0.
- Unknown/unsupported system tasks now produce diagnostics and nonzero exit.
- logic/reg defaults initialize to X; bit defaults to 0 and coerces X/Z to 0.
- Integer type widths fixed (byte/shortint/int/longint = 8/16/32/64).
- Separate declarators keep independent initializers.
- Unbased unsized literals ('0/'1/'x/'z) fill by context width.
- Unknown-condition ternary merges bitwise when branches agree.
- Signed >>> uses arithmetic shift for signed operands.
- Scheduler/lifecycle: #0 inactive region, $strobe postponed, final runs at close,
  $finish stops current block, NBA/event ordering corrected.
- Task body delays suspend when called as statements; output args copied back.
- posedge/negedge treat X/Z edges conservatively.
- $test$plusargs prefix matching fixed.
- Timescale multiplier applied (e.g. 10ns/1ps).
- Assertion pass-action syntax (assert(...) stmt;, assert(...) else ...) accepted.
- Minimal unpacked memory storage/read/write and $bits(memory) support added.
- UCLI script handling: run [N], quit/exit/finish, dumpfile/dumpvars subset;
  invalid commands and native VPD/FSDB/FST dump requests are diagnosed.
- Non-yielding-process statement-limit guard added (prevents forever-zero-time hangs).
- force/release implemented for variables, nets and bit/part selects; forced value
  overrides drivers until release (first newly added missing feature).
- Basic gate primitives (and/nand/or/nor/xor/xnor/not/buf) lowered to continuous
  assigns; constant continuous assigns no longer loop forever (second new feature).

Live native feature dashboard added:
- svstudio dashboard opens a Tk window (no browser/HTML).
- Inventory: docs/audit/feature_matrix.json (117 features in 5 areas).
- Weighted score: implemented 1.0, partial 0.5, broken 0.25, missing/no-op/unverified 0.
- Current self-assessment: **32.1% overall**; Compiler/HDL 30.7%, Runtime 75.0%,
  Verification 7.7%, CLI 57.1%, DVE GUI 17.6%. This is not certified conformance.
- Refresh re-reads evidence; "Re-run audit" reruns bounded probes in background;
  Export CSV writes the full matrix. Packaged fallback copies live in
  svstudio/resources and are included in wheel and Windows build.

Current targeted probe status after container implementation: **31 MATCH, 11 REJECTED, 1 UNVERIFIED_ACCEPTANCE, 0 MISMATCH, 0 TIMEOUT** (43 probes).
Remaining REJECTED items are missing major subsystems (packages/imports, interfaces,
classes/randomization, structs/enums, fork/join/process control,
covergroups/coverage DB/CLI, full SVA/disable iff, switch primitives/UDP, coverage/library/Xprop
CLI flags, DVE sessions, etc.). Full VCS/DVE parity is still not achieved.

Productization of the native desktop/CLI application on Windows is complete for
this milestone. **The standalone application is built, verified and installed
at `C:\Users\najam\AppData\Local\Programs\SVStudio`.**

Open a new PowerShell window and run `svstudio demo -gui=dve`, or launch
**SV Studio** from the Start Menu. Python and a source checkout are not required.

### Implemented

- Python event-driven simulator, four-state values, partial SystemVerilog,
  elaboration, basic assertions and VCD output.
- Resumable `Kernel.advance(until_fs, budget)` preserving pending events/NBA work.
- Native Tk desktop debugger: run/pause/time-step/restart, hierarchy, signal
  inspection, source listing, live waveforms and a small command console.
- Native VCD post-processing: selection, zoom, cursor; VCD reader preserves
  scopes, aliases, timescale and raw time ticks.
- CLI `-gui=dve` uses native desktop; legacy `gui.py` exporter is not on that path.
- Installed resource commands: `svstudio demo`, `svstudio examples <directory>`,
  `svstudio doctor [--desktop]`, `svstudio desktop`.
- Desktop welcome window opens design sources, VCD files or packaged counter demo.
- Wheel packages example sources and desktop/CLI entry points.
- PyInstaller distribution bundles Python/Tk with separate console and windowed
  executables. Frozen `vcs` generates `.cmd` launchers using the installed runtime.
- Inno Setup per-user installer: native wizard, PATH, Start Menu, Installed Apps,
  standard uninstaller. ZIP is the portable distribution.
- Release workflow builds and checks wheel, portable application and installer.

### Verification completed

- Compatibility audit: 41 targeted probes run against both source and installed
  runtime, with identical results: **1 match, 22 mismatches, 16 rejected
  features/commands, 1 timeout, 1 accepted-but-unverified tool switch**.
- Full available O-2018.09-SP2 help transcript inventoried: 278 option headings
  (130 unsupported, 121 treated only as user plusargs, 13 ignored, 13 partial,
  1 conflicting meaning). These are static classifications, not semantic tests.
- Probe evidence: `docs/audit/probe_results.json` and
  `docs/audit/installed_probe_results.json`; option inventory:
  `docs/audit/command_catalog.csv`.
- Critical newly reproduced defects include `$fopen(...,"r")` truncating its
  input, silent unknown system tasks, wrong type widths/defaults, task delays
  ignored, incorrect scheduler/lifecycle behavior and an uninterruptible
  non-yielding process. The file-open probe used disposable temporary data.
- The 44 existing tests were rerun during this audit and still pass despite
  these failures. Do not equate that result with compatibility.
- Audit-only changes: no simulator fixes or rebuilt installed binaries.

- 44 unit/integration tests passed on Windows, including real Tk debugger
  stepping/restart and packaged-example/export tests.
- Counter example: `count=6 at time=72`, 7 assertions passed, 0 failed.
- Wheel, source archive, PyInstaller bundle and native Inno Setup installer built.
- Native installer lifecycle passed: actual install, PATH registration,
  Start Menu shortcut, windowed executable startup, counter demo and uninstall.
- Wheel installed successfully in a clean external virtual environment;
  both `demo` and `doctor --desktop` passed outside the checkout.
- Portable standalone application copied to a temporary path with spaces,
  with Python removed from PATH: runtime/Tk checks, example export,
  `vcs.cmd` compilation, generated simulator execution and CLI help all passed.
- Normal per-user installation completed. `Get-Command` resolves `svstudio`,
  `vcs`, `simv`, and `dve` to the installed application directory.
- Installed `svstudio doctor --desktop` and `svstudio demo` passed from outside
  the repository using the registered PATH.
- `git diff --check` passed (only normal Windows line-ending notices).

### Verification commands for future changes

1. Standalone smoke test (passed; Windows environment-variable case handling
   in the harness was fixed). It copies the application outside the checkout,
   removes Python from PATH, checks Tk/resources, exports a project, compiles it
   and runs its generated launcher:

   ```powershell
   & "C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe" scripts\verify_distribution.py dist\SVStudio-0.1.0-windows-x64\SVStudio
   ```

2. Native installer lifecycle (passed). Reproduction command
   **requires an account without SV Studio installed**; the current user now
   has the real application installed. Do not uninstall the user's product
   merely to rerun this check. Run in CI/a clean account instead:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify_installer.ps1 -Installer G:\Git\sv_studio\dist\SVStudio-0.1.0-windows-x64-setup.exe -TestRoot C:\Users\najam\AppData\Local\Temp\opencode
   ```

   This checks install, PATH, shortcut, actual windowed executable launch, demo
   and uninstall; it removes its test installation afterward.

3. Installed wheel verification environment:
   `C:\Users\najam\AppData\Local\Temp\opencode\svstudio-wheel-check`.
   Wheel verification passed using `-m svstudio demo`
   and `-m svstudio doctor --desktop` from outside the checkout.
4. Rebuild and upgrade the installed application after future runtime changes.
   Source edits alone do not change the installed binaries.

The original 44-test suite and distribution checks pass, but the compatibility
audit has many unresolved failures. Fix the audit findings with meaningful
regressions. Repeat the affected checks after changes.

Audit reproduction:

```powershell
python scripts/audit_compatibility.py --strict
python scripts/audit_compatibility.py --executable "$env:LOCALAPPDATA\Programs\SVStudio\svstudio.exe" --output docs/audit/installed_probe_results.json --strict
```

`--strict` returns nonzero for any non-matching probe. Without it the script
writes an audit report and exits zero even when incompatibilities are found.

## Built artifacts (ignored by Git)

- `dist/SVStudio-0.1.0-windows-x64-setup.exe` — native Windows installer.
- `dist/SVStudio-0.1.0-windows-x64.zip` — portable application.
- `dist/SVStudio-0.1.0-windows-x64/SVStudio/` — staged application.
- `dist/sv_studio-0.1.0-py3-none-any.whl` — Python wheel.
- `dist/sv_studio-0.1.0.tar.gz` — source distribution.

The installed product is confirmed in the normal per-user installation location.
Current release ZIP SHA256:
`AD47A1667B0E931C05662BD395FA3CFABD620AF9752A839CF96E856C34988FEA`.
Regenerate hashes after rebuilding; they are not permanent identifiers.

## Build and environment

- Repository: `G:\Git\sv_studio`; PowerShell on Windows.
- Python: `C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe`.
- Build environment: `build/packaging-env`.
- Inno Setup 6.7.4 compiler installed as a build tool at
  `G:\Git\sv_studio\build\inno-setup\ISCC.exe`.
- Inno installer was downloaded from the official GitHub release and its
  Authenticode signature validated before installation.
- Local PowerShell execution policy requires `-ExecutionPolicy Bypass` for
  these build/test scripts; no global policy change is needed.
- Rebuild:

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Python "C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe" -InnoCompiler "G:\Git\sv_studio\build\inno-setup\ISCC.exe"
  ```

- No background jobs are pending at this checkpoint.
- Optional full VCS PDF download stalled and was stopped. The audit uses the
  accessible full help transcript, indexed manual excerpts and public product
  references; full manuals and a licensed reference run remain outstanding.
- Changes are uncommitted. Preserve existing work; do not reset/clean the repo.
- Release binaries are ignored by Git. Preserve/rebuild `dist` when handing
  an installer to the user; the repository contains the build recipes.

## Major remaining product gaps

- Full DVE visual/interaction parity, source breakpoints/stepping, driver tracing,
  session persistence and scalable waveform rendering.
- Full UCLI/Tcl interpreter and real force/release behavior.
- Native compiled design executables: snapshots still retain source paths and
  re-elaborate. Packaging the runtime is not native compilation of designs.
- Native VPD/FSDB/FST databases.
- Full IEEE language/scheduling conformance, interfaces/classes/UVM,
  constrained randomization, advanced SVA, coverage, SDF/timing, DPI/PLI/VPI,
  low-power and performance/multicore capabilities.
- Detailed, versioned requirements extraction from full VCS/DVE manuals.

See `docs/VCS_PARITY.md` for research sources and baseline requirements,
`docs/INSTALL.md` for installation, and `AGENTS.md` for development direction.

## Exact next development steps

Steps 1-6 below were completed in the post-audit fix session; keep them for
traceability. Continue from step 7 for new feature work.

1. DONE: `$fopen` read mode no longer truncates input; read/write/append regressions.
2. DONE: unsupported system tasks diagnosed; runtime errors set exit status.
3. DONE: type widths/defaults/coercion and declarator/memory basics.
4. DONE: scheduling/lifecycle/task suspension/timescales and bounded execution.
5. PARTIAL: shared debugger commands remain; force/release now implemented.
6. DONE: audit matrix and live dashboard created; installed binaries not rebuilt.

Next missing features, one at a time (update the dashboard matrix after each):

7. DONE: force/release for variables, nets and selects.
8. DONE: basic gate primitives (and/nand/or/nor/xor/xnor/not/buf).
9. Parameterized/function-like macros and `default_nettype/`resetall directives
   (PARTIAL: macro argument correctness and wire/tri/none/resetall enforcement
   tested; next implement macro default arguments, then token pasting/multiline
   calls; full directive/port/generate semantics remain incomplete).
10. `enum` and packed `struct` declarations with typedef (AST + elaboration tests).
11. PARTIAL: dynamic arrays, queues and associative arrays now have runtime
    storage, core methods, copy/iteration/events and 13 regressions. Continue
    from the latest container milestone above for full conformance gaps.
12. Coverage counters with `-cm` instrumentation and a minimal coverage DB/URG.
13. DVE source breakpoints and shared debugger command layer, then session save/load.
14. Rebuild/upgrade the installed Windows binaries after the relevant checks pass.

Keep updating this handoff and the dashboard matrix at each milestone. Do not
erase failed audit evidence without recording which change and regression resolves it.

Keep updating this handoff at each milestone. Do not erase failed audit evidence
without recording which implementation change and regression resolves it.
