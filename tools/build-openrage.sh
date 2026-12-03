#!/bin/sh
# Builds openrage-cli (Linux binary) inside a rust container.
# Run from the repo root (Git Bash):
#   MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-target:/target \
#     -v vi-cargo:/usr/local/cargo/registry -v vi-rustup:/usr/local/rustup \
#     rust:1-bookworm sh /work/tools/build-openrage.sh
# Output: bin/openrage-cli
set -e
[ -d /work/third_party/openrage ] || git clone --depth 1 https://github.com/ragetools/openrage /work/third_party/openrage
cd /work/third_party/openrage
# Our fixes on top of upstream (tools/openrage-patches); skipped when already applied
for p in /work/tools/openrage-patches/*.patch; do
  if git apply --check "$p" 2>/dev/null; then git apply "$p"; echo "applied $(basename "$p")"; fi
done
apt-get update -qq >/dev/null && apt-get install -y -qq pkg-config libssl-dev cmake clang libasound2-dev libudev-dev >/dev/null 2>&1 || true
rustup show active-toolchain || rustup toolchain install
export CARGO_TARGET_DIR=/target
cargo build --release --bin openrage-cli 2>&1 | grep -E "^error|Finished|could not compile" | head -40
mkdir -p /work/bin
cp /target/release/openrage-cli /work/bin/openrage-cli
ls -la /work/bin/openrage-cli
