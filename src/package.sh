#!/bin/bash
set -eu
c=staging/画迹.app/Contents
cp Huaji.icns "$c/Resources/"
plutil -replace CFBundleIconFile -string Huaji.icns Info.plist
cp Info.plist "$c/"
buildenv/bin/python -B notices.py
cp LICENSE "$c/Resources/Notices/Huaji-LICENSE.txt"
codesign -fs - staging/画迹.app
codesign --verify --deep --strict --verbose=2 staging/画迹.app
ln -sfn /Applications staging/Applications
cat > staging/使用说明.txt <<'TXT'
画迹 2.2  ·  Apple 芯片 Mac  ·  macOS 15.2 或更高版本

许可：仅限个人非商业使用，禁止商用及组织使用。完整条款见应用包 Contents/Resources/Notices/Huaji-LICENSE.txt。
安装：退出旧版，将「画迹」拖到「应用程序」，拷贝完成后推出磁盘镜像，再从「应用程序」打开。
使用：拖入一张原画，选择绘画方式、时长和缩放，点「开始生成」。
默认保存位置：影片 → 画迹。每次新建一个文件夹，包含 MP4 和可选的四张封面图。
这是从单张成图模拟的绘画延时，不是画师历史笔迹的回放。不会上传或修改原画。
此包已内置绘图引擎与 FFmpeg，无需另外安装 Python 或 Homebrew。
本地自用构建，采用临时签名，未经过 Apple 公证。第三方说明见应用包 Contents/Resources/Notices。
TXT
mkdir -p staging/.background
python3 -B backdrop.py
hdiutil create -quiet -volname '画迹 2.2' -fs HFS+ -size 390m -format UDRW -srcfolder staging -ov master22.dmg
mkdir -p mnt
hdiutil attach -nobrowse -noautoopen -mountpoint "$PWD/mnt" master22.dmg
trap 'hdiutil detach "$PWD/mnt" || true' EXIT
buildenv/bin/python -B finder.py
hdiutil detach "$PWD/mnt"
trap - EXIT
hdiutil convert master22.dmg -format UDZO -imagekey zlib-level=8 -ov -o '画迹-2.2-AppleSilicon.dmg'
hdiutil verify '画迹-2.2-AppleSilicon.dmg' > verify-dmg.log
