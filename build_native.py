import os
import shutil
import subprocess
from pathlib import Path

from load_image import ROOT


def build_lighting(output):
    source = ROOT / "native" / "axeman_lighting.c"
    output.mkdir(parents=True, exist_ok=True)
    result = output / "axeman_lighting.dll"
    flags = ["/nologo", "/O2", "/LD", "/MT", str(source), "/link", f"/OUT:{result}"]
    if shutil.which("cl.exe") and os.environ.get("VSCMD_ARG_TGT_ARCH") == "x64":
        subprocess.run(["cl.exe", *flags], cwd=output, check=True)
        return result

    installer = Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft Visual Studio" / "Installer"
    vswhere = installer / "vswhere.exe"
    if not vswhere.is_file():
        return None
    installation = subprocess.check_output(
        [str(vswhere), "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
        text=True,
    ).strip()
    if not installation:
        return None
    setup = Path(installation) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    if not setup.is_file():
        return None

    script = output / "compile.cmd"
    script.write_text(
        '@echo off\ncall "%AXEMAN_MSVC%" >NUL\nif errorlevel 1 exit /b 1\n'
        'cl.exe /nologo /O2 /LD /MT "%AXEMAN_C_SOURCE%" /link /OUT:axeman_lighting.dll\n',
        encoding="ascii",
    )
    env = {**os.environ, "AXEMAN_MSVC": str(setup), "AXEMAN_C_SOURCE": str(source)}
    subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(script)],
                   env=env, cwd=output, check=True)
    return result
