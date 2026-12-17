#!/usr/bin/env bash
# Run in a fresh extracted FFmpeg source tree with LLVM-MinGW on PATH.
set -euo pipefail
export SOURCE_DATE_EPOCH=1735689600
./configure --target-os=mingw32 --arch=x86_64 --enable-cross-compile \
  --cross-prefix=x86_64-w64-mingw32- --cc=x86_64-w64-mingw32-clang \
  --disable-x86asm --disable-autodetect --disable-network --disable-debug --disable-doc \
  --disable-gpl --disable-nonfree --disable-avdevice --disable-ffplay --disable-everything \
  --enable-ffmpeg --enable-ffprobe --enable-protocol=file,pipe,fd \
  --enable-demuxer=mp3,wav,flac,mov,aac,ogg,aiff \
  --enable-parser=aac,flac,mpegaudio,opus,vorbis,mjpeg,png \
  '--enable-decoder=mp3,mp3float,flac,pcm_*,adpcm_*,aac,alac,mp1,mp2,mp1float,mp2float,opus,vorbis,png,mjpeg' \
  --enable-encoder=pcm_f32le --enable-muxer=pcm_f32le \
  --enable-filter=aresample,aformat,anull,abuffer,abuffersink,atrim,asetpts,pan \
  --extra-ldflags=-Wl,--no-insert-timestamp
grep -Fq 'CONFIG_GPL 0' config.h
grep -Fq 'CONFIG_NONFREE 0' config.h
for feature in PCM_F32LE_MUXER PCM_F32LE_ENCODER ARESAMPLE_FILTER FD_PROTOCOL PIPE_PROTOCOL MP3_DEMUXER FLAC_DEMUXER WAV_DEMUXER; do
  grep -Fxq "#define CONFIG_${feature} 1" config_components.h
done
make -j"${JOBS:-3}" ffmpeg.exe ffprobe.exe
