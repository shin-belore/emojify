import argparse
import math
from pathlib import Path
from PIL import Image, ImageColor


def animate_butterflies(
    input_path: Path,
    output_path: Path | None = None,
    fmt: str = "webp",
    bg: str = "transparent",
    num_frames: int = 20,
    duration_ms: int = 50,
    flap_intensity: float = 0.35,
) -> Path:
    if not input_path.is_file():
        raise FileNotFoundError(f"Input image not found: {input_path}")

    fmt = fmt.lower().lstrip(".")
    if output_path is None:
        output_path = input_path.with_name(f"{input_path.stem}_animated.{fmt}")

    img = Image.open(input_path).convert("RGBA")
    w, h = img.size

    if bg.lower() == "transparent":
        bg_rgba = (0, 0, 0, 0)
    else:
        rgb = ImageColor.getrgb(bg)
        bg_rgba = (rgb[0], rgb[1], rgb[2], 255)

    # Non-overlapping split regions + exact spine angles for your two butterflies:
    # (center_x_ratio, center_y_ratio, crop_radius_ratio, body_angle_deg, phase_offset)
    butterflies = [
        (0.30, 0.62, 0.31, -34.0, 0.0),          # Lower-left butterfly
        (0.63, 0.39, 0.38, -38.0, math.pi / 3),  # Upper-right butterfly
    ]

    # Pre-extract each butterfly cleanly onto its own transparent layer so their glows don't double-paste
    # Divide canvas diagonally between the two butterflies to prevent overlap artifacts
    y_grid, x_grid = (
        [ [y / h for _ in range(w)] for y in range(h) ],
        [ [x / w for x in range(w)] for _ in range(h) ],
    )
    mask_lower = Image.new("L", (w, h), 0)
    mask_upper = Image.new("L", (w, h), 0)
    lower_px = mask_lower.load()
    upper_px = mask_upper.load()

    # Smooth diagonal split line separating lower-left (0.30, 0.62) and upper-right (0.63, 0.39)
    for y in range(h):
        ny = y / h
        for x in range(w):
            nx = x / w
            # Signed distance across perpendicular bisector between (0.30, 0.62) and (0.63, 0.39)
            d = (nx - 0.465) * 0.33 - (ny - 0.505) * 0.23
            # Soft 6% transition band so overlapping glow splits seamlessly
            alpha_upper = max(0, min(255, int(((d + 0.03) / 0.06) * 255)))
            upper_px[x, y] = alpha_upper
            lower_px[x, y] = 255 - alpha_upper

    layer_lower = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer_lower.paste(img, (0, 0), mask=mask_lower)

    layer_upper = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer_upper.paste(img, (0, 0), mask=mask_upper)

    layers = [layer_lower, layer_upper]

    print(f"Processing {input_path} ({w}x{h}) -> {output_path}...", flush=True)

    frames = []

    for f in range(num_frames):
        t = (2 * math.pi * f) / num_frames
        canvas = Image.new("RGBA", (w, h), bg_rgba)

        for layer, (cx_r, cy_r, rad_r, angle, phase) in zip(layers, butterflies):
            flap = (1 - math.cos(t + phase)) / 2
            scale_x = 1.0 - (flap_intensity * flap)
            lift_y = -int(h * 0.008 * flap)

            cx, cy = int(w * cx_r), int(h * cy_r)
            rad = int(min(w, h) * rad_r)

            # Pad with pure transparent pixels so rotation never clips outer glow
            pad = rad
            padded = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
            padded.paste(layer, (pad, pad))

            box = (cx + pad - rad, cy + pad - rad, cx + pad + rad, cy + pad + rad)
            crop = padded.crop(box)
            cw, ch = crop.size

            # Rotate upright so butterfly body is vertical
            upright = crop.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(0, 0, 0, 0))
            uw, uh = upright.size
            mid_x = uw // 2
            spine_half = max(2, int(uw * 0.02))

            left_wing = upright.crop((0, 0, mid_x - spine_half, uh))
            spine = upright.crop((mid_x - spine_half, 0, mid_x + spine_half, uh))
            right_wing = upright.crop((mid_x + spine_half, 0, uw, uh))

            new_lw = max(1, int(left_wing.width * scale_x))
            new_rw = max(1, int(right_wing.width * scale_x))

            left_squished = left_wing.resize((new_lw, uh), resample=Image.Resampling.BICUBIC)
            right_squished = right_wing.resize((new_rw, uh), resample=Image.Resampling.BICUBIC)

            flapped_upright = Image.new("RGBA", (uw, uh), (0, 0, 0, 0))
            flapped_upright.paste(left_squished, (mid_x - spine_half - new_lw, lift_y))
            flapped_upright.paste(spine, (mid_x - spine_half, 0))
            flapped_upright.paste(right_squished, (mid_x + spine_half, lift_y))

            restored = flapped_upright.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(0, 0, 0, 0))
            rx = (restored.width - cw) // 2
            ry = (restored.height - ch) // 2
            final_patch = restored.crop((rx, ry, rx + cw, ry + ch))

            # Place patch onto a full-size transparent layer and alpha-composite safely
            frame_layer = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
            frame_layer.paste(final_patch, (cx + pad - rad, cy + pad - rad))
            cropped_layer = frame_layer.crop((pad, pad, pad + w, pad + h))

            canvas = Image.alpha_composite(canvas, cropped_layer)

        if fmt == "gif":
            if bg_rgba[3] == 0:
                # Flatten onto white if transparent GIF was requested (GIF lacks partial alpha)
                solid = Image.new("RGBA", (w, h), (255, 255, 255, 255))
                canvas = Image.alpha_composite(solid, canvas)
            frames.append(
                canvas.convert("RGB").quantize(
                    colors=256,
                    method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.FLOYDSTEINBERG,
                )
            )
        else:
            frames.append(canvas)

    save_kwargs = {
        "save_all": True,
        "append_images": frames[1:],
        "duration": duration_ms,
        "loop": 0,
    }
    if fmt == "webp":
        save_kwargs["lossless"] = False
        save_kwargs["quality"] = 92
        save_kwargs["method"] = 4
    elif fmt == "gif":
        save_kwargs["disposal"] = 2

    frames[0].save(output_path, **save_kwargs)
    print(f"Saved: {output_path}", flush=True)
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Animate butterfly wings in an RGBA PNG image.")
    parser.add_argument("input_path", type=Path, help="Path to the source butterfly image")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Optional custom output path")
    parser.add_argument("--format", type=str, default="webp", choices=["webp", "gif"], help="Output format: webp (supports smooth alpha) or gif")
    parser.add_argument("--bg", type=str, default="transparent", help="Background color: 'transparent', 'white', 'black', or hex like '#313338'")
    parser.add_argument("--frames", type=int, default=20, help="Number of animation frames (default: 20)")
    parser.add_argument("--duration", type=int, default=50, help="Frame duration in ms (default: 50)")
    parser.add_argument("--intensity", type=float, default=0.35, help="Wing flap intensity 0.0-0.8 (default: 0.35)")
    args = parser.parse_args()

    animate_butterflies(
        input_path=args.input_path.expanduser().resolve(),
        output_path=args.output.expanduser().resolve() if args.output else None,
        fmt=args.format,
        bg=args.bg,
        num_frames=args.frames,
        duration_ms=args.duration,
        flap_intensity=args.intensity,
    )
