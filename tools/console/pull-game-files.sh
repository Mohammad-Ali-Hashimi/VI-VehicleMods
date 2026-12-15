#!/bin/sh
# Copies GTA VI files from the PS5 over FTP into game/ (read-only on the console).
# The game must be mounted (it is while installed + started once): /mnt/sandbox/PPSA38500_000/app0
# Usage: tools/console/pull-game-files.sh [file ...]   (default: executable + small archives)
cd "$(dirname "$0")/../.." || exit 1
[ -f vimod.env ] && . ./vimod.env
[ -n "$PS5_HOST" ] || { echo "PS5_HOST is not set: copy vimod.env.example to vimod.env"; exit 1; }
FTP_PORT="${FTP_PORT:-2121}"
SRC="ftp://$PS5_HOST:$FTP_PORT/mnt/sandbox/PPSA38500_000/app0"
mkdir -p game
[ $# -eq 0 ] && set -- eboot.bin packs.rpf data.rpf common.rpf textures.rpf appdata0.rpf script_concat.rpf
for f in "$@"; do
  curl -s --max-time 1800 -o "game/$f" "$SRC/$f" && echo "$f $(stat -c%s "game/$f")"
done
