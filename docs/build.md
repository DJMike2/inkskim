# Build, test and release

[Dependencies](#supported-configuration) · [Python](#python-package) · [C++](#c-alone) · [Sanitizers](#sanitizer-build) · [Release](#release-checks)

Installing InkSkim? Start with the [quickstart](index.md). This guide is
for building from source and contributing to the project.

## Supported configuration

InkSkim requires Python 3.10 or newer. The
[wheel workflow](https://github.com/DJMike2/inkskim/blob/main/.github/workflows/wheels.yml) builds a separate native
executable for each platform. Each wheel works across Python versions
because the client speaks PDF1 over pipes and uses no CPython extension.

| Target | Architectures | Compiler for source builds |
| --- | --- | --- |
| Windows | x64 and ARM64 | Visual Studio Build Tools with Desktop development with C++ and a Windows SDK |
| macOS 11+ | Intel and Apple silicon | Apple Clang from Xcode Command Line Tools |
| Linux with glibc 2.28+ | x86-64 and AArch64 | GCC or Clang with C11 and C++17 support |

Wheels include the Poppler 24.02.0 subset and libdeflate 1.27.
The portable configuration uses Poppler’s JPEG and JPEG 2000 decoders.
It omits color management, system font discovery through fontconfig,
embedding new form fonts and zlib output compression. Extraction still
reads embedded fonts. CMake compiles four CID-to-Unicode tables from
`native/poppler-data` into the executable. Some PDFs still need
[external character maps](troubleshooting.md#missing-or-incorrect-characters).

A source build requires a C and C++ compiler. The Python build frontend
provides CMake 3.21+ and a build tool when needed. For a standalone C++
build, install CMake separately.

### Optional Linux builds

Set `-DINKSKIM_PORTABLE=OFF` to use the previous bundled configuration
with installed libjpeg, OpenJPEG, lcms2, fontconfig, FreeType and zlib.

With `-DINKSKIM_BUNDLED_POPPLER=OFF` it is built against the installed Poppler
24.02.0 (`libpoppler.so.134`) and its private headers instead, with libdeflate
1.19 or zlib for the bounded streams. Other Poppler versions can change
signatures or behavior. Rerun the parity suite before using one.

Start in the repository root. Set `export CMAKE_BUILD_PARALLEL_LEVEL=2` to limit
concurrent build jobs in pip and CMake. GCC can still launch additional
processes during link-time optimization.

On thermally limited machines, restrict the build to two available cores with
`taskset`, or disable LTO with `-DINKSKIM_LTO=OFF`.

For **all** optional builds and reference tests on Ubuntu 24.04, run

```sh
sudo apt-get install build-essential cmake python3-venv poppler-utils \
  libjpeg-dev libopenjp2-7-dev liblcms2-dev libfontconfig-dev libfreetype-dev zlib1g-dev \
  libpoppler-private-dev libdeflate-dev
```

For the default build on Ubuntu, `build-essential` and `python3-venv` suffice.
`libpoppler-private-dev` supplies headers for the system build and the lexer
reference test. The installed libdeflate decoder needs `libdeflate-dev`.
The bundled decoder uses its own headers.

| CMake option | Default | Effect |
| --- | --- | --- |
| `INKSKIM_BUNDLED_POPPLER` | `ON` | Build the engine from `native/poppler` and `native/deflate`. `OFF` links to the installed Poppler. |
| `INKSKIM_PORTABLE` | `ON` | Use built-in codecs in the bundled engine. `OFF` needs the external development libraries listed above. |
| `INKSKIM_LTO` | `ON` | Optimize the worker and the bundled engine as one program. |
| `INKSKIM_ALLOCATOR` | `ON` | Serve small allocations from `native/alloc.cpp`. Used with glibc 2.32 or newer on x86-64 and AArch64, and never under AddressSanitizer. |
| `USE_LIBDEFLATE` | `ON` | Use libdeflate for bounded streams with system Poppler. `OFF` selects zlib in that build. |
| `INKSKIM_TEST_TOOLS` | `OFF` | Build file, lexer and decoder checks with the bundled engine. Requires installed Poppler private headers for the reference lexer. |

The manylinux builds target glibc 2.28 and use the system allocator,
as do Windows and macOS. A local build on a supported glibc 2.32+ host
can use the custom allocator.

When enabled, the allocator replaces allocation functions across the native executable and the
libraries loaded in its process. Python runs in a separate process. To isolate
both the engine and allocator, pass both `-DINKSKIM_BUNDLED_POPPLER=OFF` and
`-DINKSKIM_ALLOCATOR=OFF`.

The allocator test compiles a separate executable with the replacements enabled
and checks alignment, overflow, reuse and live data during trimming.

### Local headers without a system install

On Ubuntu 24.04 with the compiler, CMake, `libpoppler134`, `libdeflate0`
and `poppler-utils` already installed, you can instead run

```sh
./tools/local_headers.sh
```

The script downloads the development packages matching the installed runtime
versions using APT. It unpacks them in the ignored `.deps/usr` and links to the
installed libraries. No system configuration is changed. The configured APT
repositories must offer those exact versions.

The root CMake project automatically checks this location. For builds from a
separate source archive, also export the prefix as shown below.

## Python package

From the repository root, create a virtual environment and activate it
with `. .venv/bin/activate` on Linux or macOS, or
`.venv\Scripts\Activate.ps1` in Windows PowerShell.

```sh
python -m venv .venv
# Activate the environment here.
python -m pip install .
python -m unittest discover -s tests -p test_portable.py -v
inkskim tests/fixtures/plain.pdf
```

The portable tests exercise the installed worker with no external PDF
tools. On Linux, run `python -m unittest discover -s tests -v` for the
full suite and `python benchmarks/verify.py` for the recorded measurements.

There are no Python runtime dependencies. The worker lives under
`inkskim/bin`. The optional fallback looks up `pdftotext` on PATH.
On Ubuntu, `poppler-utils` supplies that command for fallback, reference
tests and benchmark comparisons.

To test the system builds in the active virtual environment, run

```sh
python -m pip install --force-reinstall --no-cache-dir -Ccmake.define.INKSKIM_BUNDLED_POPPLER=OFF .
python -m unittest discover -s tests
python -m pip install --force-reinstall --no-cache-dir -Ccmake.define.INKSKIM_BUNDLED_POPPLER=OFF \
  -Ccmake.define.USE_LIBDEFLATE=OFF .
python -m unittest discover -s tests
# Restore the default bundled worker.
python -m pip install --force-reinstall --no-cache-dir .
```

### Regenerate the test PDFs

The twelve PDFs in `tests/fixtures` ship with the tests. To generate a
fresh set in a new directory, use a separate environment with pypdf.

```sh
python3 -m venv .venv-fixtures
.venv-fixtures/bin/python -m pip install 'pypdf[crypto]==7.3.1'
.venv-fixtures/bin/python tests/fixtures_pdf.py build/new-fixtures
```

The generator refuses to overwrite a directory. Encryption uses random
values, so compare behavior when reviewing regenerated files. These PDFs
cover the page limit, Unicode, empty and malformed input, and four
encryption variants with and without an opening password.

## C++ alone

```sh
cmake -S . -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native
cmake --install build/native --prefix "$PWD/build/standalone"
printf '%s\0' "$PWD/tests/fixtures/plain.pdf" | build/standalone/bin/pdftotext-batch
```

The executable reads the [binary protocol](protocol.md). It does
not take PDF names as command-line arguments. Use a fresh build directory for
each set of options. The CMake status messages identify the selected engine and
decoder.

With a Visual Studio generator, add `--config Release` to both the build
and install commands. The Windows executable is `pdftotext-batch.exe`.
The pipe example above uses a Unix shell. Inspect dynamic dependencies
with `ldd` on Linux, `otool -L` on macOS or `dumpbin /dependents` on Windows.

## Sanitizer build

Run the [CI sanitizer script](https://github.com/DJMike2/inkskim/blob/main/tools/test_sanitized.sh) from the root.
The optional argument sets the build directory. The script uses the
installed Poppler lexer as a reference, so install its private headers
or use the local header setup first.

```sh
./tools/test_sanitized.sh build/sanitize
```

This instruments both C and C++ with AddressSanitizer and
UndefinedBehaviorSanitizer. It disables the custom allocator, LTO and leak
checks. System libraries stay uninstrumented.

The vptr check is disabled for `GfxFont.cc` because an unused branch refers to
the PostScript writer omitted from the bundled engine.

The script tests packed catalogs with and without mapping, runs 96 generated
recovery cases, truncates a temporary file in positioned-read mode,
compares lexer logs and checks six decoder configurations. To expand the
recovery run to 1,800 generated cases, run

```sh
ASAN_OPTIONS=detect_leaks=0:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 \
  python3 benchmarks/recovery_cases.py --diagnostics build/sanitize/native/pdftotext-batch
```

Omit `--diagnostics` to check the original wire format. The flag counts
warnings on recovered previews while still checking every returned byte
and rejection against the reference.

The decoder test uses a recorded digest from the Ubuntu Poppler source build.

To compare a fresh reference, pass `--reference PATH` to
`benchmarks/decoder_cases.py` with a helper compiled from
`benchmarks/flate_check.cpp` against that static Poppler library without
`INKSKIM_FAST`. The helper reads generated little-endian stream lengths.

The wheel excludes all test executables.

## Preview the documentation

From the repository root, run these commands in a virtual environment.

```sh
python -m pip install mkdocs==1.6.1 mkdocs-material==9.8.2
python -m mkdocs serve
```

Open the local address printed by MkDocs. Run `python -m mkdocs build`
to check links and build the static site. Changes to the guides on
`main` deploy to GitHub Pages independently of package releases.

## Release checks

Read the [redistribution notes](https://github.com/DJMike2/inkskim/blob/main/NOTICE.md#redistributing-a-build). Keep
the source archive and wheel together. Verify the GPL choice and MIT
notices in the wheel metadata before publication.

Use a clean checkout and an empty output directory. Check that the version
in `pyproject.toml`, the changelog and the release notes agree. For a local
header setup export `CMAKE_PREFIX_PATH` before the build. The build frontend
creates a source distribution and builds its wheel from that archive.

```sh
python -m pip install build twine
if [ -d .deps/usr ]; then export CMAKE_PREFIX_PATH="$PWD/.deps/usr"; fi
mkdir -p dist
out=$(mktemp -d "$PWD/dist/check.XXXXXXXX")
python -m build --outdir "$out"
python -m twine check --strict "$out"/*.tar.gz "$out"/*.whl
python tools/check_dist.py "$out" > "$out/SHA256SUMS"
(cd "$out" && sha256sum -c SHA256SUMS)
python3 -m venv .venv-check
.venv-check/bin/python -m pip install --force-reinstall --no-deps "$out"/*.whl
.venv-check/bin/python -m unittest discover -s tests
.venv-check/bin/python benchmarks/verify.py
```

The checker compares the source archive with the checkout and verifies
the wheel's Python files, executable bit, license expression and notices.
It rejects extra files, including attachments in the metadata directory.
Keep scratch files under the ignored `.local/` directory.

### Publish to PyPI

Push a tag matching the version in `pyproject.toml`, such as `v0.1.0`.
The [release workflow](https://github.com/DJMike2/inkskim/blob/main/.github/workflows/publish.yml) calls the
[wheel workflow](https://github.com/DJMike2/inkskim/blob/main/.github/workflows/wheels.yml) for that tag. Each runner
installs and tests its wheel. Linux builds run in manylinux containers
and use auditwheel.

Before upload, the workflow checks the tag, all six wheels and the source
archive with `tools/check_dist.py` and `twine check --strict`. Only the final
job uses the `pypi` environment and PyPI trusted publishing. Branch builds
and pull requests do not publish.

The [Linux suite](https://github.com/DJMike2/inkskim/blob/main/.github/workflows/ci.yml) covers the default,
allocator-off, external codec and both system Poppler configurations.

In addition to the [twelve fixtures](#regenerate-the-test-pdfs), tests
generate fonts in compressed object streams, nested drawings,
inline images, ink appearances and oversized text or drawing streams in
temporary files.
