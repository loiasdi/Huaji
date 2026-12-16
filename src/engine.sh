#!/bin/bash
set -eu
export PYTHONDONTWRITEBYTECODE=1
buildenv/bin/pyinstaller --noconfirm --onedir --name PaintEngine --target-arch arm64 --exclude-module tkinter --exclude-module matplotlib --exclude-module IPython --exclude-module pytest --exclude-module PIL.ImageTk --exclude-module scipy.datasets --hidden-import skimage.morphology._skeletonize --collect-data skimage.morphology --hidden-import scipy.ndimage._ni_label --hidden-import scipy.spatial._ckdtree paint.py >freeze.log 2>&1 || { tail -35 freeze.log; exit 1; }
tail -10 freeze.log
du -sh dist/PaintEngine
dist/PaintEngine/PaintEngine --help | head -5
