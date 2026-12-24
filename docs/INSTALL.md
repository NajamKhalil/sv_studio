# Installing SV Studio

## Windows application (no Python required)

1. Run `SVStudio-<version>-windows-x64-setup.exe`.
2. Complete the installation wizard.
3. Launch **SV Studio** from the Start Menu, or open a new terminal:

```powershell
svstudio doctor --desktop
svstudio demo -gui=dve
```

The installer is per-user and requires no administrator rights. It installs the
application and its Python/Tk runtime under `%LOCALAPPDATA%\Programs\SVStudio`,
adds that directory to the user PATH, creates Start Menu shortcuts, and
registers an uninstall entry in Windows Installed Apps. Close running SV Studio
applications before upgrading. Projects remain in your own directories.

The ZIP archive is also portable: extract it and invoke `SVStudio\svstudio.exe` directly, or use
`SVStudio\svstudio-desktop.exe` for the desktop entry point.

### Start a project anywhere

```powershell
svstudio examples "$HOME\Documents\counter-project"
cd "$HOME\Documents\counter-project"
vcs -f files.f -s tb -o simv
.\simv.cmd -gui=dve
```

`svstudio`, `vcs`, `simv`, `dve`, `vlogan`, `urg`, `vcd2vpd`, and `vpd2vcd` are
installed commands. File arguments refer to your project, not the application
installation or the source repository. `svstudio demo` uses installed
resources, so it works in any directory. `vlogan` writes a bounded native analysis
summary JSON, `urg` renders native coverage JSON reports, and the two VPD
converter commands intentionally print unsupported diagnostics; see
[utilities and environment limits](UTILITIES.md). The Start Menu application can open
source files, VCD waveforms, or the bundled counter demo.

Generated simulator launchers use the installed runtime and currently retain
source paths in snapshots. Installing the product does not yet turn simulation
snapshots into native compiled design binaries.

### Uninstall

Use **Settings > Apps > Installed apps > SV Studio > Uninstall**, or the
**Uninstall SV Studio** Start Menu shortcut. User projects are preserved.

## Python package

For Python-based installations, install a release wheel:

```powershell
python -m pip install .\sv_studio-0.1.0-py3-none-any.whl
python -m svstudio demo -gui=dve
```

This is a normal installation, not an editable link to a checkout. Console
commands are installed into Python's Scripts/bin directory; that directory must
be on PATH to use them without `python -m`. Tkinter is required for the desktop.
The standalone Windows application handles runtime and PATH installation itself.

## Building a release

From a source checkout on 64-bit Windows with Python 3.10+:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

This uses an isolated build environment and creates the wheel, source archive,
standalone application, and portable ZIP under `dist`. Build dependencies
require internet access. The Windows application includes a console executable
and a windowed desktop executable sharing one runtime.

To also build the native Windows installation wizard, install Inno Setup 6+
and supply its compiler:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -InnoCompiler "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

The resulting `*-setup.exe` includes install, upgrade, PATH registration,
Start Menu integration and a standard Windows uninstaller.

```powershell
python scripts\verify_distribution.py dist\SVStudio-0.1.0-windows-x64\SVStudio
```

The smoke test runs outside the repository with Python removed from PATH,
checks native Tk, runs the packaged demo, exports a project, compiles it, and
executes its generated simulator. Release CI also validates a clean wheel
installation outside the checkout.
