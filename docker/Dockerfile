FROM m.daocloud.io/docker.io/library/debian:bookworm-slim

RUN sed -i 's|http://deb.debian.org|http://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y \
    gcc \
    libc-dev \
    valgrind \
    python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

ENV CFLAGS="-fprofile-arcs -ftest-coverage -g -O0"
