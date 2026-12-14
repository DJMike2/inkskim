# Historical worker sources

The verifier hashes these snapshots against the manifests recorded with
their original benchmarks. Edit the [active sources](../../native/) for
new development. Keep both snapshots byte-for-byte intact.

The original worker headers predate the correction to the package
metadata. For the GPL version choice covering Xpdf and the retained
MIT notices, see [licenses and attribution](../../NOTICE.md).

| Snapshot | Corresponding measurements | Fingerprints |
| --- | --- | --- |
| [0.1.0](0.1.0/native/) | [Standalone release](../README.md#inkskim-010-through-python) | [Four files](../data/native-0.1.0-sha256.txt) |
| [development](development/native/) | [System-library candidate](../internals.md) | [Five files](../data/native-sha256.txt) |

The snapshots contain the worker and headers only. Both use the installed
Poppler 24.02.0 private API. From the InkSkim root on Ubuntu 24.04 with
`libpoppler-private-dev` and `libdeflate-dev` installed, run

```sh
mkdir -p build/archive
for version in 0.1.0 development; do
  c++ -std=c++17 -O3 -DNDEBUG -DHAVE_LIBDEFLATE -isystem /usr/include/poppler \
    "benchmarks/archive/$version/native/pdftotext-batch.cpp" \
    -lpoppler -ldeflate -o "build/archive/$version"
done
RELEASE="$PWD/build/archive/0.1.0"
CANDIDATE="$PWD/build/archive/development"
```

These commands rebuild the source configurations. Compiler and library
differences can change executable fingerprints and performance. The private
library comparison uses the development executable with different shared
libraries selected for each run. See [the experiments](../internals.md#repeating-the-measurements).

## Experimental patches

The [patch directory](../patches/) records earlier trials. No normal
build applies these files. Use a disposable copy of the indicated source
tree and check each patch with `patch --dry-run -p1` before experimenting.

| Patch | Source and purpose |
| --- | --- |
| [Early objects](../patches/early-objects.patch) | The development snapshot’s `native/flate.h`. Try object decoding during document setup. |
| [Lexer lookahead](../patches/poppler-24.02.0-lookahead.patch) | Ubuntu Poppler `Lexer.cc`. Inline the common peek and consume sequence. |
| [Object index](../patches/poppler-24.02.0-object-index.patch) | Ubuntu Poppler `XRef.cc`. Index members of bounded memory streams. |
| [Font lookup](../patches/poppler-24.02.0-font-lookup.patch) | Ubuntu Poppler `GfxFont.h` and `GfxFont.cc`. Defer font construction until lookup. |
| [Plain-text color](../patches/poppler-24.02.0-plain-text-color.patch) | Ubuntu Poppler `GfxState.cc`. Skip display transforms in the text-only experiment. |
| [Trivial values](../patches/poppler-24.02.0-trivial-values.patch) | Ubuntu Poppler `Object.h`. Avoid cleanup calls for values without owned storage. |

The Poppler patches target the distribution-patched Ubuntu source
`24.02.0-1ubuntu9.11`. The bundled engine already implements its own
versions of several changes. Applying these patches to it can conflict
with the current decoder, font cache or object-stream logic.
