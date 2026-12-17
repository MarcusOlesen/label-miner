#!/bin/bash
# Builds Label Miner for the Mac:
#   dist/Label Miner.app -> build/installer/Label-Miner-Mac.dmg
#
# Run from anywhere:  packaging/build_mac.sh
# One-time setup:     pip install -e '.[ocr,gui,build]' -c requirements.txt
#
# The app runs on the kind of Mac it is built on (Apple chip or Intel). It is
# signed "ad hoc" by PyInstaller, not with a paid Apple account, so the Mac
# asks the user to allow it the first time (see the manual).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "1/2  PyInstaller..."
python -m PyInstaller packaging/Label-Miner.spec --noconfirm --clean --workpath build/pyinstaller

echo "2/2  Disk image..."
# The app next to a shortcut to Programmer, to drag it onto
rm -rf build/dmg && mkdir -p build/dmg build/installer
ditto "dist/Label Miner.app" "build/dmg/Label Miner.app"
ln -s /Applications build/dmg/Programmer
hdiutil create -volname "Label Miner" -srcfolder build/dmg -fs HFS+ -format UDZO -ov \
    build/installer/Label-Miner-Mac.dmg

echo "Done: build/installer/Label-Miner-Mac.dmg"
