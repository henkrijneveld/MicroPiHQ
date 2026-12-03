#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 PHOTO [OVERLAY.png] [OUTPUT.jpg]" >&2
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
output="${3:-${photo%.*}-measured.jpg}"

# Resolve paths to avoid treating filenames as command-line switches.
photo="$(realpath -e -- "$photo")"
if [ -n "${2:-}" ]; then
    overlay="$2"
elif [ -f "${photo%.*}-overlay.png" ]; then
    # Prefer an exact match, particularly for individual focus-stack frames.
    overlay="${photo%.*}-overlay.png"
else
    filename="${photo##*/}"
    if [[ ! "$filename" =~ ^([0-9]{6}-[0-9]{6}) ]]; then
        echo "No matching overlay: specify an overlay PNG explicitly." >&2
        exit 1
    fi
    timestamp="${BASH_REMATCH[1]}"
    shopt -s nullglob
    matches=()
    for candidate in "${photo%/*}/${timestamp}"*-overlay.png; do
        [ -f "$candidate" ] && matches+=( "$candidate" )
    done
    if (( ${#matches[@]} == 0 )); then
        echo "No overlay found for timestamp: $timestamp" >&2
        exit 1
    elif (( ${#matches[@]} > 1 )); then
        echo "Multiple overlays found for timestamp $timestamp; specify one explicitly:" >&2
        printf '  %s\n' "${matches[@]}" >&2
        exit 1
    fi
    overlay="${matches[0]}"
fi
overlay="$(realpath -e -- "$overlay")"
output="$(realpath -m -- "$output")"

case "${output,,}" in
    *.jpg|*.jpeg) extension=jpg; output_options=(-alpha off -quality 90 -sampling-factor 4:4:4) ;;
    *.png) extension=png; output_options=() ;;
    *) echo "Output must be a JPEG or PNG." >&2; exit 1 ;;
esac
if [ -e "$output" ]; then
    echo "Output already exists: $output" >&2
    exit 1
fi

read -r w h < <(magick identify -ping -format '%w %h\n' "$photo")
read -r ow oh iw ih ix iy < <(magick identify -format '%w %h %[micropihq-image-width] %[micropihq-image-height] %[micropihq-image-x] %[micropihq-image-y]\n' "$overlay")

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

# Extend to the left and bottom without resizing the source image.
# The overlay contains the annotations and ruler margins.
tmp="$(mktemp --tmpdir="$(dirname "$output")" .overlay-XXXXXXXX."$extension")"
trap 'rm -f -- "$tmp"' EXIT
magick "$photo" +repage -background white -gravity northeast \
    -extent "${ow}x${oh}" "$overlay" +repage -gravity northwest \
    -compose over -composite "${output_options[@]}" "$tmp"
# Hard-linking into place also refuses to overwrite a file created concurrently.
ln -- "$tmp" "$output"
echo "Created: $output"
