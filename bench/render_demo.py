"""Render docs/demo.gif: a short terminal recording of verify, then a rejection.

The session is scripted rather than captured, so the GIF can be regenerated
without a terminal, and every line in it is the real output of the command
above it. Run from the repository root:

    python bench/render_demo.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo.gif"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

WIDTH = 780
HEIGHT = 360
PAD = 14
LINE_H = 18
FONT_SIZE = 12

BG = (13, 17, 23)
FG = (201, 209, 217)
GREEN = (126, 231, 135)
RED = (248, 81, 73)
GREY = (139, 148, 158)
CURSOR = (230, 237, 243)


def run(command: str) -> list[str]:
    # Put the interpreter's own bin directory first so `pcc` resolves even when
    # the script runs from a virtualenv that is not on PATH.
    env = dict(os.environ)
    local_bin = str(Path.home() / ".local" / "bin")
    env["PATH"] = os.pathsep.join(
        [local_bin, str(Path(sys.executable).parent), env.get("PATH", "")]
    )
    result = subprocess.run(
        command, shell=True, cwd=ROOT, capture_output=True, text=True, check=False, env=env
    )
    text = (result.stdout + result.stderr).rstrip("\n")
    return text.split("\n") if text else []


def colour_for(line: str) -> tuple[int, int, int]:
    if line.startswith("$ "):
        return GREEN
    if "rejected" in line or "problem(s)" in line:
        return RED
    if "verified" in line or "accepted" in line:
        return GREEN
    if line.startswith("  "):
        return GREY
    return FG


def render(lines: list[str], current: str, show_cursor: bool) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    y = PAD
    for line in lines:
        draw.text((PAD, y), line, font=font, fill=colour_for(line))
        y += LINE_H
    if current:
        draw.text((PAD, y), current, font=font, fill=GREEN if current.startswith("$") else FG)
    if show_cursor:
        width = draw.textlength(current, font=font)
        draw.rectangle(
            [PAD + width + 1, y + 1, PAD + width + 8, y + FONT_SIZE + 3], fill=CURSOR
        )
    return image


def build() -> list[tuple[Image.Image, int]]:
    frames: list[tuple[Image.Image, int]] = []
    lines: list[str] = []

    commands = [
        ("$ pcc verify examples/walkthrough.pcc", run("pcc verify examples/walkthrough.pcc")),
        ("$ bash examples/tamper.sh examples/walkthrough.pcc", None),
    ]
    tamper_output = run("bash examples/tamper.sh examples/walkthrough.pcc")
    commands[1] = (commands[1][0], tamper_output)

    frames.append((render([], "", True), 700))
    for command, output in commands:
        typed = ""
        for start in range(0, len(command), 3):
            typed = command[: start + 3]
            frames.append((render(lines, typed, True), 45))
        frames.append((render(lines, typed, True), 400))
        lines.append(command)
        for out_line in output or []:
            lines.append(out_line)
            delay = 150 if out_line.startswith("  ") else 240
            frames.append((render(lines, "", False), delay))
        frames.append((render(lines, "", True), 1200))
    return frames


def main() -> int:
    frames = build()
    palette = [BG, FG, GREEN, RED, GREY, CURSOR]
    images = [
        frame.convert("P", palette=palette_image(palette), dither=Image.Dither.NONE)
        for frame, _ in frames
    ]
    durations = [duration for _, duration in frames]
    images[0].save(
        OUT,
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=2,
    )
    size = OUT.stat().st_size
    seconds = sum(durations) / 1000
    print(f"wrote {OUT} ({len(frames)} frames, {seconds:.1f} s, {size / 1024:.0f} KiB)")
    return 0


def palette_image(colours: list[tuple[int, int, int]]) -> Image.Image:
    palette = Image.new("P", (1, 1))
    flat: list[int] = []
    for colour in colours:
        flat.extend(colour)
    flat.extend([0, 0, 0] * (256 - len(colours)))
    palette.putpalette(flat)
    return palette


if __name__ == "__main__":
    sys.exit(main())
