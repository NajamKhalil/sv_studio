# Contributing to sv_studio

Thanks for helping build an open-source SystemVerilog simulator. This project
is intentionally dependency-free and written in Python, so getting started
should be quick.

## Development setup

```bash
git clone https://github.com/NajamKhalil/sv_studio.git
cd sv_studio
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

If Python is not on `PATH`, invoke it by its full path. On this project's
Windows development machine that is:

```powershell
& "C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe" -m unittest discover -s tests -v
```

## Where to make changes

| Area | Files |
| --- | --- |
| Language syntax | `svstudio/lexer.py`, `svstudio/parser.py`, `svstudio/ast.py` |
| Preprocessor | `svstudio/preprocessor.py` |
| Elaboration | `svstudio/elaboration.py` |
| Value semantics | `svstudio/logic.py`, `svstudio/signals.py` |
| Runtime | `svstudio/expressions.py`, `svstudio/statements.py`, `svstudio/kernel.py` |
| Assertions | `svstudio/assertions.py` |
| System tasks / VCD | `svstudio/system_tasks.py`, `svstudio/vcd.py` |
| Driver | `svstudio/cli.py`, `svstudio/compiler.py` |

## Workflow

1. Open an issue describing the language feature or bug.
2. Add a failing test under `tests/`. Prefer small SystemVerilog snippets that
   can be simulated end-to-end; for broad language/runtime coverage, add a
   golden case to `tests/regression_cases.py` so CI compares the full output.
3. Implement the change with the smallest reasonable AST/runtime surface.
4. Run the full test suite and the example:
   ```bash
   python -m unittest discover -s tests -v
   python -m svstudio run -f examples/files.f -s tb --stats
   ```
5. Open a pull request with the test output and any limitations you are aware
   of.

## Coding conventions

- Python 3.10+ syntax, no runtime third-party dependencies
- Use type hints and `from __future__ import annotations` in new modules
- Keep diagnostics source-located; prefer `DiagnosticBag.warning/error` to
  silent fallback
- Keep simulation semantics in the runtime modules, not in the parser
- Add tests for both positive and negative cases where practical

## License

By contributing you agree that your work is licensed under the Apache License
2.0, the same license as the project.
