#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
: "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK}"
: "${JAVA_HOME:?Set JAVA_HOME to JDK 21}"
sdk="$ANDROID_HOME/platforms/android-${PLATFORM:-36}/android.jar"
d8="$ANDROID_HOME/build-tools/${BUILD_TOOLS:-36.0.0}/lib/d8.jar"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
mkdir "$build/classes"
find vendor/m7a/Android/device-service/src/main/java -name '*.java' > "$build/sources"
"$JAVA_HOME/bin/javac" --release 11 -encoding UTF-8 -classpath "$sdk" -d "$build/classes" @"$build/sources"
"$JAVA_HOME/bin/jar" cf "$build/classes.jar" -C "$build/classes" .
"$JAVA_HOME/bin/java" -cp "$d8" com.android.tools.r8.D8 --release --min-api 29 --lib "$sdk" --output "$build/service.jar" "$build/classes.jar"
cp "$build/service.jar" service.jar
shasum -a 256 service.jar > service.sha256
