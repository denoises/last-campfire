import argparse
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

from audio import prepare_audio
from build_native import build_lighting
from fire import Fire
from load_image import ATLAS_PAGE_SIZE, ATLAS_PATH, ROOT
from map_generate import STAMP_PIXELS
from person import Person


def create_pages(destination, frames, size):
    import pygame

    destination.mkdir(parents=True, exist_ok=True)
    width, height = size
    for start in range(0, len(frames), ATLAS_PAGE_SIZE):
        batch = frames[start:start + ATLAS_PAGE_SIZE]
        page = pygame.Surface((width * len(batch), height), pygame.SRCALPHA).convert_alpha()
        for index, path in enumerate(batch):
            image = pygame.image.load(path).convert_alpha()
            scaled = pygame.transform.scale(image, size)
            page.blit(scaled, (width * index, 0), special_flags=pygame.BLEND_RGBA_ADD)
        pygame.image.save(page, destination / f"{start // ATLAS_PAGE_SIZE}.png")


def prepare_assets(destination, atlases):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.display.init()
    pygame.display.set_mode((1, 1))
    source = ROOT / "image" / "low_settings"
    ground = destination / "new_ground"
    ground.mkdir(parents=True, exist_ok=True)
    try:
        for path in (source / "new_ground").glob("*.png"):
            tile = pygame.image.load(path).convert()
            pygame.image.save(pygame.transform.scale(tile, (STAMP_PIXELS, STAMP_PIXELS)), ground / path.name)
        for group in ("person", "person_take-throw", "person_with_tree"):
            for folder in sorted((source / group).iterdir()):
                if not folder.is_dir():
                    continue
                action = group == "person_take-throw"
                numbers = Person.ACTION_FRAMES if action else Person.WALK_FRAMES
                direction = folder.name.replace(" ", "_")
                prefix = direction if group == "person" else f"{group}_{direction}"
                paths = [folder / f"{prefix}{frame:04d}.png" for frame in numbers]
                create_pages(atlases / group / folder.name, paths, Person.SPRITE_PIXELS)
        frames = [source / "fire" / f"fire{frame:04d}.png" for frame in Fire.FRAME_NUMBERS]
        create_pages(atlases / "fire" / "all", frames, Person.SPRITE_PIXELS)
        shutil.copytree(source / "tree", destination / "tree")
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
        atlases = working / "animation_atlases"
        prepare_assets(assets, atlases)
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
            atlases: ATLAS_PATH.as_posix(),
            ROOT / "image" / "wildlife": "image/wildlife",
            ROOT / "image" / "axeman.png": "image",
            ROOT / "image" / "forest_props.png": "image",
            ROOT / "other" / "fonts": "other/fonts",
            audio: "other/sounds",
            ROOT / "bd" / "BD_for_axmans.db": "bd",
            ROOT / "nickname.txt": ".",
        }
        options = [
            "--onefile", "--windowed", "--noupx", "--noconfirm",
            "--name", "Axeman-Windows-x64",
            "--icon", str(ROOT / "other" / "axeman.ico"),
            "--distpath", str(args.output.resolve()),
            "--workpath", str(working / "work"), "--specpath", str(working),
            "--exclude-module", "numpy",
        ]
        for source, target in extras.items():
            options.extend(("--add-data", f"{source}:{target}"))
        lighting = build_lighting(working / "native")
        if lighting:
            options.extend(("--add-binary", f"{lighting}:native"))
        run([*options, str(ROOT / "main.py")])


if __name__ == "__main__":
    main()
