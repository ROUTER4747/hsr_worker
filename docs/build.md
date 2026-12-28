# Сборка HSR Worker для macOS

Для обычной установки скачайте [готовое приложение](https://github.com/ROUTER4747/hsr_worker/releases/latest). Для сборки нужен Mac с Apple Silicon, macOS 14+, Apple Command Line Tools, Flutter 3.50.3, Python 3.14 с Tk и Android Platform Tools. Добавьте `flutter`, `dart` и `adb` в PATH.

В корне репозитория выполните

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.22.3
shasum -a 256 -c service.sha256
ADB="$(command -v adb)" bash build-mac.sh
codesign --verify --deep --strict "build/HSR Worker.app"
```

Пакет появится в `build/HSR Worker.app`. Скрипт создаёт локальную подпись. Для пересборки Android-сервиса из [Java-исходников](../vendor/m7a/Android/device-service) укажите JAVA_HOME для JDK 21 и ANDROID_HOME для Android SDK с Platform 36 и Build Tools 36.0.0, затем выполните `bash build-service.sh` перед сборкой Mac.

## Проверка без телефона

```sh
python -m unittest discover -s tests
(cd ui && flutter pub get && dart analyze lib test && flutter test)
```

Проверки на дополнительных игровых записях пропускаются, если нет локального каталога `tests/frames`. Для сборки и запуска приложения эти записи не нужны.

[← К инструкции](../README.md)
