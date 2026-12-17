[← Sareo](../README.md) · [English](start.en.md)

# От установки до первой песни

Скачай [установочный ZIP](https://github.com/zinverno/yanjaro/releases/download/sareo-beta-01.3/Sareo-Beta01.3-linux-x86_64.zip) и [его контрольную сумму](https://github.com/zinverno/yanjaro/releases/download/sareo-beta-01.3/Sareo-Beta01.3-linux-x86_64.zip.sha256) в одну папку. Из этой папки выполни команды ниже. Выбери новый каталог для распаковки. При несовпадении суммы установка остановится.

```bash
sha256sum --check Sareo-Beta01.3-linux-x86_64.zip.sha256 &&
  unzip Sareo-Beta01.3-linux-x86_64.zip -d sareo-install &&
  bash sareo-install/Sareo-Beta01.3/install.sh
```

[Все файлы выпуска](https://github.com/zinverno/yanjaro/releases/tag/sareo-beta-01.3) · [Сборка из исходников](development.md).

Нужны Linux x86-64, графический сеанс, D-Bus, PipeWire, uv, Python 3.13, FFmpeg и ffprobe. Для Python-зависимостей нужен интернет или готовый кэш uv. Комплект предназначен для Manjaro x86-64 с libplacebo.so.360, OpenSSL 4, libass, LuaJIT, libpulse и совместимыми системными библиотеками. На другом дистрибутиве может понадобиться [пересборка движка](development.md).

## Первое прослушивание

После установки запусти:

```bash
"$HOME/.local/share/Sareo-Beta01.3/bin/sareo" --my-music
```

В «Моих файлах» нажми «Добавить файлы», укажи MP3, FLAC или WAV длительностью от 12 секунд до 10 минут, подтверди локальный анализ и нажми «Слушать». Если диалог выбирает только один файл, добавляй по одному. Для обновления старых подписей установи ffprobe и заново выбери неизменённые оригиналы.

Чтобы вызывать плеер по имени, добавь в текущий сеанс `export PATH="$HOME/.local/share/Sareo-Beta01.3/bin:$PATH"`. После этого работают `sareo --my-music`, `yanjaro` и `yanjaro-music`.

При нехватке памяти окно может запаздывать на переходе между песнями. После перемотки индикатор времени и слышимый момент могут расходиться.

## Обновление, возврат и удаление

Закрой плеер. Сохрани прежнее окружение и копии каталогов `${XDG_CONFIG_HOME:-$HOME/.config}/yanjaro`, `${XDG_STATE_HOME:-$HOME/.local/state}/yanjaro`, `~/.local/share/yanjaro-open-music-v1` и `~/.local/share/sareo-listening-v1`, если они существуют. Установи новую версию рядом со старой. Для возврата отдельно сохрани новый профиль, восстанови старые копии по исходным путям и запусти прежнюю версию.

Для удаления закрой приложение и удали только выделенный каталог `~/.local/share/Sareo-Beta01.3`. Музыка, профиль и системная связка ключей находятся отдельно.

[Сообщить о проблеме](https://github.com/zinverno/yanjaro/issues/new/choose) · [Как устроена карта](sound.md)
