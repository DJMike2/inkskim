#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Unpack development files in this checkout, using the installed Ubuntu runtimes.
set -euo pipefail
cd "$(dirname "$0")/.."
arch=$(dpkg --print-architecture)
# An installed runtime package, then its development packages. The first
# two rows serve a build against the installed Poppler. The others are
# what the engine in native/poppler links to.
packages=()
while read -r runtime development; do
    installed=$(dpkg-query -W -f='${Version}' "$runtime:$arch")
    for package in $development; do
        packages+=("$package=$installed")
    done
done <<'LIST'
libpoppler134 libpoppler-private-dev libpoppler-dev
libdeflate0 libdeflate-dev
libjpeg-turbo8 libjpeg-turbo8-dev
libopenjp2-7 libopenjp2-7-dev
liblcms2-2 liblcms2-dev
libfontconfig1 libfontconfig-dev
libfreetype6 libfreetype-dev
zlib1g zlib1g-dev
LIST
mkdir -p .deps
tmp=$(mktemp -d "$PWD/.deps/download.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
(
    cd "$tmp"
    apt-get download "${packages[@]}"
    for package in ./*.deb; do
        dpkg-deb -x "$package" ..
    done
)
for name in poppler deflate jpeg openjp2 lcms2 fontconfig freetype z; do
    for link in .deps/usr/lib/*/lib"$name".so; do
        [ -L "$link" ] || continue
        target="/${link#.deps/}"
        runtime="$(dirname "$target")/$(basename "$(readlink "$link")")"
        test -r "$runtime"
        ln -sfn "$runtime" "$link"
    done
done
printf 'Local headers and library links are ready in %s/.deps/usr\n' "$PWD"
