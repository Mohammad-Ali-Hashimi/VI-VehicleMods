#!/bin/sh
# Builds openrage-cli (Linux binary) inside a rust container.
# Run from the repo root (Git Bash):
#   MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-target:/target \
#     -v vi-cargo:/usr/local/cargo/registry -v vi-rustup:/usr/local/rustup \
#     rust:1-bookworm sh /work/tools/build-openrage.sh
# Output: bin/openrage-cli
# CARGO_BUILD_JOBS (default 2) is how many crates build at once: with more, Docker Desktop's 8 GB run out
# and the build ends with "could not compile or-io".
set -e
WORK=${VIMOD_WORK:-/work}
# The commit our patches are made against
OPENRAGE_COMMIT=37d357b954c128e85c2051c4828a5ed047779102
SRC=$WORK/third_party/openrage
if [ ! -d "$SRC" ]; then
  git clone https://github.com/ragetools/openrage "$SRC"
fi
cd "$SRC"
git config --global --add safe.directory "$SRC" 2>/dev/null || true
# Our patches build on one another, so they go onto a clean checkout, all of them or none. The stamp says
# which patches the tree holds. A tree with other changes is put aside with git stash, not thrown away.
WANT="$OPENRAGE_COMMIT $(cat "$WORK"/tools/patches/openrage/*.patch | sha256sum | cut -d' ' -f1)"
STAMP=.git/vimod-patches
if [ "$(cat $STAMP 2>/dev/null)" != "$WANT" ]; then
  if [ -n "$(git status --porcelain)" ]; then
    git -c user.name=vimod -c user.email=vimod@localhost stash push -q -u -m "before our patches changed"
    echo "third_party/openrage had changes: kept in its git stash"
  fi
  git checkout -q $OPENRAGE_COMMIT
  for p in "$WORK"/tools/patches/openrage/*.patch; do
    git apply "$p" || { echo "error: $(basename "$p") does not apply" >&2; exit 1; }
    echo "applied $(basename "$p")"
  done
  echo "$WANT" > $STAMP
fi
if command -v apt-get >/dev/null; then
  apt-get update -qq >/dev/null 2>&1 || true
  apt-get install -y -qq pkg-config libssl-dev cmake clang libasound2-dev libudev-dev >/dev/null 2>&1 || true
fi
rustup show active-toolchain || rustup toolchain install
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-/target} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-2} CARGO_INCREMENTAL=0
LOG=$CARGO_TARGET_DIR/vimod-build.log
mkdir -p "$CARGO_TARGET_DIR"
if ! cargo build --release --bin openrage-cli > "$LOG" 2>&1; then
  tail -60 "$LOG"
  echo "error: openrage did not build. 'signal: 9' above means Docker ran out of memory: give WSL more swap" \
       "(~/.wslconfig) or run with -e CARGO_BUILD_JOBS=1" >&2
  exit 1
fi
mkdir -p "$WORK/bin"
cp "$CARGO_TARGET_DIR/release/openrage-cli" "$WORK/bin/openrage-cli"
ls -la "$WORK/bin/openrage-cli"
