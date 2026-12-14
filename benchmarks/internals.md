# Inside the PDF reader

[Measurements](#what-was-measured) · [Instruction costs](#where-the-instructions-went) · [Lexer](#inside-popplers-lexer) · [Decompression](#decompression-replay) · [Reproduce](#repeating-the-measurements)

These experiments predate the bundled engine. See the [current validation
report](bundled.md) for the subsequent comparison.

December 12, 2026 · One worker · 97 PDFs · 119,839,954 bytes

**The native batch fell from 1.0034 s to 0.8427 s with the installed
libraries.** A private build with a newer decoder and a Poppler lexer
patch took 0.7642 s. All five configurations produced the same preview
bytes as the installed reference for all 97 files in every timed run.
Eight files retained the drawing-only status. No fallback, additional
workers, persistent text cache, OCR, model call or rename was involved.

## What was measured

The native helper consumes one NUL-separated path list, in sorted order. The
timer includes one process startup, pipe transfer, all 97 previews, output
collection and process exit. It excludes finding files, generating the reference
and comparing bytes.

The reference is the first 36,000 bytes from `pdftotext -f 1 -l 3 -nopgbrk FILE
-`. The worker always runs with the same page and byte limits. These timings
cannot be substituted for the entire organizer's reading phase or the separate
Python benchmark.

This is one private collection of PDFs on Ubuntu 24.04 x86-64, Intel Core
i7-14700HX, logical CPU 8, GCC 13, Python 3.12. System Poppler was
24.02.0-1ubuntu9.11 and libdeflate was 1.19-1build1.1. No clock changes or OS
cache flushes were made.

Each series contains five rotations of the worker order and each rotation's
reverse. Two series give 20 native batches per variant, 100 batches and 9,700
checked previews. The combined column is the median of the 20 raw times.
Reduction is `100 × (1 − variant / release)`.

| Worker and linked libraries | First 10 median | Second 10 median | All 20 median | Less time |
| --- | ---: | ---: | ---: | ---: |
| 0.1.0 release, system | 1.0043 s | 1.0034 s | 1.003369 s | — |
| Development worker, system | 0.8964 s | 0.8345 s | 0.842665 s | 16.02% |
| Development worker, system Poppler, libdeflate 1.27 | 0.8440 s | 0.7943 s | 0.794336 s | 20.83% |
| Same worker, locally rebuilt Poppler, libdeflate 1.27 | 0.7779 s | 0.8701 s | 0.812452 s | 19.03% |
| Same local rebuild with lexer patch, libdeflate 1.27 | 0.7058 s | 0.8159 s | 0.764181 s | 23.84% |

The last four rows use the same executable. The last two isolate the lexer
patch, a 5.94% reduction for these medians. Local build flags differ from
Ubuntu's, so comparing the last row directly to system Poppler also captures
build differences.

The decoder-only change reduced the system worker median by 5.74%. Individual
runs varied substantially. The order of middle variants changed between series.
Treat small differences as workload-specific estimates.

[First series](data/internals-batch1-20261212.json) and [second
series](data/internals-batch2-20261212.json) preserve all runs.

A second approach kept one process per variant alive and issued one request at a
time, rotating the first worker by file and round. Each response was checked
against its reference byte digest and release status.

Summing the 97 per-file medians over ten passes gave 0.8156 s for 0.1.0, 0.6995
s for the system-library candidate and 0.6408 s for the private combination.
These sums exclude most startup and shutdown work and must be compared within
their own series.

## Where the instructions went

Callgrind 3.22 counted user-space instructions and calls in a separate run per
worker. The counts include dynamic libraries. They exclude the kernel and
Python. They are simulated instruction counts, distinct from cycles, wall time
or hardware counter samples.

The host blocked hardware performance counters. Separate strace runs counted
`pread64` calls.

| Event | Release | Development, system | Private combination |
| --- | ---: | ---: | ---: |
| Instructions | 5,734,319,393 | 4,543,940,660 | 4,118,774,874 |
| Call events | 122,682,913 | 111,967,936 | 122,038,843 |
| Positioned reads | 40,386 | 27,400 | 27,402 |
| Lexer getObj calls | 2,086,239 | 1,923,651 | 1,923,651 |
| Lexer getChar calls | 17,825,805 | 16,238,181 | 3,172,792 |
| Lexer lookChar calls | 7,264,034 | 6,551,516 | 924 |
| XRef fetch calls, integer overload | 24,925 | 20,143 | 20,143 |
| libdeflate zlib calls | 1,532 | 2,508 | 2,508 |

The system-library candidate saved 1,190,378,733 instructions (20.76%),
10,714,977 call events (8.73%) and 12,986 positioned reads (32.16%). The private
combination saved 28.17% of release instructions. Inlining, symbol visibility
and build flags affect call counts.

A smaller number of calls to a named function does not by itself mean that its
work vanished.

| Inclusive instructions at the named symbol | Release | Development, system | Private combination |
| --- | ---: | ---: | ---: |
| XRef::fetch(int, …) | 2,384,306,731 | 1,748,172,156 | 1,487,647,372 |
| Lexer::getObj(int) | 1,438,673,141 | 1,312,379,684 | 866,529,618 |
| Gfx::opXObject | 557,523,214 | 114,766,551 | 105,541,323 |
| GfxFont::readToUnicodeCMap | 338,287,152 | 130,265,039 | 130,796,645 |
| libdeflate_zlib_decompress_ex | 944,708,078 | 975,096,801 | 992,239,244 |

Inclusive counts include callees and overlap. Never add the rows. The table uses
the exact symbols in [the counters](data/internals-profiles-20261212.csv),
excluding separately named recursive contexts. Total calls include all contexts.

The release lexer's share was 25.09%, with 15.64% inside `getChar`. The fast
decoder's share was 16.47%. On the updated worker those shares are 28.88% and
21.46% for lexer and decoder respectively. More streams took the fast decoder,
even as total instructions fell.

### Evidence for the development changes

1. **Resolve a repeated image once.** An instrumented release recorded
   16,385 unbounded substream requests at 5,460 distinct document/offset
   pairs. These 10,925 repeated offsets include requests
   where Poppler reads only the stream dictionary. Among 10,669 limited streams there were
   4,845 image requests. Five pages had one image drawn 550, 296, 1,446,
   1,050 and 1,445 times. In Poppler, `Gfx::opXObject` resolves the
   resource through `XRef::fetch` before asking whether pixels are needed.
   The ordinary uncompressed-object branch builds a parser each time.
   Keeping the resolved image in a page-local dictionary cut the cost of
   the 4,883 top-level XObject calls by 79.42%. The count of calls stayed
   fixed. Form XObjects can carry text and retain indirect references.
2. **Accelerate small simple Flate streams.** Many `ToUnicode` resources
   lack a type and are below the earlier 1 KiB threshold. The worker now
   considers fonts and object streams from 32 bytes and small untyped
   resources during interpretation, with a separate 64 KiB expansion
   limit for the latter. It requires exact lengths and full consumption
   and leaves unsupported streams to Poppler. The cost of the 2,257
   top-level Unicode-map calls fell 61.49%. The new decoder call total
   breaks down into 789 pages or ink appearances, 103 object streams,
   1,125 fonts and 491 small untyped streams. No assumption that all 491
   are character maps is needed.
3. **Check drawing and stroke bytes in blocks.** Source-level profiling
   in an intermediate build attributed 214.6 million instructions to the
   drawing byte loop, 126.6 million to the allowed-byte lookup and 258.6
   million self instructions to ink compaction. The new ASCII table
   handles 32 bytes at once on AVX2, detecting the first disallowed byte.
   The portable path uses the same allowed alphabets. Bracket nesting,
   graphics states and Poppler's interpretation of text remain in place.
   [The scan test](../tests/scan.cpp) checks every byte at every position
   across twelve sizes including empty, tail and unaligned inputs.

See [the engine notes](../docs/engine.md) for memory limits and eligibility. The
index holds 128 entries in a single document. It shares no data across
documents.

Keeping all objects in the cross-reference table would also interact with
Poppler's modified-document and repair behavior. We did not adopt that approach.

## Inside Poppler's lexer

The regular `Lexer::getObj(int)` loop frequently peeks at the next byte, then
consumes it. Poppler already caches the byte. In this build each step still goes
through separate function calls.

The [optional source patch](patches/poppler-24.02.0-lookahead.patch) puts the
common peek and cached-consume operations in the loop. It uses the same cache
sentinel and virtual stream read, leaves EOF uncached and delegates uncached
consumption to the original method.

That method still closes exhausted streams and advances across stream arrays.

In the first matched rebuild experiment the reader was the intermediate
`together` variant, with libdeflate 1.19. The only source difference between
libraries was the patch. The sum of six-pass per-file medians went from 0.438231
to 0.405558 seconds (7.46% less).

Total instructions fell from 5,069,469,282 to 4,674,087,827, a reduction of
395,381,455 (7.80%). Calls went from 160,874,859 to 121,749,769. Both made
1,918,566 top-level lexer calls. Inclusive instructions in that exact entry fell
from 1,260,213,951 to 864,832,415 (31.37%).

The final worker with libdeflate 1.27 has its own comparison above.

[The lexer test](lexer_check.cpp) splits five synthetic content sequences
at every possible boundary, including empty streams. It compares token
types, printed values, stream positions and lookahead state. The two logs
matched on 6,362 records. The patched build also passed the full fixture
suite and the 97-file comparisons.

The normal build skips this experimental patch. A private Poppler build
requires tracking upstream fixes and retesting future updates.

## Decompression replay

The 0.1.0 diagnostic recorded the document index, kind, start, compressed
length, output length, input CRC32 and elapsed nanoseconds around successful
`libdeflate_zlib_decompress_ex` calls. The decoder accounted for 310.499 ms of
1,697.038 ms in that instrumented run.

Logging changed the timing. [Recorded input
totals](data/internals-decodes-20261212.csv) cover only the fast decoder. The
release also used Poppler's own filter chain.

For the isolated replay the same 1,532 compressed ranges were read once,
checked against their input CRCs, and held in memory. Two decoder contexts
were allocated, one from the system library and one from
[libdeflate 1.27](https://github.com/ebiggers/libdeflate/releases/tag/v1.27).

Every stream had to consume the full input and return the original size
with byte-identical output in two 2 MiB buffers. The C++ harness timed
one pass over each class with a steady clock, alternating decoder order
by class and round.

These are medians of 12 passes. The total is the median of round sums.
It can differ from the sum of the class medians.

| Class | Streams | Compressed bytes | Expanded bytes | 1.19 | 1.27 | Less time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Page or ink appearance | 789 | 17,039,440 | 49,098,319 | 136.291 ms | 121.944 ms | 10.53% |
| Object stream | 79 | 4,364,319 | 15,391,102 | 46.029 ms | 32.509 ms | 29.37% |
| Font | 664 | 8,464,539 | 12,283,630 | 51.800 ms | 53.213 ms | −2.73% |
| All | 1,532 | 29,868,298 | 76,773,051 | 233.952 ms | 206.349 ms | 11.80% |

[All replay times](data/internals-replay-20261212.csv) use phase 0 for
pages and appearances, 1 for objects and 2 for fonts. Clock variability
and different code generation matter. The newer library took less time
on this replay even though its Callgrind instruction count grew.

The [upstream notes](https://github.com/ebiggers/libdeflate/blob/v1.27/NEWS.md)
describe optimizations for 1.27 on other hardware. The table above uses
only local data.

The release had 1,361 distinct compressed length/CRC pairs across files. Within
documents, all 789 page/appearance and 664 font pairs were distinct. Only six of
the 79 object stream calls had a repeated pair. CRCs can collide.

These are diagnostic counts and were never used as cache keys. There was little
evidence for adding more within-document decode caching. A shared cache would
retain document bytes across unrelated requests.

## Other experiments and reproduction

[Paired trials](data/internals-paired-20261212.csv) record the sum of
per-file medians in seconds and its breakdown. Groups contain three
handwriting-heavy PDFs, eight mixed graphics PDFs, eight drawing PDFs,
three other large PDFs and the remaining 75. The groups were selected
for this investigation. Compare variants only within each numbered trial.

| Trial | Variants and decision |
| --- | --- |
| 1 | `base` is the release. `images` resolved images in small XObject dictionaries. `tiny` lowered the threshold for fonts and object streams alone. `catalog` reused an additional catalog dictionary. `maps` added small untyped resources to `tiny`. `together` combined images, maps and catalog. Catalog reuse did not show a gain and was dropped. |
| 2 | `pstock` and `ppeek` isolate the Poppler patch with the intermediate worker. |
| 3 | `pair` combines images and maps. `scalar` adds the portable byte scanner, `simd` enables runtime AVX2, `latest` adds libdeflate 1.27 and `optimized` adds the patched local Poppler. |
| 4 | All variants restrict images to one entry and cap small untyped output. `all` uses 32 bytes for all three eligibility classes. `narrow` keeps the 1 KiB minimum for fonts and objects, `obj` keeps it only for fonts and `more` doubles the narrow variant's index to 256 slots. Positioned reads were 27,400, 27,521, 27,481 and 27,521 respectively. Differences in time were small. The 128-entry `all` configuration was retained. |
| 5 | Final worker comparison. `base`, `stock`, `newdef`, `rebuilt` and `tuned` follow the five rows of the full-batch table. |

### Repeating the measurements

Use a trusted local input directory. The original PDFs, extracted text,
per-document fingerprints, filenames and offsets are excluded.

The versioned raw profiles are available for [the
release](data/wheel-callgrind-20261212.out.gz), [the development
wheel](data/internals-stock-20261212.out.gz), [the private
combination](data/internals-tuned-20261212.out.gz) and
[before](data/internals-pstock-20261212.out.gz) and
[after](data/internals-ppeek-20261212.out.gz) the isolated lexer change.

Absolute checkout prefixes were removed. The strace summaries cover
[development](data/internals-stock-reads-20261212.txt) and
[private](data/internals-tuned-reads-20261212.txt) workers.

Rebuild the [historical snapshots](archive/README.md) to set `RELEASE` and
`CANDIDATE`. The 0.1.0 release is commit `5ad6e0f`. These tests need the
original dynamically linked workers. The default bundled build does not load a
replacement Poppler through `LD_LIBRARY_PATH`.

Set `PDFS` to a flat input directory and select an available logical CPU.

```sh
python3 benchmarks/verify.py
taskset -c 8 python3 benchmarks/compare_workers.py "$PDFS" \
  --worker "release=$RELEASE" --worker "candidate=$CANDIDATE"
```

The private build used the matching Ubuntu source package
`poppler_24.02.0-1ubuntu9.11` with its distribution patches applied. Use a
clean, disposable copy for this experiment. The following example assumes the
development dependencies are available.

Both Poppler builds use the same options. No system library replacement is
needed.

```sh
# POPPLER points to the disposable, unpacked Poppler source tree.
# DEFLATE points to the unpacked libdeflate v1.27 release.
mkdir -p build/rebuilt build/tuned build/newdef
cmake -S "$DEFLATE" -B build/deflate127 -DCMAKE_BUILD_TYPE=Release \
  -DLIBDEFLATE_BUILD_GZIP=OFF -DLIBDEFLATE_BUILD_STATIC_LIB=OFF
cmake --build build/deflate127
for dir in newdef rebuilt tuned; do
  cp -L build/deflate127/libdeflate.so.0 "build/$dir/"
done
cmake -S "$POPPLER" -B build/localpop -DCMAKE_BUILD_TYPE=Release \
  -DENABLE_BOOST=OFF -DENABLE_CPP=OFF -DENABLE_LIBCURL=OFF \
  -DENABLE_LIBTIFF=OFF -DENABLE_NSS3=OFF -DENABLE_GPGME=OFF \
  -DENABLE_GLIB=OFF -DENABLE_QT5=OFF -DENABLE_QT6=OFF \
  -DENABLE_UTILS=OFF -DBUILD_MANUAL_TESTS=OFF \
  -DCMAKE_DISABLE_FIND_PACKAGE_PNG=TRUE -DFONT_CONFIGURATION=fontconfig
cmake --build build/localpop --target poppler
cp -L build/localpop/libpoppler.so.134 build/rebuilt/
patch -d "$POPPLER" -p1 < benchmarks/patches/poppler-24.02.0-lookahead.patch
cmake --build build/localpop --target poppler
cp -L build/localpop/libpoppler.so.134 build/tuned/
c++ -std=c++17 -O2 -isystem /usr/include/poppler benchmarks/lexer_check.cpp \
  -lpoppler -o build/lexer-check
for dir in rebuilt tuned; do
  LD_LIBRARY_PATH="$PWD/build/$dir" build/lexer-check > "build/$dir.tokens"
done
cmp build/rebuilt.tokens build/tuned.tokens
taskset -c 8 python3 benchmarks/compare_workers.py "$PDFS" --cycles 2 \
  --worker "release=$RELEASE" --worker "candidate=$CANDIDATE" \
  --worker "deflate127=$CANDIDATE" --library-dir deflate127=build/newdef \
  --worker "rebuilt=$CANDIDATE" --library-dir rebuilt=build/rebuilt \
  --worker "tuned=$CANDIDATE" --library-dir tuned=build/tuned
```

The historical development worker was also built against zlib and checked with
native fallback disabled. Both versions and the patched Poppler configuration
passed all 21 tests.

A separate worker build with AddressSanitizer and UndefinedBehaviorSanitizer
processed all 97 inputs without a report. The system libraries did not have
sanitizer instrumentation.

A wheel built from the source distribution contained the same executable bytes
as the measured development wheel.

The worker and all dependent libraries must use compatible headers and
ABIs. Use the directory overrides only with trusted libraries built for
this experiment. The full comparison checks text and status after every
batch. A reference failure, rejected input or mismatch stops the run.
