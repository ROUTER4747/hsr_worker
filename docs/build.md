# Building HSR Worker

For everyday use, download a [packaged release](https://github.com/ROUTER4747/hsr_worker/releases/latest). To build the desktop app, work from the repository root on the target OS. Use Flutter 3.50.3 stable and Python 3.14 with Tk. Put Flutter and Dart on your PATH.

## Windows x64 and Linux x64

Windows requires Visual Studio with Desktop development with C++ and the Windows SDK. On Ubuntu 22.04 install the native dependencies first.

```sh
sudo apt-get update
sudo apt-get install clang cmake ninja-build pkg-config libgtk-3-dev libstdc++-12-dev
```

Create and activate a virtual environment. Use `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash after the first command.

```sh
python -m venv .venv
```

```sh
python -m pip install -r requirements.txt pyinstaller==6.22.3
python build-desktop.py
```

The script downloads Android Platform Tools from Google, builds the service and Flutter app, verifies service initialization and ADB, runs focused tests and writes a ZIP or tar.gz under `build/`. The [Desktop builds workflow](../.github/workflows/desktop.yml) runs the same commands on GitHub Actions.

## macOS arm64

Use an Apple Silicon Mac running macOS 14 or newer. Install Apple Command Line Tools and Android Platform Tools. Put `adb` on your PATH.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.22.3
shasum -a 256 -c service.sha256
ADB="$(command -v adb)" bash build-mac.sh
codesign --verify --deep --strict "build/HSR Worker.app"
```

The build creates a locally signed `build/HSR Worker.app`.

## Android service

The repository includes a service JAR and checksum. To rebuild it from [Java source](../vendor/m7a/Android/device-service), set `JAVA_HOME` to JDK 21 and `ANDROID_HOME` to an Android SDK with Platform 36 and Build Tools 36.0.0. Run `bash build-service.sh` before packaging. The script updates both the JAR and its checksum.

## Tests without a phone

```sh
python -m unittest discover -s tests
cd ui
flutter pub get
dart analyze lib test
flutter test
```

Tests that need local game captures are skipped when `tests/frames` is absent. The released application does not need those files.

[← Back to HSR Worker](../README.md)
