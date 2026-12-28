#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
: "${ADB:?Set ADB to the path to platform-tools/adb}"
D="${BUILD_DIR:-$PWD/build}"
mkdir -p "$D"
python -m PyInstaller --clean -y --console --onedir --name WorkerService --exclude-module tkinter \
   --specpath "$D" --workpath "$D/tmp" --distpath "$D/dist" \
   --paths "$PWD/vendor/m7a/Android/device-service/scripts" \
   --add-data "$PWD/calibration:calibration" --add-binary "$ADB:." --add-data "$PWD/vendor/rapidocr:vendor/rapidocr" --add-data "$PWD/service.jar:." --add-data "$PWD/service.sha256:." \
   --add-data "$PWD/vendor/src:vendor/src" --add-data "$PWD/vendor/m7a/LICENSE:vendor/m7a" --add-data "$PWD/vendor/m7a/assets:vendor/m7a/assets" \
   --add-data "$PWD/vendor/ADB-NOTICE.txt:vendor" "$PWD/desktop.py"
