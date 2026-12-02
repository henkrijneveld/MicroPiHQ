#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 PHOTO [OVERLAY.png] [OUTPUT.png]" >&2
    exit 1
fi

if ! command -v magick >/dev/null 2>&1; then
    echo "ImageMagick 7 ('magick') is missing." >&2
    echo "Install with:" >&2
    echo "  sudo apt update" >&2
    echo "  sudo apt install imagemagick" >&2
    exit 1
fi

photo="$1"
overlay="${2:-${photo%.*}-overlay.png}"
output="${3:-${photo%.*}-measured.png}"

# Resolve paths to avoid treating filenames as command-line switches.
photo="$(realpath -e -- "$photo")"
overlay="$(realpath -e -- "$overlay")"
output="$(realpath -m -- "$output")"

if [[ "${output,,}" != *.png ]]; then
    echo "Output must be a PNG (lossless)." >&2
    exit 1
fi
if [ -e "$output" ]; then
    echo "Output already exists: $output" >&2
    exit 1
fi

read -r w h < <(magick identify -ping -format '%w %h\n' "$photo")
read -r ow oh iw ih ix iy < <(magick identify -ping -format '%w %h %[micropihq-image-width] %[micropihq-image-height] %[micropihq-image-x] %[micropihq-image-y]\n' "$overlay")

for value in "$w" "$h" "$ow" "$oh" "$iw" "$ih" "$ix" "$iy"; do
    if [[ ! "$value" =~ ^(0|[1-9][0-9]*)$ ]]; then
        echo "Invalid dimensions or missing MicroPiHQ overlay metadata." >&2
        exit 1
    fi
done

if (( w != iw || h != ih || w <= 0 || h <= 0 || ix + w != ow || iy != 0 || h > oh )); then
    echo "Photo dimensions do not match the overlay's original image area." >&2
    exit 1
fi

# Extend to the left and bottom without changing any source pixels.
# The overlay contains the annotations and ruler margins.
tmp="$(mktemp --tmpdir="$(dirname "$output")" .overlay-XXXXXXXX.png)"
trap 'rm -f -- "$tmp"' EXIT
magick "$photo" +repage -background white -gravity northeast \
    -extent "${ow}x${oh}" "$overlay" +repage -gravity northwest \
    -compose over -composite "$tmp"
# Hard-linking into place also refuses to overwrite a file created concurrently.
ln -- "$tmp" "$output"
echo "Created: $output"
