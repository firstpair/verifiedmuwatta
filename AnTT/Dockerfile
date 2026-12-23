# The AnTT worker for Verified Quran: Lean 4.35.0, the Lean-to-AnTT bridge built
# from Rattle revision 3237c1496bb7566637d2bacf51c67d8c984d4e56, and the two
# pinned AnTT binaries. Built for linux/amd64 so the binaries are the same files
# as in the Bible and Talmud workers.
FROM rust:1-trixie@sha256:a8a5f0a1e5fe7dfe1d352591e4a1c7dd2c08fd70475cae872cf3458ba0df0546 AS tools
ENV LEAN_SYSROOT=/opt/lean-4.35.0-linux PATH=/opt/lean-4.35.0-linux/bin:${PATH} LEAN_STACK_SIZE_KB=200000
RUN apt-get update && apt-get install -y --no-install-recommends zstd && rm -rf /var/lib/apt/lists/*
COPY lean-4.35.0-linux.tar.zst /tmp/
RUN echo "7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d  /tmp/lean-4.35.0-linux.tar.zst" | sha256sum -c \
    && tar --zstd -xf /tmp/lean-4.35.0-linux.tar.zst -C /opt && rm /tmp/lean-4.35.0-linux.tar.zst && lean --version
COPY antt /opt/antt/
RUN set -eux; mkdir -p /opt/bridge/bin; \
    cd /opt/antt/mathlib/tools/translate; \
    cargo build --offline --locked --release -j 4 --target-dir /tmp/tr; \
    cp /tmp/tr/release/tr /opt/bridge/bin/lean-to-antt; rm -rf /tmp/tr; \
    cd lean; lean -j2 -c /tmp/Dump.c Dump.lean; \
    leanc -O2 -o /opt/bridge/bin/lean-dump /tmp/Dump.c dump.c; rm /tmp/Dump.c; \
    cd ../base; lean -j2 -o /opt/bridge/TrOv.olean TrOv.lean; \
    LEAN_PATH=/opt/bridge /opt/bridge/bin/lean-dump /opt/bridge/overrides.dump -a TrOv

FROM debian:13.8@sha256:a6a49c76a9f57125e5351d1fabd20e68b6ee5a0d4a2346dc95e793f240f081c9
RUN apt-get update && apt-get install -y --no-install-recommends python3 libgcc-s1 libstdc++6 libgmp10 && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 verifier
ENV LEAN_SYSROOT=/opt/lean-4.35.0-linux ANTT=/opt/antt \
    PATH=/opt/lean-4.35.0-linux/bin:/opt/bridge/bin:${PATH} \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LEAN_STACK_SIZE_KB=200000 HOME=/home/verifier
COPY --from=tools /opt/lean-4.35.0-linux /opt/lean-4.35.0-linux
COPY --from=tools /opt/bridge /opt/bridge
COPY antt /opt/antt/
COPY bin /usr/local/bin/
RUN echo "61008ed2c260628a2a73fdce1643d9cdcaeb02d94f9e0acd66c128da80c577f8  /usr/local/bin/antt" | sha256sum -c \
    && echo "388fc89b22a125f72d275cb5bb737d1a2d8ff206ea02c2fe69ac8119aa8a3be7  /usr/local/bin/antt-core" | sha256sum -c \
    && antt --version && lean --version && python3 -V && sha256sum /opt/bridge/bin/* /opt/bridge/overrides.dump
USER verifier
WORKDIR /work
CMD ["sleep", "infinity"]
