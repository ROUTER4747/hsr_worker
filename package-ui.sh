#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
: "${BUILD_DIR:=$PWD/build}"
: "${OUT:=$BUILD_DIR/HSR Worker.app}"
APP="$OUT/Contents"
mkdir -p "$APP"/{MacOS,Resources,Frameworks}
cp ui/macos/Info.plist "$APP/"
FRAME=ui/build/native
for file in App FlutterMacOS; do
  ditto "$FRAME/$file.framework" "$APP/Frameworks/$file.framework"
  codesign --force -s - "$APP/Frameworks/$file.framework"
done
if [[ -f ui/macos/Worker.icns ]]; then cp ui/macos/Worker.icns "$APP/Resources/"; fi
ditto "$BUILD_DIR/dist/WorkerService" "$APP/Resources/WorkerService"
clang -arch arm64 -fobjc-arc -mmacosx-version-min=14.0 -F"$FRAME" -framework Cocoa -framework FlutterMacOS -Wl,-rpath,@executable_path/../Frameworks -o "$APP/MacOS/Worker" ui/macos/main.m
codesign --force --sign - "$OUT"
codesign --verify --deep --strict "$OUT"
