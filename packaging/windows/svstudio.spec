# Build from the repository root: pyinstaller packaging/windows/svstudio.spec
from pathlib import Path

root = Path(SPECPATH).parent.parent
data = [(str(root / "svstudio" / "examples"), "svstudio/examples"),
        (str(root / "svstudio" / "resources"), "svstudio/resources")]
cli = Analysis([str(root / "packaging/windows/entry.py")],
               pathex=[str(root)], datas=data)
gui = Analysis([str(root / "packaging/windows/desktop_entry.py")],
               pathex=[str(root)], datas=data)
cli_pyz = PYZ(cli.pure)
gui_pyz = PYZ(gui.pure)
cli_exe = EXE(cli_pyz, cli.scripts, [], exclude_binaries=True,
              name="svstudio", console=True)
gui_exe = EXE(gui_pyz, gui.scripts, [], exclude_binaries=True,
              name="svstudio-desktop", console=False)
bundle = COLLECT(cli_exe, gui_exe, cli.binaries, gui.binaries, cli.datas, gui.datas,
                 name="SVStudio")
