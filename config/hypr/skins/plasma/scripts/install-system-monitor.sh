#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Build the original KDE application and its narrowly scoped BWM model adapter.
set -euo pipefail
if [[ ${1:-} != "" && ${1:-} != "--integration-only" ]]; then
    echo "Uso: $0 [--integration-only]" >&2
    exit 2
fi
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
bwm_repo="$(cd -- "$script_dir/../../../../.." && pwd)"
bwm_version=6.7.5
bwm_source="$bwm_repo/build/plasma-systemmonitor-upstream"
bwm_build="$bwm_repo/build/plasma-systemmonitor"
bwm_prefix="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/plasma-systemmonitor"
mkdir -p "$bwm_source"
bwm_archive="$bwm_source/plasma-systemmonitor-$bwm_version.tar.xz"
curl -fL --retry 2 -o "$bwm_archive" "https://download.kde.org/stable/plasma/$bwm_version/plasma-systemmonitor-$bwm_version.tar.xz"
printf '%s  %s\n' 5708e8f0e1833e0829144a14aba1f177262661cc57b20c4a5a34bfd6973d1f1b "$bwm_archive" | sha256sum -c -
tar -xf "$bwm_archive" -C "$bwm_source"
if [[ ${1:-} != "--integration-only" ]]; then
cmake -S "$bwm_source/plasma-systemmonitor-$bwm_version" -B "$bwm_build" \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX="$bwm_prefix" \
    -DKDE_INSTALL_USE_QT_SYS_PATHS=OFF -DKDE_INSTALL_LIBDIR=lib \
    -DKDE_INSTALL_QMLDIR=lib/qt6/qml -DKDE_INSTALL_PLUGINDIR=lib/qt6/plugins \
    -DKDE_INSTALL_LOCALEDIR=share/locale
cmake --build "$bwm_build" -j"${BWM_BUILD_JOBS:-8}"
cmake --install "$bwm_build"
# Keep the exact corresponding source and upstream license texts with the binary.
cp "$bwm_archive" "$bwm_prefix/"
cp -r "$bwm_source/plasma-systemmonitor-$bwm_version/LICENSES" "$bwm_prefix/"
fi
bwm_integration="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/system-monitor-integration"
cmake -S "$bwm_repo/src/bwm-system-monitor" -B "$bwm_repo/build/bwm-system-monitor" \
    -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_TESTING=OFF
cmake --build "$bwm_repo/build/bwm-system-monitor" -j"${BWM_BUILD_JOBS:-8}"
python3 "$bwm_repo/src/bwm-system-monitor/prepare.py" \
    --upstream "$bwm_source/plasma-systemmonitor-$bwm_version" \
    --build-dir "$bwm_repo/build/bwm-system-monitor" --prefix "$bwm_integration"
python3 "$script_dir/system-monitor.py" sync
