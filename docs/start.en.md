[← Sareo](../README.en.md) · [Русский](start.md)

# First listen on Linux x86-64

Download the [Linux installer](https://github.com/zinverno/yanjaro/releases/download/sareo-beta-01.3/Sareo-Beta01.3-linux-x86_64.zip) and [its checksum](https://github.com/zinverno/yanjaro/releases/download/sareo-beta-01.3/Sareo-Beta01.3-linux-x86_64.zip.sha256) to the same folder. Run these commands there, using a fresh extraction directory. Installation stops if the checksum differs.

```bash
sha256sum --check Sareo-Beta01.3-linux-x86_64.zip.sha256 &&
  unzip Sareo-Beta01.3-linux-x86_64.zip -d sareo-install &&
  bash sareo-install/Sareo-Beta01.3/install.sh
```

[Release assets](https://github.com/zinverno/yanjaro/releases/tag/sareo-beta-01.3) · [Build from source](development.md).

Use a graphical session with D-Bus and PipeWire, uv, Python 3.13, FFmpeg and ffprobe. The installer targets Manjaro x86-64 with libplacebo.so.360, OpenSSL 4, libass, LuaJIT, libpulse and compatible system libraries. Other distributions may need a rebuild. Installing Python dependencies requires internet access or a populated uv cache.

```bash
"$HOME/.local/share/Sareo-Beta01.3/bin/sareo" --my-music
```

Select **Добавить файлы** to add local MP3, FLAC or WAV files, 12 seconds to 10 minutes each. Confirm local analysis and press **Слушать**. If the file picker only selects one track, add them one by one. To refresh missing tags, install ffprobe and add the original files again.

To launch by name, run `export PATH="$HOME/.local/share/Sareo-Beta01.3/bin:$PATH"` in your shell. You can then use `sareo --my-music` or the original commands `yanjaro` and `yanjaro-music`.

Under memory pressure the interface may lag at a track change. The displayed time after a seek can differ from the audible position.

## Upgrade, roll back or uninstall

Close the app. Keep the previous environment and back up any existing `${XDG_CONFIG_HOME:-$HOME/.config}/yanjaro`, `${XDG_STATE_HOME:-$HOME/.local/state}/yanjaro`, `~/.local/share/yanjaro-open-music-v1` and `~/.local/share/sareo-listening-v1` directories. Install alongside your previous version. To roll back, save the new profile separately, restore your backup and launch the old environment. To uninstall, close the app and remove only `~/.local/share/Sareo-Beta01.3`. Your music, profile and system keyring are stored elsewhere.
