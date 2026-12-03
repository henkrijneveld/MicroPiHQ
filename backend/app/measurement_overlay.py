"""Render a transparent, full-resolution measurement overlay after capture."""

from decimal import Decimal
from math import acos, ceil, degrees, floor, hypot, isfinite, log10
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
    # Draw a clipped final black block if it starts within the image.
    # A partial white block blends into the white ruler margin.
    if count % 2 == 0 and round(count * pixels_per_block) < span:
        count += 1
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


def draw_label(draw, image, x, y, width, height, font_size, label, colour=BLACK, centered=False, top_aligned=False):
    """Fit a single line of text in its allotted rectangle."""
    if width <= 0 or height <= 0 or not label:
        return
    font_size = min(font_size, height)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        while font_size > 1:
            bounds = font.getbbox(label)
            if bounds[2] - bounds[0] <= width and bounds[3] - bounds[1] <= height:
                break
            font_size -= max(1, ceil(font_size * 0.05))
            font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        bounds = font.getbbox(label)
        text_width = bounds[2] - bounds[0]
        text_height = bounds[3] - bounds[1]
        left = x + (width - text_width) // 2 if centered else x
        top = y if top_aligned else y + (height - text_height) // 2
        draw.text((left - bounds[0], top - bounds[1]), label, font=font, fill=colour)
    except OSError:
        # Works on a minimal OS without a system TrueType font.
        font = ImageFont.load_default()
        label = label.replace("µ", "u")
        box = font.getbbox(label)
        mask = Image.new("L", (max(1, box[2] - box[0]), max(1, box[3] - box[1])), 0)
        ImageDraw.Draw(mask).text((-box[0], -box[1]), label, font=font, fill=255)
        scale = min(font_size / max(1, mask.height), height / max(1, mask.height), width / max(1, mask.width))
        mask = mask.resize((max(1, round(mask.width * scale)), max(1, round(mask.height * scale))), Image.Resampling.NEAREST)
        left = x + (width - mask.width) // 2 if centered else x
        top = y if top_aligned else y + (height - mask.height) // 2
        image.paste(colour, (left, top), mask)


def format_distance(value):
    """Three significant digits, without scientific notation."""
    return format(Decimal(f"{value:.3g}"), "f")


def measurement_label(lines, preview_size, fov, unit):
    """Report the same lengths, undirected angle and red/blue ratio as Liveview."""
    width, height = preview_size
    vectors = {
        colour: ((line[1][0] - line[0][0]) * width,
                 (line[1][1] - line[0][1]) * height)
        for colour, line in lines.items()
    }
    lengths = {colour: hypot(*vector) for colour, vector in vectors.items()}
    parts = []
    for colour in ("blue", "red"):
        if colour in lengths:
            value = lengths[colour]
            if fov is not None:
                text = f"{format_distance(value * fov / width)} {unit}"
            else:
                text = f"{format_distance(value)} px"
            parts.append(f"{colour.capitalize()}: {text}")
    if lengths.get("red", 0) > 0 and lengths.get("blue", 0) > 0:
        a, b = vectors["red"], vectors["blue"]
        cosine = abs((a[0] * b[0] + a[1] * b[1]) / (lengths["red"] * lengths["blue"]))
        angle = degrees(acos(min(1, cosine)))
        ratio = 100 * lengths["red"] / lengths["blue"]
        parts.extend((f"Angle: {angle:.1f}°", f"Red/Blue: {ratio:.1f}%"))
    return "  |  ".join(parts)


def wrap_note(text, font, max_width):
    """Preserve explicit newlines and wrap long lines to the annotation box."""
    result = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = line + " " + word if line else word
            if line and font.getlength(candidate) > max_width:
                result.append(line)
                line = ""
            else:
                line = candidate
                continue
            while word and font.getlength(word) > max_width:
                end = 1
                while end < len(word) and font.getlength(word[:end + 1]) <= max_width:
                    end += 1
                result.append(word[:end])
                word = word[end:]
            line = word
        # A long first word may not have had a preceding line to break.
        while line and font.getlength(line) > max_width:
            end = 1
            while end < len(line) and font.getlength(line[:end + 1]) <= max_width:
                end += 1
            result.append(line[:end])
            line = line[end:]
        result.append(line)
    return result


def draw_note(layer, note, point, pixel_scale):
    """Draw a readable, opaque note inside the photo, not in the ruler margin."""
    x, y, w, h = note["box"]
    x0, y0 = point((x, y))
    x1, y1 = point((x + w, y + h))
    # Mirroring reverses corners but must not reverse the text itself.
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    if x1 <= 0 or y1 <= 0 or x0 >= layer.width or y0 >= layer.height:
        return
    box_width = max(1, x1 - x0)
    box_height = max(1, y1 - y0)
    # Guard against an unexpectedly extreme crop ratio.
    if box_width > layer.width * 4 or box_height > layer.height * 4:
        raise ValueError("Text annotation is too large for the still image")
    pad = min(max(1, round(note["padding"] * pixel_scale)),
              max(0, (box_width - 1) // 2), max(0, (box_height - 1) // 2))
    available_width = max(1, box_width - 2 * pad)
    available_height = max(1, box_height - 2 * pad)
    font_size = min(max(1, round(note["font"] * pixel_scale)), available_height)
    text = note["text"].replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    while True:
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        except OSError:
            try:
                font = ImageFont.load_default(size=font_size)
            except TypeError:
                font = ImageFont.load_default()
                text = text.encode("latin-1", errors="replace").decode("latin-1")
        rows = wrap_note(text, font, available_width)
        line_height = max(1, ceil(font_size * 1.25), font.getbbox("Ag")[3] - font.getbbox("Ag")[1])
        if len(rows) * line_height <= available_height or font_size <= 1:
            break
        # A small font difference can introduce an extra wrapped row. Reduce
        # gradually rather than immediately shrinking the text by a whole row.
        font_size = max(1, font_size - max(1, ceil(font_size * 0.05)))
    # Fit the white background to the actual rendered glyphs, not the browser
    # font metrics. Keep the original top-left position and equal side padding.
    text_width = max((font.getbbox(row.rstrip())[2] - font.getbbox(row.rstrip())[0]
                      for row in rows), default=0)
    box_width = max(1, min(box_width, ceil(text_width) + 2 * pad))
    # Render the whole box before clipping it at the image boundary.
    box = palette_image((box_width, box_height))
    draw = ImageDraw.Draw(box)
    draw.rectangle((0, 0, box_width - 1, box_height - 1), fill=WHITE)
    for index, row in enumerate(rows):
        bounds = font.getbbox(row)
        draw.text((pad - bounds[0], pad + index * line_height - bounds[1]),
                  row, font=font, fill=BLACK)
    layer.paste(box, (x0, y0))
    box.close()


def save_overlay(path, size, lines, fov, unit, preview_crop=None, still_crop=None,
                 preview_size=None, note=None, flip_horizontal=False, flip_vertical=False):
    """Place the captured photo at the top-right of the PNG.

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
    measurements = measurement_label(lines, preview_size or size, fov, unit)
    has_footer = calibrated or bool(measurements)
    thickness = 2 * max(4, round(width * 0.009))
    gap = max(3, round(thickness * 0.175))
    font_size = round(1.5 * max(12, round(width * 0.012)))
    footer_font_size = max(1, round(font_size * 0.8))
    # Keep about 10 pixels of visible spacing at a 1280-pixel display width.
    footer_gap = max(10, round(width * 10 / 1280))
    if calibrated:
        # FOV refers to the horizontal extent of the entire preview.
        field_x = fov * still[2] / preview[2] if preview else fov
        field_y = fov * still[3] / preview[2] if preview else fov * height / width
        step = nice_step(field_x)
        left = thickness + 2 * gap
        bottom = gap + thickness + footer_gap + footer_font_size + gap
    else:
        left = 0
        bottom = footer_font_size + 2 * gap if has_footer else 0

    image = palette_image((width + left, height + bottom))
    if lines or note:
        # Drawing separately clips annotations at the photo boundary, never over a ruler.
        layer = palette_image((width, height)) if has_footer else image
        draw = ImageDraw.Draw(layer)
        stroke = max(3, round(width * 3 / 1280))
        radius = max(5, round(width * 6.25 / 1280))

        def point(p):
            x, y = p
            if preview:
                x = (preview[0] + x * preview[2] - still[0]) / still[2]
                y = (preview[1] + y * preview[3] - still[1]) / still[3]
            # Map sensor coordinates into the orientation of the saved still.
            if flip_horizontal:
                x = 1 - x
            if flip_vertical:
                y = 1 - y
            return round(x * (width - 1)), round(y * (height - 1))

        for colour, line in lines.items():
            start, end = point(line[0]), point(line[1])
            ink = RED if colour == "red" else BLUE
            draw.line((start, end), fill=ink, width=stroke)
            for x, y in (start, end):
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=ink)
        if note:
            pixel_scale = width * preview[2] / still[2] if preview else width
            draw_note(layer, note, point, pixel_scale)
        if has_footer:
            image.paste(layer, (left, 0))
            layer.close()

    if calibrated:
        draw = ImageDraw.Draw(image)
        # Opaque white ruler margins; the actual photo area stays transparent.
        draw.rectangle((0, 0, left - 1, image.height - 1), fill=WHITE)
        draw.rectangle((left, height, image.width - 1, image.height - 1), fill=WHITE)
        horizontal_block = width * step / field_x
        draw_ruler(draw, start=(left, height + gap), span=width,
                   pixels_per_block=horizontal_block, thickness=thickness, horizontal=True)
        # Keep the division value within the first black block, without changing its length.
        first_block = min(width, round(horizontal_block))
        inset = max(1, min(gap, first_block // 8, thickness // 8))
        draw_label(draw, image, left + inset, height + gap + inset,
                   first_block - 2 * inset, thickness - 2 * inset, font_size,
                   f"{step:.10g} {unit} / div", colour=WHITE, centered=True)
        draw_ruler(draw, start=(gap, height), span=height,
                   pixels_per_block=height * step / field_y, thickness=thickness, horizontal=False)
    if has_footer:
        draw = ImageDraw.Draw(image)
        # One row of FOV and measurement values; the division label is on the ruler.
        if not calibrated:
            draw.rectangle((0, height, image.width - 1, image.height - 1), fill=WHITE)
        fov_label = f"FOV: {format_distance(field_x)} × {format_distance(field_y)} {unit}" if calibrated else ""
        label = "  |  ".join(text for text in (fov_label, measurements) if text)
        x = left if calibrated else gap
        y = height + gap + thickness + footer_gap if calibrated else height + gap
        draw_label(draw, image, x, y, image.width - x - gap,
                   footer_font_size, footer_font_size, label, top_aligned=True)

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
