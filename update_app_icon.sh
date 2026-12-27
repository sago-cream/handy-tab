#!/bin/bash
# Script to convert assets/icon.png into assets/AppIcon.icns

set -eu

PNG="assets/icon.png"
target=assets/AppIcon.icns
if [[ -d "$target" ]]; then
    echo "Cannot replace directory: $target" >&2
    exit 1
fi
workdir="$(mktemp -d assets/.handytab-icon.XXXXXX)"
trap 'rm -rf "$workdir"' EXIT
ICONSET="$workdir/AppIcon.iconset"

mkdir -p "$ICONSET"

# Resize to standard macOS icon sizes
sips -z 16 16     "$PNG" --out "$ICONSET/icon_16x16.png"
sips -z 32 32     "$PNG" --out "$ICONSET/icon_16x16@2x.png"
sips -z 32 32     "$PNG" --out "$ICONSET/icon_32x32.png"
sips -z 64 64     "$PNG" --out "$ICONSET/icon_32x32@2x.png"
sips -z 128 128   "$PNG" --out "$ICONSET/icon_128x128.png"
sips -z 256 256   "$PNG" --out "$ICONSET/icon_128x128@2x.png"
sips -z 256 256   "$PNG" --out "$ICONSET/icon_256x256.png"
sips -z 512 512   "$PNG" --out "$ICONSET/icon_256x256@2x.png"
sips -z 512 512   "$PNG" --out "$ICONSET/icon_512x512.png"
sips -z 1024 1024 "$PNG" --out "$ICONSET/icon_512x512@2x.png"

iconutil -c icns "$ICONSET" -o "$workdir/AppIcon.icns"
replacement="$workdir/AppIcon.icns"
if [[ -f "$target" ]]; then
    # Keep the existing permissions and ACL on the staged file until rename.
    cp -p "$target" "$workdir/replacement"
    cat "$replacement" > "$workdir/replacement"
    replacement="$workdir/replacement"
fi
mv "$replacement" "$target"

echo "Regenerated assets/AppIcon.icns from assets/icon.png"
