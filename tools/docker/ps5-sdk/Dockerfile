# PS5 homebrew SDK 0.42 + C++ headers (LLVM 18.1.8), for VI-VehicleMods' build-ampr-emu.sh
# Build once:  docker build -t ps5-sdk-cpp .
FROM ubuntu:24.04

RUN apt-get update && apt-get install -y --no-install-recommends \
      bash ca-certificates clang-18 cmake curl git lld-18 llvm-18 make \
      python3 unzip wget xz-utils \
  && rm -rf /var/lib/apt/lists/*

# The SDK itself
RUN curl -fsSL -o /tmp/sdk.zip \
      https://github.com/ps5-payload-dev/sdk/releases/download/v0.42/ps5-payload-sdk.zip \
  && unzip -q /tmp/sdk.zip -d /opt && rm /tmp/sdk.zip

ENV PS5_PAYLOAD_SDK=/opt/ps5-payload-sdk

# The missing part: C++ headers and libraries, built by the SDK's own script
RUN curl -fsSL -o /tmp/libcxx.sh \
      https://raw.githubusercontent.com/ps5-payload-dev/sdk/v0.42/libcxx.sh \
  && MAKEFLAGS="-j$(nproc)" bash /tmp/libcxx.sh && rm /tmp/libcxx.sh

# The repo folder is mounted from Windows, so its owner differs
RUN git config --system --add safe.directory '*'

WORKDIR /work
