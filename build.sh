#!/bin/bash
set -eu
cd "$(dirname "$0")"
root="$PWD"
envdir="$root/.build/buildenv"
if [ ! -x "$envdir/bin/python" ]; then
  echo "请先按 README.md 说明准备 Python 3.10 构建环境。" >&2
  exit 1
fi
export PATH="$envdir/bin:$PATH"
run="$(mktemp -d "$root/.build/run.XXXXXX")"
echo "本次构建目录：$run"
cp LICENSE src/*.swift src/*.py src/*.sh src/Info.plist src/requirements.txt "$run/"
cd "$run"
ln -s ../buildenv buildenv
mkdir Huaji.iconset
swiftc -module-cache-path ../swift-cache AppIcon.swift -o makeIcon
./makeIcon
iconutil -c icns Huaji.iconset
bash engine.sh
bash stage.sh
bash package.sh
echo "构建完成：$run/画迹-2.2-AppleSilicon.dmg"
