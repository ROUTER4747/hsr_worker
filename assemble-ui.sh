#!/bin/bash
set -eu
cd "$(dirname "$0")/ui"
flutter pub get --offline
flutter assemble --output=build/native -dTargetPlatform=darwin -dTargetFile=lib/main.dart -dBuildMode=release -dDarwinArchs=arm64 -dTreeShakeIcons=false release_macos_bundle_flutter_assets
