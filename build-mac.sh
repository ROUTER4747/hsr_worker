#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export BUILD_DIR="${BUILD_DIR:-$PWD/build}"
export ADB="${ADB:-$(command -v adb)}"
: "${ADB:?Provide the absolute path of adb}"
flutter precache --macos
(cd ui && flutter pub get)
bash build-service-mac.sh
bash assemble-ui.sh
bash package-ui.sh
