import os
import shutil
import subprocess
from pathlib import Path

from load_image import ROOT


def build_lighting(output):
    output.mkdir(parents=True, exist_ok=True)
    names = ("axeman_lighting", "axeman_lighting_avx2", "axeman_scene")
    results = tuple(output / f"{name}.dll" for name in names)
    if shutil.which("cl.exe") and os.environ.get("VSCMD_ARG_TGT_ARCH") == "x64":
        for name, result in zip(names, results):
            architecture = ["/arch:AVX2"] if name.endswith("avx2") else []
            source = ROOT / "native" / f"{name}.c"
            subprocess.run(["cl.exe", "/nologo", "/O2", "/LD", "/MT", "/std:c11", *architecture, str(source),
                            "/link", f"/OUT:{result}"], cwd=output, check=True)
        return results

    installer = Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft Visual Studio" / "Installer"
    vswhere = installer / "vswhere.exe"
    if not vswhere.is_file():
        return ()
    installation = subprocess.check_output(
        [str(vswhere), "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
        text=True,
    ).strip()
    if not installation:
        return ()
    setup = Path(installation) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    if not setup.is_file():
        return ()

    script = output / "compile.cmd"
    script.write_text(
        '@echo off\ncall "%AXEMAN_MSVC%" >NUL\nif errorlevel 1 exit /b 1\n'
        'cl.exe /nologo /O2 /LD /MT "%AXEMAN_C_DIR%\\axeman_lighting.c" /link /OUT:axeman_lighting.dll\n'
        'if errorlevel 1 exit /b 1\n'
        'cl.exe /nologo /O2 /LD /MT /arch:AVX2 "%AXEMAN_C_DIR%\\axeman_lighting_avx2.c" '
        '/link /OUT:axeman_lighting_avx2.dll\n'
        'if errorlevel 1 exit /b 1\n'
        'cl.exe /nologo /O2 /LD /MT /std:c11 "%AXEMAN_C_DIR%\\axeman_scene.c" /link /OUT:axeman_scene.dll\n',
        encoding="ascii",
    )
    env = {**os.environ, "AXEMAN_MSVC": str(setup), "AXEMAN_C_DIR": str(ROOT / "native")}
    subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(script)],
                   env=env, cwd=output, check=True)
    return results
