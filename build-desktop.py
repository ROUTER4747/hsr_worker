"""Package the desktop client and its private Python service."""

import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path


def run(*args, cwd=None, **kwargs):
    return subprocess.run(args, check=True, cwd=cwd, **kwargs)


def build():
    windows = sys.platform == "win32"
    target = "windows" if windows else "linux"
    suffix = ".exe" if windows else ""
    root = Path(__file__).resolve().parent
    os.chdir(root)
    work = root / "build"
    work.mkdir(exist_ok=True)
    tools = work / "platform-tools.zip"
    urllib.request.urlretrieve(
        f"https://dl.google.com/android/repository/platform-tools-latest-{target}.zip",
        tools,
    )
    with zipfile.ZipFile(tools) as z:
        z.extractall(work)
    adb = work / "platform-tools" / ("adb" + suffix)
    adb.chmod(0o755)
    spec = work / "worker"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "-y",
        "--console",
        "--python-option",
        "X utf8",
        "--onedir",
        "--name",
        "WorkerService",
        "--exclude-module",
        "tkinter",
        "--specpath",
        spec,
        "--workpath",
        spec / "tmp",
        "--distpath",
        spec / "dist",
        "--paths",
        root / "vendor/m7a/Android/device-service/scripts",
    ]
    for d in ["calibration", "vendor/rapidocr", "vendor/m7a/assets", "vendor/src"]:
        args.extend(["--add-data", f"{root / d}:{d}"])
    for f in [
        "service.jar",
        "service.sha256",
        "vendor/ADB-NOTICE.txt",
        "vendor/m7a/LICENSE",
    ]:
        args.extend(["--add-data", f"{root / f}:{Path(f).parent.as_posix()}"])
    run(*args, root / "desktop.py")
    flutter = shutil.which("flutter")
    run(flutter, "pub", "get", cwd="ui")
    run(flutter, "build", target, "--release", cwd="ui")
    bundle = root / (
        "ui/build/windows/x64/runner/Release"
        if windows
        else "ui/build/linux/x64/release/bundle"
    )
    assert (bundle / ("hsr_worker" + suffix)).exists()
    dest = bundle / "WorkerService"
    shutil.copytree(spec / "dist/WorkerService", dest, dirs_exist_ok=True)
    for tool in [adb, *adb.parent.glob("*.dll"), adb.parent / "NOTICE.txt"]:
        shutil.copy2(tool, dest / "_internal")
    result = run(
        dest / ("WorkerService" + suffix),
        input=b'{"op":"init"}\n',
        stdout=subprocess.PIPE,
    )
    assert any(
        json.loads(line)["event"] == "data" for line in result.stdout.splitlines()
    ), result.stdout
    run(dest / "_internal" / adb.name, "version")
    # Regression checks run without a live game or private fixtures.
    run(
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-p",
        "test_accounts.py",
    )
    run(
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-p",
        "test_diagnostics.py",
    )
    run(
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-p",
        "test_profiles.py",
    )
    name = "HSR-Worker-" + target + "-x64"
    stage = work / "package" / name
    stage.parent.mkdir(exist_ok=True)
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(bundle, stage, symlinks=True)
    fmt = "zip" if windows else "gztar"
    shutil.make_archive(str(work / name), fmt, stage.parent, stage.name)


if __name__ == "__main__":
    build()
