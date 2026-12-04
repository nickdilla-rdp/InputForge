"""Воспроизводимая упаковка Windows: SDL2.dll из закреплённого wheel."""
from pathlib import Path
import subprocess
import sys
import sdl2dll

root=Path(__file__).resolve().parent
dlls=list(Path(sdl2dll.__file__).resolve().parent.rglob("SDL2.dll"))
if len(dlls)!=1:
    raise RuntimeError("Ожидалась одна SDL2.dll в пакете pysdl2-dll")
subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onefile","--windowed",
    "--name","InputForge","--icon","assets/inputforge.ico",
    "--add-data","assets/inputforge.ico;assets","--add-data","assets/controller.webp;assets","--add-data","assets/controller-ps.webp;assets",
    "--add-data","licenses;licenses","--add-binary",str(dlls[0])+";assets/sdl","launch.py"],cwd=root,check=True)
