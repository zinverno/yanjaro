# Сборка и разработка

Для локального прослушивания нужны Linux x86-64, CPython 3.13, uv, графический сеанс, D-Bus, PipeWire, FFmpeg и ffprobe. Готовый движок собран на Manjaro x86-64. Другие ABI могут потребовать пересборки. Сборка требует Bash, gcc/g++, make, pkg-config, curl, tar, patchelf, Meson ≥1.3, Ninja, заголовки libass ≥0.12.2, libplacebo ≥6.338.2, LuaJIT 2.1, PipeWire, libpulse, OpenSSL (в готовом пакете ABI 4) и zlib. Установщик проверяет внешние библиотеки через ldd. Нужны также системные зависимости Qt для выбранной графической платформы. Python-зависимости устанавливает uv из PyPI или кэша.

Из корня клона или распакованного source.zip в Bash:

```bash
uv venv --python 3.13 .venv
uv pip install --require-hashes --only-binary=:all: --python .venv -r requirements.lock
uv pip install --python .venv meson==1.10.1 ninja==1.13.0
export PATH="$PWD/.venv/bin:$PATH"
mkdir -p dist
bash packaging/build-audio.sh dist/audio dist/upstream
python scripts/build-beta.py dist/audio dist/assets
unzip -q dist/assets/Sareo-Beta01.3-linux-x86_64.zip -d dist/install
bash dist/install/Sareo-Beta01.3/install.sh
"$HOME/.local/share/Sareo-Beta01.3/bin/sareo" --my-music
```

Сборка сохраняет точные исходные архивы mpv и FFmpeg в `dist/upstream`. Их можно скачать отдельно и положить в этот каталог до запуска сборки. Скрипт принимает новый каталог для готовых библиотек. Для работы с изменениями в клоне выполните:

```bash
export LD_LIBRARY_PATH="$HOME/.local/share/Sareo-Beta01.3/loader${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
./run.sh --my-music
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software OPENBLAS_NUM_THREADS=1 dbus-run-session -- .venv/bin/python -m unittest discover -s tests
```

В tests/studio/tones.json лежат признаки первых 12 секунд каждого из 16 синтетических сигналов для регрессионных тестов. Исходные сигналы задаёт tests/studio/synth.py.

Для пересборки шейдеров нужен qsb из Qt 6.11.2. Его можно установить в отдельное окружение разработки:

```bash
uv venv --python 3.13 .venv-shaders
uv pip install --python .venv-shaders PySide6-Addons==6.11.2
for name in matter veil; do
  .venv-shaders/bin/pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 "yanjaro/$name.frag" -o "yanjaro/$name.frag.qsb"
done
```

При внесении изменений опишите пользовательский сценарий, способ проверки, происхождение кода и лицензию сторонних материалов в PR. Удалите личные данные из примеров. Старый PKGBUILD, AUR и контейнерные проверки rc4 относятся к [исторической версии](Yanjaro-rc4.md).

Для сообщения об уязвимости запросите приватный канал у сопровождающего через [Issues](https://github.com/zinverno/yanjaro/issues/new/choose). В публичном запросе достаточно слов «нужен закрытый контакт по безопасности». Передайте детали только после получения закрытого контакта.
