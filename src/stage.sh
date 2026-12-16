#!/bin/bash
set -e
c=staging/画迹.app/Contents
mkdir -p "$c/Resources" "$c/MacOS"
ditto dist/PaintEngine "$c/Resources/Engine"
if [ -n "${HUAJI_FFMPEG:-}" ]; then
  cp "$HUAJI_FFMPEG" "$c/Resources/Engine/ffmpeg"
else
  cp buildenv/lib/python3.10/site-packages/imageio_ffmpeg/binaries/ffmpeg-macos-* "$c/Resources/Engine/ffmpeg"
fi
codesign -fs - "$c/Resources/Engine/ffmpeg"
cp Info.plist "$c/"
swiftc -target arm64-apple-macos15.2 -module-cache-path ../swift-cache main.swift -o "$c/MacOS/Huaji"
codesign -fs - staging/画迹.app
codesign --verify --deep --strict --verbose=2 staging/画迹.app
