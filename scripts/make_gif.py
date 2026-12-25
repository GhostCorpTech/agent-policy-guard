"""Assemble the GIF from the frames of capture_media.cjs.

uv run --with pillow python scripts/make_gif.py <frames-dir> docs/media/demo.gif
"""

import sys
from pathlib import Path

from PIL import Image

frames, holds = [], []
for path in sorted(Path(sys.argv[1]).glob("*.png")):
    image = Image.open(path).convert("RGB")
    frames.append(image.quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    holds.append(int(path.stem.split("-")[1]) * 100)
frames[0].save(sys.argv[2], save_all=True, append_images=frames[1:], duration=holds, loop=0)
