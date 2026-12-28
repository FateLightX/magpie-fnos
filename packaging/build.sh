#!/bin/bash
# 构建 magpie 的 fnOS 原生壳包：只带启动脚本和控制面板，magpie 二进制在启动时自动下载最新上游版本。
# 用法：bash packaging/build.sh
#   PKG_VERSION     应用包版本（默认读取 packaging/VERSION）
set -euo pipefail

APP_NAME=magpie
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SRC="${ROOT}/packaging"
CACHE=${MAGPIE_CACHE:-${HOME}/.cache/magpie-fpk}
DIST="${ROOT}/dist"
FNPACK_VERSION=1.2.3
PKG_VERSION=${PKG_VERSION:-$(tr -d '[:space:]' < "${SRC}/VERSION")}
PKG_VERSION=${PKG_VERSION:-1.0.6}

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
    local platform=$2 outdir=$3
    local work="${CACHE}/build-${outdir}"
    rm -rf "${work}"
    mkdir -p "${work}"
    cp -R "${SRC}/." "${work}/"
    mkdir -p "${work}/app/panel"
    cp "${ROOT}/panel/app/server.py" "${work}/app/panel/server.py"
    cp "${ROOT}/panel/app/web_proxy.py" "${work}/app/panel/web_proxy.py"
    cp -R "${ROOT}/panel/app/www" "${work}/app/panel/www"
    find "${work}/app/panel" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "${work}/app/panel" -name '*.pyc' -delete 2>/dev/null || true
    chmod +x "${work}/app/panel/server.py" "${work}/app/panel/web_proxy.py" "${work}"/cmd/*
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
