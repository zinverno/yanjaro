# Лицензия и сторонние компоненты

С Beta 01.3 (`0.2.0rc8+sareo.beta1.3`) Zinverno распространяет собственный код Sareo, оригинальные символы и оформление этой редакции на условиях [PolyForm Noncommercial 1.0.0](LICENSE). Правообладатель подтвердил право сменить лицензию своей работы и опубликовать оформление. Для разделов, пришедших из Yanjaro или Beta 01.2, продолжают действовать права, уже предоставленные получателям тех версий по GPL-3.0-or-later. Это относится также к модулям Phrasing, локального импорта и карты, входившим в tester. [Публичный rc4](https://github.com/zinverno/yanjaro/releases/tag/v0.2.0rc4).

Copyright © 2026 zinverno and Yanjaro contributors. Старые уведомления об исходном авторстве сохраняются. Редакция 01.3 содержит самостоятельную обработку меток ffprobe и повторов. Исходный внешний патч и испытательные записи не входят в комплект.

## Компоненты со своими лицензиями

| Компонент | Условия и способ поставки |
|---|---|
| 16 символов GNOME Adwaita | Неизменённые SVG, LGPL-3.0-only или CC-BY-SA-3.0. [Авторы, источники, хеши и тексты](yanjaro/icons/README.md). |
| Cormorant Garamond, Inter, Manrope | В wheel четыре TTF и три исходных уведомления SIL OFL 1.1. [Файлы шрифтов и лицензии](yanjaro/fonts). |
| libmpv 0.41.0 | Отдельная заменяемая библиотека. Воспроизведение использует LGPL-вариант, PipeWire/PulseAudio и FFmpeg без GPL-компонентов. Условия исходных файлов и авторство указаны в [Copyright этой версии](https://github.com/mpv-player/mpv/blob/v0.41.0/Copyright). |
| FFmpeg 8.0.4 внутри звукового движка | Раздельные shared objects, конфигурация LGPL-3.0-or-later с OpenSSL и zlib. Внешние системные команды ffmpeg и ffprobe для импорта вызываются как отдельные процессы. [Условия FFmpeg](https://ffmpeg.org/legal.html). |
| Системные библиотеки | Требуются динамические libass (BSD), libplacebo (LGPL-2.1-or-later), PipeWire (MIT/LGPL), libpulse (LGPL), LuaJIT (MIT), OpenSSL 4 (Apache-2.0), zlib и их зависимости дистрибутива. Пакеты поставляет дистрибутив. |
| python-mpv 1.0.8 | Вариант LGPL-2.1-or-later. Python-модуль загружает libmpv через ctypes. [Пакет и исходный текст](https://pypi.org/project/python-mpv/1.0.8/). |
| PySide6 Essentials, shiboken6 и Qt 6.11.2 | Отдельные колёса. Приложение использует Core, Gui, Network, Qml, Quick, Controls, Layouts, Shapes и Dialogs. Используется вариант LGPLv3. qsb — отдельный инструмент разработки. [исходники PySide6 и shiboken6 6.11.2](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.2-src/), [исходники Qt 6.11.2](https://download.qt.io/archive/qt/6.11/6.11.2/single/). |
| yandex-music 3.2.0 | Отдельный модуль LGPL-3.0-only, исходники доступны в установленном окружении и [у проекта](https://pypi.org/project/yandex-music/3.2.0/). |
| NumPy 2.2.6, SciPy 1.15.3 | BSD-3-Clause и дополнительные уведомления внутри колёс, в том числе для BLAS и библиотек времени выполнения. |
| Другие Python-пакеты | SecretStorage, pycparser, idna и PySocks — BSD; Jeepney, charset-normalizer, urllib3 и setuptools — MIT; cffi — MIT-0; requests — Apache-2.0; cryptography — Apache-2.0 или BSD-3-Clause; certifi — MPL-2.0; typing-extensions — PSF-2.0. Полные уведомления сопровождают конкретные версии из requirements.lock. |

Условия Sareo распространяются только на собственный материал. Разрешены замена LGPL-библиотек и отладка изменений в них, в том числе обратная разработка для такой отладки. Контрольные суммы проверяют первоначальную поставку. После установки плеер не проверяет подпись библиотек. Файлы движка находятся в `Sareo-Beta01.3/audio/`, Python-библиотеки — в отдельном `env/`. Архивы исходников mpv и FFmpeg поставляются рядом с установщиком. Скрипт сборки проверяет хеши обоих архивов. [Пересборка](docs/development.md).
