"""Render a transparent, full-resolution measurement overlay after capture."""

from math import floor, isfinite, log10
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

# A palette needs one byte per pixel, rather than four for RGBA.
TRANSPARENT, BLACK, WHITE, RED, BLUE = range(5)
PALETTE = [0, 0, 0, 0, 0, 0, 255, 255, 255, 255, 48, 48, 57, 125, 255]


def palette_image(size):
    image = Image.new("P", size, TRANSPARENT)
    image.putpalette(PALETTE + [0] * (768 - len(PALETTE)))
    image.info["transparency"] = TRANSPARENT
    return image


def crop_rectangle(value):
    """libcamera may supply a Rectangle or a four-element sequence."""
    try:
        if all(hasattr(value, name) for name in ("x", "y", "width", "height")):
            rect = tuple(float(getattr(value, name)) for name in ("x", "y", "width", "height"))
        else:
            rect = tuple(float(v) for v in value)
        if len(rect) == 4 and all(isfinite(v) for v in rect) and min(rect[2:]) > 0:
            return rect
    except (TypeError, ValueError):
        pass
    return None


def nice_step(field_width):
    """Choose one of 1, 2, 5 times a power of ten (roughly 6-12 blocks)."""
    target = field_width / 12
    if not isfinite(target) or target <= 0:
        raise ValueError("Invalid scale")
    power = 10 ** floor(log10(target))
    if power <= 0:
        raise ValueError("Scale is too small")
    for factor in (1, 2, 5, 10):
        step = factor * power
        if step >= target:
            return step
    raise ValueError("Invalid scale step")


def draw_ruler(draw, *, start, span, pixels_per_block, thickness, horizontal):
    count = floor(span / pixels_per_block + 1e-9)
    for index in range(count):
        a = round(index * pixels_per_block)
        b = min(span, round((index + 1) * pixels_per_block))
        if b <= a:
            continue
        x, y = start
        # Both rulers start at the bottom-left corner of the photo.
        box = (x + a, y, x + b - 1, y + thickness - 1) if horizontal else (
            x, y - b, x + thickness - 1, y - a - 1
        )
        draw.rectangle(box, fill=BLACK if index % 2 == 0 else WHITE)
    end = min(span, round(count * pixels_per_block))
    if end > 0:
        x, y = start
        box = (x, y, x + end - 1, y + thickness - 1) if horizontal else (
            x, y - end, x + thickness - 1, y - 1
        )
        draw.rectangle(box, outline=BLACK)


def legend(draw, image, x, y, block, font_size, label):
    draw.rectangle((x, y, x + block - 1, y + block - 1), fill=BLACK)
    x += block + max(4, block // 3)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        draw.text((x, y + block / 2), label, font=font, fill=BLACK, anchor="lm")
    except OSError:
        # Works on a minimal OS without a system TrueType font.
        font = ImageFont.load_default()
        # The bitmap fallback may not support the micro sign on older Pillow.
        label = label.replace("µ", "u")
        box = font.getbbox(label)
        mask = Image.new("L", (max(1, box[2] - box[0]), max(1, box[3] - box[1])), 0)
        ImageDraw.Draw(mask).text((-box[0], -box[1]), label, font=font, fill=255)
        scale = max(1, round(font_size / max(1, mask.height)))
        mask = mask.resize((mask.width * scale, mask.height * scale), Image.Resampling.NEAREST)
        image.paste(BLACK, (x, round(y + (block - mask.height) / 2)), mask)


def save_overlay(path, size, lines, fov, unit, preview_crop=None, still_crop=None):
    """Place the original, unmirrored photo at the top-right of the PNG.

    Line positions are normalized to the preview's unmirrored image.
    ScalerCrop, when provided by both captures, maps them via sensor coordinates.
    """
    width, height = (int(value) for value in size)
    if min(width, height) <= 0:
        raise ValueError("Invalid photo dimensions")

    preview = crop_rectangle(preview_crop)
    still = crop_rectangle(still_crop)
    if preview is None or still is None:
        preview = still = None

    calibrated = fov is not None
    if calibrated:
        # FOV refers to the horizontal extent of the entire preview.
        field_x = fov * still[2] / preview[2] if preview else fov
        field_y = fov * still[3] / preview[2] if preview else fov * height / width
        step = nice_step(field_x)
        thickness = max(4, round(width * 0.009))
        gap = max(3, round(thickness * 0.35))
        font_size = max(12, round(width * 0.012))
        left = thickness + 2 * gap
        bottom = thickness + 3 * gap + max(thickness, font_size) + 2 * gap
    else:
        left = bottom = 0

    image = palette_image((width + left, height + bottom))
    if lines:
        # Drawing separately clips lines at the photo boundary, never over a ruler.
        layer = palette_image((width, height)) if calibrated else image
        draw = ImageDraw.Draw(layer)
        stroke = max(3, round(width * 3 / 1280))

        def point(p):
            x, y = p
            if preview:
                x = (preview[0] + x * preview[2] - still[0]) / still[2]
                y = (preview[1] + y * preview[3] - still[1]) / still[3]
            return round(x * (width - 1)), round(y * (height - 1))

        for colour, line in lines.items():
            draw.line((point(line[0]), point(line[1])), fill=RED if colour == "red" else BLUE, width=stroke)
        if calibrated:
            image.paste(layer, (left, 0))
            layer.close()

    if calibrated:
        draw = ImageDraw.Draw(image)
        # Opaque white ruler margins; the actual photo area stays transparent.
        draw.rectangle((0, 0, left - 1, image.height - 1), fill=WHITE)
        draw.rectangle((left, height, image.width - 1, image.height - 1), fill=WHITE)
        draw_ruler(draw, start=(left, height + gap), span=width,
                   pixels_per_block=width * step / field_x, thickness=thickness, horizontal=True)
        draw_ruler(draw, start=(gap, height), span=height,
                   pixels_per_block=height * step / field_y, thickness=thickness, horizontal=False)
        label = "= " + format(step, ".10g") + " " + unit
        legend(draw, image, gap, height + thickness + 2 * gap, thickness, font_size, label)

    info = PngImagePlugin.PngInfo()
    info.add_text("micropihq-image-width", str(width))
    info.add_text("micropihq-image-height", str(height))
    info.add_text("micropihq-image-x", str(left))
    info.add_text("micropihq-image-y", "0")
    if calibrated:
        info.add_text("micropihq-scale-step", format(step, ".10g"))
        info.add_text("micropihq-scale-unit", unit)
    try:
        with path.open("xb") as output:
            try:
                image.save(output, format="PNG", transparency=TRANSPARENT, pnginfo=info, compress_level=3)
            except Exception:
                output.close()
                path.unlink(missing_ok=True)
                raise
    finally:
        image.close()
