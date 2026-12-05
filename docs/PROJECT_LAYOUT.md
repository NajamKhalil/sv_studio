# Repository guide

Start with **[STATUS.html](../STATUS.html)** in the repository root for feature
status, evidence, the latest development handoff and next steps.

| Location | Contents |
| --- | --- |
| `svstudio/` | Python compiler, simulator, CLI and native desktop application |
| `tests/` | Unit, integration and simulation regressions |
| `examples/` | Runnable example designs and file lists |
| `docs/` | Installation, parity requirements and audit documentation |
| `docs/audit/` | Authoritative feature matrix and recorded audit evidence |
| `scripts/` | Build, verification, audit and status-generation tools |
| `packaging/` | Windows installer and executable packaging definitions |
| `.github/workflows/` | CI and release automation |
| `build/` | Local build environments, tools and generated working files (ignored) |
| `build/simulation-output/` | Archived loose simulation output from the root (ignored) |
| `dist/` | Installers, portable releases and Python distributions (ignored) |
| `sv_studio.egg-info/` | Generated editable-install metadata (ignored) |
| `DEVELOPMENT_STATUS.md` | Persistent engineering handoff; edit this source |
| `STATUS.html` | Generated, offline-readable status report |

Keep Python packaging/configuration files and entry-point documentation at the
root. Put new documentation in `docs/`, tools in `scripts/`, and disposable
simulation output in `build/simulation-output/`.

## Keeping the status current

After implementing and verifying a feature:

1. Update its status/evidence in `docs/audit/feature_matrix.json`.
2. Record tests, limitations and next steps in `DEVELOPMENT_STATUS.md`.
3. Run `python scripts/update_status.py`. This regenerates `STATUS.html` and
   synchronizes the feature matrix bundled with the native dashboard.

During development, run:

```powershell
python scripts/update_status.py --watch
```

The watcher regenerates the report within one second of saved source changes;
an open HTML page reloads every 30 seconds. Stop with Ctrl+C. Start the watcher
again in a new development session; it is not a Windows startup service.
Features are marked implemented only after their evidence is updated, not
inferred automatically from arbitrary source edits.

CI runs `python scripts/update_status.py --check` and rejects stale reports or
bundled inventories. Commit the generated HTML with each feature milestone.
The HTML contains the complete handoff, searchable inventory, weighted scores
and saved probe counts, and works by double-clicking it without a web server.
