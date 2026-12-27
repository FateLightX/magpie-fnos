#!/bin/bash
# 构建 magpie 的 fnOS 原生应用包（.fpk），内置控制面板，双架构输出到 dist/fnos-<架构>/
# 用法：bash packaging/build.sh
#   PKG_VERSION     应用包版本（默认读取 packaging/VERSION）
#   MAGPIE_VERSION  上游二进制版本（默认 0.1.4405）
#   MAGPIE_CACHE    下载缓存目录（默认 ~/.cache/magpie-fpk，不写入仓库）
set -euo pipefail

APP_NAME=magpie
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SRC="${ROOT}/packaging"
CACHE=${MAGPIE_CACHE:-${HOME}/.cache/magpie-fpk}
DIST="${ROOT}/dist"
FNPACK_VERSION=1.2.3
PKG_VERSION=${PKG_VERSION:-$(tr -d '[:space:]' < "${SRC}/VERSION")}
PKG_VERSION=${PKG_VERSION:-1.0.2}
MAGPIE_VERSION=${MAGPIE_VERSION:-0.1.4405}

mkdir -p "${CACHE}" "${DIST}"

download() {
    local url=$1 out=$2
    if [ -s "${out}" ]; then
        echo "已缓存: $(basename "${out}")"
        return 0
    fi
    echo "下载: ${url}"
    curl -fL --retry 5 --retry-delay 3 -o "${out}.part" "${url}"
    local expected actual
    expected=$(curl -sIL "${url}" | tr -d '\r' | awk 'tolower($1)=="content-length:"{n=$2} END{print n}')
    actual=$(wc -c < "${out}.part" | tr -d '[:space:]')
    if [ -n "${expected}" ] && [ "${expected}" != "${actual}" ]; then
        rm -f "${out}.part"
        echo "下载不完整: 期望 ${expected} 字节，实际 ${actual} 字节" >&2
        exit 1
    fi
    mv "${out}.part" "${out}"
}

FNPACK="${FNPACK:-$(command -v fnpack || true)}"
if [ -z "${FNPACK}" ]; then
    if [ "$(uname -s)" != "Linux" ]; then
        echo "fnpack 仅提供 Linux 版本；请在 Linux/CI 中运行，或通过 FNPACK 指定可执行文件" >&2
        exit 1
    fi
    FNPACK="${CACHE}/fnpack-${FNPACK_VERSION}"
    download "https://static2.fnnas.com/fnpack/fnpack-${FNPACK_VERSION}-linux-amd64" "${FNPACK}"
    chmod +x "${FNPACK}"
fi

build_arch() {
    local arch=$1 platform=$2 outdir=$3
    local bin="${CACHE}/magpie-cli-linux-${arch}-${MAGPIE_VERSION}"
    download "https://github.com/yetone/magpie-releases/releases/download/v${MAGPIE_VERSION}/magpie-cli-linux-${arch}" "${bin}"

    local work="${CACHE}/build-${outdir}"
    rm -rf "${work}"
    mkdir -p "${work}"
    cp -R "${SRC}/." "${work}/"
    cp "${bin}" "${work}/app/magpie"
    mkdir -p "${work}/app/panel"
    cp "${ROOT}/panel/app/server.py" "${work}/app/panel/server.py"
    cp -R "${ROOT}/panel/app/www" "${work}/app/panel/www"
    find "${work}/app/panel" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "${work}/app/panel" -name '*.pyc' -delete 2>/dev/null || true
    chmod +x "${work}/app/magpie" "${work}/app/panel/server.py" "${work}"/cmd/*
    sed -E \
        -e "s/^version[[:space:]]*=.*/version=${PKG_VERSION}/" \
        -e "s/^platform[[:space:]]*=.*/platform=${platform}/" \
        "${work}/manifest" > "${work}/manifest.tmp"
    mv "${work}/manifest.tmp" "${work}/manifest"

    ( cd "${work}" && "${FNPACK}" build )

    mkdir -p "${DIST}/${outdir}"
    if [ ! -f "${work}/${APP_NAME}.fpk" ]; then
        echo "fnpack 未生成 ${APP_NAME}.fpk" >&2
        exit 1
    fi
    mv -f "${work}/${APP_NAME}.fpk" "${DIST}/${outdir}/${APP_NAME}-${PKG_VERSION}-${outdir}.fpk"
    echo "输出: ${DIST}/${outdir}/${APP_NAME}-${PKG_VERSION}-${outdir}.fpk"
}

build_arch amd64 x86 fnos-x86
build_arch arm64 arm fnos-arm64

write_sum() {
    local file=$1 name=$2
    if command -v sha256sum >/dev/null 2>&1; then
        ( cd "${DIST}" && sha256sum "${file}" ) | awk -v name="${name}" '{print $1 "  " name}'
    else
        ( cd "${DIST}" && shasum -a 256 "${file}" ) | awk -v name="${name}" '{print $1 "  " name}'
    fi
}

{
    write_sum "fnos-x86/${APP_NAME}-${PKG_VERSION}-fnos-x86.fpk" \
        "${APP_NAME}-${PKG_VERSION}-fnos-x86.fpk"
    write_sum "fnos-arm64/${APP_NAME}-${PKG_VERSION}-fnos-arm64.fpk" \
        "${APP_NAME}-${PKG_VERSION}-fnos-arm64.fpk"
} > "${DIST}/SHA256SUMS"
