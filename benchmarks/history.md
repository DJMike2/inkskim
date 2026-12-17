# File preparation in the original application

**275 files · 97 PDFs · 30 timed reads · 193 cache hits per repeat**

December 12, 2026 · Ubuntu 24.04 · Poppler 24.02.0

[All timings in run order](data/preparation-20261212.csv) · [Reader design](../docs/discovery.md) · [Published wheel](README.md#published-010-wheel)

## What the timer covered

The application’s Python binding timed C++ preparation, including the media
callback. Each run used a fresh application cache, then repeated the same
work with that cache. The OS file cache stayed enabled.

- Included all eligible loose files, with the same inventory and settings.
- Excluded inventory creation, duplicate checking, AI and file moves.
- Kept all observations. CPU frequency varied between sessions and
  sometimes fell to about 400 MHz. Compare versions within one series.

## Three iterations

| Series | Earlier reader | New reader | Time saved | Summary |
| --- | ---: | ---: | ---: | --- |
| 1 · batch process | 26.6320 s | 12.0065 s | **54.92%** | Mean of two runs each |
| 2 · stream decoding | 2.85125 s | 2.29075 s | **19.66%** | Median of six runs each |
| 3 · resources and drawings | 2.2961 s | 1.2264 s | **46.59%** | Median of six runs each |

All 275 prepared rows agreed with the per-file reference, including text,
facts, scan classification and order. Each reader used one PDF worker.
No files were moved.

### Cache behavior

| Series | Reader | Fresh cache (s) | Reused cache (s) |
| --- | --- | ---: | ---: |
| 1 | Per-file process | 26.6320 | 0.4860 |
| 1 | First batch | 12.0065 | 0.4535 |
| 2 | Per-file process | 6.6253 | 0.09445 |
| 2 | First batch | 2.85125 | 0.0923 |
| 2 | Second batch | 2.29075 | 0.0964 |
| 3 | Second batch | 2.2961 | 0.11375 |
| 3 | Third batch | 1.2264 | 0.1050 |

Series 2 included two extra runs of the original process. The second
batch reader saved **65.42%** against that baseline in the same session.
An earlier 18.37 s reading measurement covered a different set of
274 files with 96 PDFs.

## Where the work went

| Change | Earlier count | Later count |
| --- | ---: | ---: |
| Positioned reads, series 2 | 174,986 | 92,913 |
| Positioned reads, series 3 | 92,913 | 40,386 |
| Lexer character reads | 51,746,564 | 17,827,737 |
| Huffman decodes | 13,955,035 | 1,925,610 |
| Array insertions | 2,788,240 | 530,348 |
| Graphics operations | 381,058 | 381,058 |
| Heap allocations via malloc | 3,154,441 | 2,339,955 |
| Characters submitted for layout | 234,711 | 234,711 |
| Color transform instructions, 94 PDFs | 2,000,536,254 | 2,106 |
| Array insertions, three ink-heavy PDFs | 2,487,076 | 229,084 |

- **Batch process** · Reuse Poppler and recognize eight drawing-only
  inputs. A separate PDFium-only trial changed 82 of 97 results.
- **Streams** · Read eligible blocks in one operation instead of refilling
  a 256-byte buffer. Separate storage for object data protects page commands
  during nested font and annotation lookups.
- **Page interpretation** · Skip print profile setup for text output.
  Expand eligible fonts on demand. The two series 3 workers both
  constructed 2,257 fonts.
- **Graphics** · Shorten runs of over 48,000 line segments. Direct delimiter
  checks removed roughly 12.5 million library calls. For 606 annotations
  across three files, the reader preserved text-bearing appearances while
  skipping eligible stroke coordinates.

## Series 3 profiles

| Group | Earlier instructions | Later instructions | Fewer | Earlier calls | Later calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| 94 ordinary PDFs | 9,178,619,413 | 4,368,853,412 | 52.4% | 178,136,043 | 100,199,111 |
| 3 ink-heavy PDFs | 4,235,536,571 | 1,383,692,673 | 67.3% | 133,082,971 | 22,700,503 |
| **Total** | **13,414,155,984** | **5,752,546,085** | **57.1%** | **311,219,014** | **122,899,614** |

[Callgrind data by function](data/pdf-functions-20261212.csv) covers
1,385 rows. The counts include user-space library startup for each group.
They exclude kernel work. Hardware counters were unavailable.

A separate PDF-only test summed per-file medians from three alternating
passes. The 94-file group fell from 1.3923 to 0.7475 s and the three-file
group from 0.5828 to 0.2068 s. These measurements exclude the organizer.

## Checks recorded at the time

| Series | Application tests passed | Local PDFs | System PDFs | Generated cases |
| --- | ---: | ---: | ---: | ---: |
| 2 | 193 | 97 | 13 | 45 |
| 3 | 195 | 97 | 13 | 48 |

The production, zlib and sanitizer builds matched the reference through
36,000 bytes. Sanitizer leak checks were disabled. The shared Poppler and
Little CMS libraries stayed unchanged.

## Integration check

On December 13, the original application prepared 97 PDFs without cache
hits using three readers. The per-file command, the original helper and
InkSkim returned identical prepared results in all nine fields. The
application extracted text from 87 files and routed ten to visual review.
The application handled rendering and normalization separately.

See the [original profiling breakdown](../docs/discovery.md#what-the-first-profiles-established)
and [InkSkim’s preview limits](../docs/api.md#operational-limits).
