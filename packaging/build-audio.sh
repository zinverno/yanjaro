#!/usr/bin/env bash
# Build the replaceable playback libraries. Both arguments must be outside the source tree.
set -euo pipefail
out=$(realpath -m "${1:?output directory}")
cache=$(realpath -m "${2:?source archive directory}")
mkdir -p "$cache" "$(dirname "$out")"
mkdir "$out"
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
cd "$build"
fetch() {
    local name=$1 url=$2 hash=$3
    if [[ ! -f $cache/$name ]]; then
        curl --fail --location --silent --show-error "$url" -o "$build/download"
        echo "$hash  $build/download" | sha256sum --check
        mv "$build/download" "$cache/$name"
    fi
    echo "$hash  $cache/$name" | sha256sum --check
    tar xf "$cache/$name"
}
fetch ffmpeg-8.0.4.tar.xz https://ffmpeg.org/releases/ffmpeg-8.0.4.tar.xz 4ac09a40b68b0d5328c195b264ed92021d821bfc26dfba80c3be25c47aec2e3a
fetch mpv-0.41.0.tar.gz https://codeload.github.com/mpv-player/mpv/tar.gz/refs/tags/v0.41.0 ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209
export SOURCE_DATE_EPOCH=1735689600
export CFLAGS="-O2 -ffile-prefix-map=$build=."
export CXXFLAGS="$CFLAGS"
cd ffmpeg-8.0.4
./configure --prefix=/usr --libdir=/usr/lib --disable-x86asm --disable-static --enable-shared \
    --disable-debug --disable-doc --disable-programs --disable-autodetect --disable-gpl \
    --disable-nonfree --enable-version3 --enable-openssl --enable-zlib --disable-avdevice \
    --disable-everything --enable-protocol=file,http,https,tcp,tls,udp,crypto,pipe \
    --enable-demuxer=mp3,wav,flac,mov,aac,ogg,hls,matroska,image2,aiff,mpegts \
    --enable-parser=aac,flac,mpegaudio,opus,vorbis \
    '--enable-decoder=mp3,mp3float,flac,pcm_*,adpcm_*,aac,alac,mp1,mp2,mp1float,mp2float,opus,vorbis,png,mjpeg' \
    --enable-filter=aresample,aformat,anull,abuffer,abuffersink,atempo,volume,pan
make -j"${JOBS:-4}"
make DESTDIR="$build/stage" install
cd ../mpv-0.41.0
# Keep the host libplacebo/libass pkg-config paths usable while selecting our FFmpeg.
mkdir "$build/pkgconfig"
for pc in "$build"/stage/usr/lib/pkgconfig/*.pc; do
    sed "s|^prefix=/usr$|prefix=$build/stage/usr|;s|^libdir=/usr/lib$|libdir=$build/stage/usr/lib|;s|^includedir=/usr/include$|includedir=$build/stage/usr/include|" "$pc" > "$build/pkgconfig/$(basename "$pc")"
done
export PKG_CONFIG_PATH="$build/pkgconfig"
# The linker hashes the temporary staging RPATH before patchelf replaces it.
export LDFLAGS="-Wl,--build-id=none"
meson setup build --prefix=/usr --libdir=lib --buildtype=release --wrap-mode=nofallback \
    -Dauto_features=disabled -Dgl=disabled -Dlua=luajit -Dgpl=false -Dcplayer=false -Dlibmpv=true -Dpipewire=enabled -Dpulse=enabled
meson compile -C build -j"${JOBS:-4}"
DESTDIR="$build/stage" meson install -C build
python3 - "$build/stage/usr/include" <<'PYBUILD'
import fnmatch
import json
from pathlib import Path
import sys
entries = json.loads(Path("build/compile_commands.json").read_text())
if not any("-I" + sys.argv[1] in item["command"] for item in entries):
    sys.exit("mpv did not select the staged FFmpeg headers")
upstream = Path("Copyright").read_text().split("The following files are still GPL only")[1].split("None of the cases")[0]
excluded = [line.split()[0] for line in upstream.splitlines() if line.startswith("    ")]
for entry in entries:
    name = Path(entry["directory"], entry["file"]).resolve().relative_to(Path.cwd())
    if any(fnmatch.fnmatch(str(name), pattern) for pattern in excluded):
        sys.exit(f"Unexpected GPL-only input: {name}")
PYBUILD
mkdir "$out/licenses"
cp Copyright LICENSE.LGPL "$out/licenses/"
cp ../ffmpeg-8.0.4/{LICENSE.md,COPYING.LGPLv2.1,COPYING.LGPLv3,COPYING.GPLv3} "$out/licenses/"
for lib in "$build"/stage/usr/lib/*.so; do
    soname=$(patchelf --print-soname "$lib")
    install -m755 "$lib" "$out/$soname"
    if [[ $soname == libmpv.so.2 ]]; then
        patchelf --set-rpath '$ORIGIN:$ORIGIN/../audio' "$out/$soname"
    else
        patchelf --set-rpath '$ORIGIN' "$out/$soname"
    fi
done
closure=$(ldd -r "$out/libmpv.so.2" 2>&1)
if [[ $closure == *'not found'* || $closure == *'undefined symbol'* ]]; then
    echo "$closure" >&2
    exit 1
fi
