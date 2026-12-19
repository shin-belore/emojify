#!/usr/bin/env python3
import io
import os
import sys
from PIL import Image, ImageSequence

MAX_BYTES = 256 * 1024  # 256 KB Discord emoji limit
MAX_DIM = 128           # Recommended Discord emoji dimension


def compress_static(img: Image.Image) -> tuple[bytes, str]:
    """Compress a static image to PNG (preserving transparency) or WebP <= 256KB."""
    img = img.convert("RGBA")

    # 1. Try PNG at decreasing dimensions & color palettes
    for size in (128, 112, 96, 80, 64):
        resized = img.copy()
        resized.thumbnail((size, size), Image.Resampling.LANCZOS)

        # Full RGBA PNG
        buf = io.BytesIO()
        resized.save(buf, format="PNG", optimize=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), ".png"

        # Quantized 256-color PNG (keeps transparency, drastically smaller)
        for colors in (256, 128, 64):
            quantized = resized.quantize(colors=colors, method=Image.Quantize.FASTOCTREE)
            buf = io.BytesIO()
            quantized.save(buf, format="PNG", optimize=True)
            if buf.tell() <= MAX_BYTES:
                return buf.getvalue(), ".png"

    # 2. Fallback to lossless/lossy WebP if PNG is still too big
    for quality in (90, 75, 60, 45):
        resized = img.copy()
        resized.thumbnail((96, 96), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        resized.save(buf, format="WEBP", quality=quality, method=6)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), ".webp"

    raise RuntimeError("Could not compress static image under 256KB.")


def compress_animated(img: Image.Image) -> tuple[bytes, str]:
    """Compress an animated image to GIF <= 256KB while preserving animation."""
    raw_frames = []
    raw_durations = []

    for frame in ImageSequence.Iterator(img):
        raw_frames.append(frame.convert("RGBA"))
        raw_durations.append(frame.info.get("duration", 100))

    # Progressively reduce dimensions, frame count (frame skipping), and color palette
    for size in (128, 112, 96, 80, 64, 48):
        for step in (1, 2, 3):  # 1 = all frames, 2 = every 2nd frame, etc.
            sampled_frames = raw_frames[::step]
            sampled_durations = [
                sum(raw_durations[i : i + step])
                for i in range(0, len(raw_durations), step)
            ]

            for colors in (256, 128, 64, 32):
                processed = []
                for f in sampled_frames:
                    thumb = f.copy()
                    thumb.thumbnail((size, size), Image.Resampling.LANCZOS)

                    # Preserve binary transparency properly in GIF
                    alpha = thumb.getchannel("A")
                    mask = Image.eval(alpha, lambda a: 255 if a <= 128 else 0)
                    rgb = thumb.convert("RGB").quantize(
                        colors=colors - 1, method=Image.Quantize.MEDIANCUT
                    )
                    rgb.paste(colors - 1, mask)
                    processed.append(rgb)

                buf = io.BytesIO()
                processed[0].save(
                    buf,
                    format="GIF",
                    save_all=True,
                    append_images=processed[1:],
                    duration=sampled_durations,
                    loop=img.info.get("loop", 0),
                    transparency=colors - 1,
                    disposal=2,
                    optimize=True,
                )

                if buf.tell() <= MAX_BYTES:
                    return buf.getvalue(), ".gif"

    raise RuntimeError("Could not compress animated GIF under 256KB.")


def convert_to_emoji(input_path: str) -> str:
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"File not found: {input_path}")

    base, _ = os.path.splitext(input_path)

    with Image.open(input_path) as img:
        is_animated = getattr(img, "is_animated", False) and img.n_frames > 1
        if is_animated:
            data, ext = compress_animated(img)
        else:
            data, ext = compress_static(img)

    # Always write a new file (never overwrite input)
    output_path = f"{base}_emoji{ext}"
    counter = 1
    while os.path.exists(output_path):
        output_path = f"{base}_emoji_{counter}{ext}"
        counter += 1

    with open(output_path, "wb") as f:
        f.write(data)

    size_kb = len(data) / 1024
    print(f"Created: {output_path} ({size_kb:.1f} KB)")
    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python make_emoji.py <image1> [image2 ...]")
        sys.exit(1)

    for path in sys.argv[1:]:
        try:
            convert_to_emoji(path)
        except Exception as e:
            print(f"Error processing {path}: {e}", file=sys.stderr)