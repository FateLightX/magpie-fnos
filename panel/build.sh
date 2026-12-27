#!/bin/bash
# 构建 magpie 面板伴生 fpk，不修改原 packaging/ 目录。
# 用法：bash panel/build.sh
set -euo pipefail

APP_NAME=magpie-dashboard
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="${ROOT}/panel"
DIST="${ROOT}/dist/fnos-all"
CACHE="${FNPACK_CACHE:-${HOME}/.cache/magpie-fpk}"
FNPACK_VERSION=1.2.3
PKG_VERSION="${PKG_VERSION:-$(tr -d '[:space:]' < "${SRC}/VERSION")}"

mkdir -p "${CACHE}" "${DIST}"

download() {
    local url=$1 out=$2
    if [ -s "${out}" ]; then
        return 0
    fi
    echo "下载: ${url}"
    curl -fL --retry 5 --retry-delay 3 -o "${out}.part" "${url}"
    local expected actual
    expected=$(curl -sIL "${url}" | tr -d '\r' | awk 'tolower($1)=="content-length:"{n=$2} END{print n}')
    actual=$(stat -c %s "${out}.part")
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

WORK="${DIST}/.build-panel"
rm -rf "${WORK}"
mkdir -p "${WORK}"
cp -R "${SRC}/app" "${SRC}/cmd" "${SRC}/config" "${WORK}/"
cp "${SRC}/manifest" "${SRC}/ICON.PNG" "${SRC}/ICON_256.PNG" "${WORK}/"
find "${WORK}" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "${WORK}" -name '*.pyc' -delete 2>/dev/null || true
chmod +x "${WORK}"/cmd/* "${WORK}/app/server.py"
sed -i -E "s/^version[[:space:]]*=.*/version               = ${PKG_VERSION}/" "${WORK}/manifest"

( cd "${WORK}" && "${FNPACK}" build )

OUT="${DIST}/${APP_NAME}-${PKG_VERSION}-fnos-all.fpk"
if [ ! -f "${WORK}/${APP_NAME}.fpk" ]; then
    echo "fnpack 未生成 ${APP_NAME}.fpk" >&2
    exit 1
fi
mv -f "${WORK}/${APP_NAME}.fpk" "${OUT}"
rm -rf "${WORK}"

if command -v sha256sum >/dev/null 2>&1; then
    ( cd "${DIST}" && sha256sum "$(basename "${OUT}")" > SHA256SUMS )
else
    ( cd "${DIST}" && shasum -a 256 "$(basename "${OUT}")" > SHA256SUMS )
fi

echo "输出: ${OUT}"
