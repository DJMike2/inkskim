#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Exercise the bundled C decoder and C++ worker with the same checks as CI.
set -euo pipefail
cd "$(dirname "$0")/.."
build=${1:-build/sanitize}
flags="-O1 -g0 -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie"
cmake -S . -B "$build" -DCMAKE_BUILD_TYPE=Debug \
    -DCMAKE_C_FLAGS_DEBUG="$flags" -DCMAKE_CXX_FLAGS_DEBUG="$flags" \
    -DCMAKE_EXE_LINKER_FLAGS="-no-pie -fsanitize=address,undefined" \
    -DINKSKIM_BUNDLED_POPPLER=ON -DINKSKIM_ALLOCATOR=OFF \
    -DINKSKIM_LTO=OFF -DINKSKIM_TEST_TOOLS=ON
cmake --build "$build"

export ASAN_OPTIONS=detect_leaks=0:halt_on_error=1
export UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1
worker="$build/native/pdftotext-batch"
python3 benchmarks/packed_cases.py "$worker"
INKSKIM_DISABLE_MMAP=1 python3 benchmarks/packed_cases.py "$worker"
python3 benchmarks/recovery_cases.py --seeds 8 "$worker"

"$build/inkskim-file-check"
"$build/inkskim-lexer-reference" > "$build/reference.tokens"
"$build/inkskim-lexer-check" > "$build/bundled.tokens"
cmp "$build/reference.tokens" "$build/bundled.tokens"
python3 benchmarks/decoder_cases.py "$build/inkskim-flate-check"
