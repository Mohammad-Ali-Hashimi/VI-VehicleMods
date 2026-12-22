#!/bin/sh
# Builds ampr_emu (libSceAmpr.sprx, the AMPR emulator that ShadowMount+ loads as a fakelib) with our
# patches from tools/patches/ampr_emu, inside a PS5 payload SDK image that has C++ headers
# (llvm 18, ps5-payload-sdk 0.42). Build that image once:
#   docker build -t ps5-sdk-cpp tools/docker/ps5-sdk
# Then run from the repo root (Git Bash):
#   MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" ps5-sdk-cpp sh /work/tools/build-ampr-emu.sh
# Output: bin/libSceAmpr.sprx
set -e
WORK=${VIMOD_WORK:-/work}
AMPR_EMU_COMMIT=cfa85df379f6eeeb165d7badf9b648e266fe77b7   # 0.4.2.1
if [ ! -d "$WORK/third_party/ampr_emu" ]; then
  git clone https://github.com/drakmor/ampr_emu "$WORK/third_party/ampr_emu"
  git -C "$WORK/third_party/ampr_emu" checkout -q $AMPR_EMU_COMMIT
fi
cd "$WORK/third_party/ampr_emu"
for p in "$WORK"/tools/patches/ampr_emu/*.patch; do
  if git apply --check "$p" 2>/dev/null; then git apply "$p"; echo "applied $(basename "$p")"
  elif git apply -R --check "$p" 2>/dev/null; then echo "already applied: $(basename "$p")"
  else echo "error: $(basename "$p") does not apply to third_party/ampr_emu" >&2; exit 1; fi
done
# No debug log by default: its code imports gmtime_r and strftime, and on firmware 12.70 the game then dies
# at launch with 0xa0020101 (PRX_NOT_RESOLVED_FUNCTION) in the thread ampr_log_writer.
# VIMOD_AMPR_LOG=1 builds with the log (it worked on 13.60), without waiting on log flushes: /app0 is
# read-only, and a critical line that waits for its flush slows the game to a crawl.
if [ "${VIMOD_AMPR_LOG:-0}" = 1 ]; then
  make -B verify AMPR_DEBUG_LOG=1 \
    'LOG_DEFINES=-DAMPR_EMU_DEBUG_LOG=1 -DAMPR_EMU_COMMAND_LOG=0 -DAMPR_EMU_DEBUG_LOG_CRITICAL_SYNC_FSYNC=0'
else
  make -B verify AMPR_DEBUG_LOG=0
  if grep -E '^(gmtime_r|strftime)$' out/payload-sdk/obj/generated/*.imports.txt; then
    echo "error: the emulator still imports the functions above, which crash the game on 12.70" >&2
    exit 1
  fi
fi
mkdir -p "$WORK/bin"
cp out/payload-sdk/libSceAmpr.sprx "$WORK/bin/libSceAmpr.sprx"
ls -la "$WORK/bin/libSceAmpr.sprx"
