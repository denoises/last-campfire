from array import array
from pathlib import Path
import wave

import pygame

from load_image import ROOT


SOUNDS = ROOT / "other" / "sounds"
SEGMENTS = {
    "fire_loop": ("fire.mp3", 22.0, 34.0, 0.55),
    "pickup": ("take-throw.mp3", 0.13, 0.54, 0.0),
    "throw": ("take-throw.mp3", 0.81, 1.37, 0.0),
    "step": ("walk.mp3", 0.68, 0.81, 0.0),
}


def create_segment(filename, start, end, blend):
    samplerate, _, channels = pygame.mixer.get_init()
    original = pygame.mixer.Sound(SOUNDS / filename)
    first = round(start * samplerate) * channels
    last = round(end * samplerate) * channels
    segment = array("h", original.get_raw()[first * 2:last * 2])
    if filename == "walk.mp3":
        segment = array("h", (max(-32768, min(32767, sample * 6)) for sample in segment))
    if blend:
        frames = round(blend * samplerate)
        count = frames * channels
        overlap = array("h")
        for sample in range(count):
            fraction = (sample // channels) / (frames - 1)
            overlap.append(round(segment[-count + sample] * (1 - fraction) + segment[sample] * fraction))
        return overlap + segment[count:-count]

    frames = round(0.021 * samplerate)
    for frame in range(frames):
        gain = frame / frames
        for channel in range(channels):
            head = frame * channels + channel
            tail = len(segment) - (frame + 1) * channels + channel
            segment[head] = round(segment[head] * gain)
            segment[tail] = round(segment[tail] * gain)
    return segment


def sound(name):
    mixer = pygame.mixer.get_init()
    if not mixer:
        return None
    try:
        if name not in SEGMENTS:
            return pygame.mixer.Sound(SOUNDS / name)
        prepared = SOUNDS / f"{name}.wav"
        if prepared.is_file():
            return pygame.mixer.Sound(prepared)
        if mixer[1] == -16:
            return pygame.mixer.Sound(buffer=create_segment(*SEGMENTS[name]).tobytes())
        return pygame.mixer.Sound(SOUNDS / SEGMENTS[name][0])
    except (OSError, pygame.error, ValueError):
        return None


def prepare_audio(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    samplerate, sample_format, channels = pygame.mixer.get_init()
    for name, segment in SEGMENTS.items():
        data = create_segment(*segment)
        with wave.open(str(destination / f"{name}.wav"), "wb") as output:
            output.setnchannels(channels)
            output.setsampwidth(abs(sample_format) // 8)
            output.setframerate(samplerate)
            output.writeframes(data.tobytes())
