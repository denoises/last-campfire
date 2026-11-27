import argparse
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

from audio import prepare_audio
from load_image import RENDER_DIVISOR, ROOT
from map_generate import STAMP_PIXELS
from person import Person


def prepare_assets(destination):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.display.init()
    pygame.display.set_mode((1, 1))
    sprite_size = (400 // RENDER_DIVISOR,) * 2
    sizes = {
        "fire": sprite_size,
        "new_ground": (STAMP_PIXELS,) * 2,
        "person": sprite_size,
        "person_take-throw": sprite_size,
        "person_with_tree": sprite_size,
    }
    try:
        for group, size in sizes.items():
            source = ROOT / "image" / "low_settings" / group
            target = destination / group
            for path in source.rglob("*.png"):
                frame = path.stem[-4:]
                if group in ("person", "person_with_tree") and frame.isdigit() and int(frame) not in Person.WALK_FRAMES:
                    continue
                output = target / path.relative_to(source)
                output.parent.mkdir(parents=True, exist_ok=True)
                image = pygame.image.load(path)
                image = image.convert() if group == "new_ground" else image.convert_alpha()
                pygame.image.save(pygame.transform.scale(image, size), output)
        shutil.copytree(ROOT / "image" / "low_settings" / "tree", destination / "tree")
    finally:
        pygame.display.quit()


def main():
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        raise SystemExit("Run the build with 64-bit Python on Windows.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    from PyInstaller.__main__ import run

    with tempfile.TemporaryDirectory(prefix="last-campfire-build-") as directory:
        working = Path(directory)
        assets = working / "low_settings"
        prepare_assets(assets)
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame

        pygame.mixer.init(44100, -16, 2, 1024)
        audio = working / "sounds"
        try:
            prepare_audio(audio)
            for track in ("fon.mp3", "gg.mp3"):
                shutil.copy2(ROOT / "other" / "sounds" / track, audio / track)
        finally:
            pygame.mixer.quit()
        extras = {
            assets: "image/low_settings",
            ROOT / "image" / "axeman.png": "image",
            ROOT / "other" / "fonts": "other/fonts",
            audio: "other/sounds",
            ROOT / "bd" / "BD_for_axmans.db": "bd",
            ROOT / "nickname.txt": ".",
        }
        options = [
            "--onefile", "--windowed", "--noupx", "--noconfirm",
            "--name", "Last-Campfire-Windows-x64",
            "--icon", str(ROOT / "other" / "axeman.ico"),
            "--distpath", str(args.output.resolve()),
            "--workpath", str(working / "work"), "--specpath", str(working),
            "--exclude-module", "numpy",
        ]
        for source, target in extras.items():
            options.extend(("--add-data", f"{source}:{target}"))
        run([*options, str(ROOT / "main.py")])


if __name__ == "__main__":
    main()
