#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum --quiet --check SHA256SUMS
[[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Требуется Linux x86-64.' >&2; exit 1; }
for tool in uv ffmpeg ffprobe ld objdump ldd; do
    command -v "$tool" >/dev/null || { echo "Для установки нужен $tool." >&2; exit 1; }
done
deps=$(ldd audio/libmpv.so.2)
if [[ $deps == *'not found'* ]]; then echo "$deps" >&2; exit 1; fi
prefix=$HOME/.local/share/Sareo-Beta01.3
mkdir -p "$(dirname "$prefix")"
mkdir -m 700 "$prefix" || { echo "Каталог уже существует: $prefix" >&2; exit 1; }
trap 'rm -rf -- "$prefix"' EXIT
cp -R audio "$prefix/"
mkdir "$prefix/loader" "$prefix/bin"
ln -s ../audio/libmpv.so.2 "$prefix/loader/libmpv.so.2"
ln -s libmpv.so.2 "$prefix/loader/libmpv.so"
uv venv --python 3.13 "$prefix/env"
uv pip install --require-hashes --only-binary=:all: --python "$prefix/env" -r requirements-beta.lock
uv pip check --python "$prefix/env"
for name in sareo yanjaro yanjaro-music; do install -m755 launch.sh "$prefix/bin/$name"; done
LD_LIBRARY_PATH="$prefix/loader" "$prefix/env/bin/python" -I - "$prefix/audio" <<'PY'
from pathlib import Path
import sys
from PySide6.QtCore import QCoreApplication
from yanjaro.player import Player
application = QCoreApplication([])
player = Player("null")
if not player.state["ready"]:
    sys.exit(player.error)
expected = Path(sys.argv[1]).resolve()
loaded = {Path(s.split(maxsplit=5)[5]) for s in Path("/proc/self/maps").read_text().splitlines() if "/" in s}
missing = [p.name for p in expected.glob("*.so.*") if p.resolve() not in loaded]
if missing:
    sys.exit("Не удалось загрузить библиотеки Sareo: " + ", ".join(missing))
player.close()
PY
trap - EXIT
printf 'Запуск: "%s/bin/sareo" --my-music\n' "$prefix"
