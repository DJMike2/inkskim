# How the 0.1.0 reader evolved

[First profiles](#what-the-first-profiles-established) · [Page interpretation](#looking-beneath-page-interpretation) · [Instruction counts](#what-instruction-counting-changed) · [Sources](#source-trail)

This investigation began in a file organizer. Terms such as “final reader”
refer to the third optimization pass. The [system-library experiments](https://github.com/DJMike2/inkskim/blob/main/benchmarks/internals.md)
and [bundled worker results](https://github.com/DJMike2/inkskim/blob/main/benchmarks/bundled.md) came later.

## Why a preview reader exists

An early run spent 18.37 seconds preparing 274 files, including 96 PDFs.
The goal was faster previews on one thread while preserving the text.
Duplicate detection and renaming were outside the timed phase.

The later inventory comprised 275 eligible files, including 97 PDFs. Python
drove preparation through C++ bindings. The earlier implementation launched the
installed Poppler tool per PDF and used a secondary PDFium reader in some cases.

Unexpectedly empty output, text inside handwriting and cached evidence had to be
distinguished.

## What the first profiles established

A diagnostic on the original extractor took 27.41 seconds on the PDFs. Child
processes accounted for 25.06 CPU seconds. The parent used 2.15 CPU seconds on
the ten documents without text, including the second reader. Using only PDFium
changed 82 of 97 text results.

That ruled out treating the two engines as interchangeable in the measured
application.

A single-process Poppler probe took about 18.95 seconds. The estimates below
are rounded and come from that run only.

| Stage | Seconds |
| --- | ---: |
| Document open | 0.56 |
| Loading pages and annotations | 2.85 |
| Page interpretation | 15.30 |
| End-of-page layout and output | 0.18 |
| Closing | 0.06 |

Eliminating repeated process setup helped. The time in page interpretation also
made clear that keeping the worker alive was only the first step. A first custom
reader adapted the text settings from Poppler, emitted bounded responses, and
checked for drawing-only pages.

Eight documents contained only drawings on the sampled pages. The host could
skip its second text extractor on those documents. Three documents contained 606
ink annotations across the sampled pages.

## Looking beneath page interpretation

Absolute times changed as the machine's clock speed varied. A later initial
measurement gave 7.38 seconds for the original preparation and 3.68 for the
then-current worker. In one separate PDF-only sample the three annotated
documents consumed about 0.65 of 2.02 seconds.

The remaining 94 documents consumed about 1.37 seconds. These were
whole-document times. They cannot be subtracted from an independently timed
preparation run to isolate non-PDF work.

A page-level probe around this point attributed about 0.13 s to open, 0.48 s to
page loading, 0.36 s to annotation creation, 0.23 s to regular stream expansion,
0.19 s to annotation callbacks and 1.59 s to display in a roughly 3.03 s run.

These are approximate diagnostic values. The controlled figures in [the
history](https://github.com/DJMike2/inkskim/blob/main/benchmarks/history.md) should guide comparisons.

- The installed Poppler file stream refilled a 256-byte buffer repeatedly.
  Directly reading declared compressed ranges reduced system calls. An
  early prototype counted 94,578 positioned reads. The second pass settled
  at 92,913, down from 174,986. The final reader made 40,386, a 76.92%
  reduction from the first batch build.
- libdeflate fit the existing bounded streams. One early paired test showed
  roughly 9% less PDF time. The final design retains zlib compatibility and
  gives uncertain or oversized streams back to Poppler.
- A trial preloaded entire files up to 16 MiB. It could help in some runs but
  also read bytes outside the first few pages. The selected design reads
  only the requested compressed ranges.
- The annotation callback ran too late to avoid the initial object load.
  Poppler had already parsed shared resource dictionaries and point lists.
  Prefetching unrelated object streams could unpack later pages unnecessarily.
  The chosen interception point is the substream Poppler asks for.
- **A rejected experiment changed 17 previews.** While Poppler interpreted
  a page, a nested resource request reused its command buffer. Independent
  page and object storage repaired the mismatch. A different prototype left
  the filter attached after predecoding certain streams, changing 79 previews.
  The helper must update the in-memory filter and length together.
- Some mixed pages had over 48,000 consecutive line-to transitions.
  A first path simplification cut the observed time of eight graphics-heavy
  documents by about a third. A later paired test of isolated groups
  measured about 0.318 versus 0.666 seconds for those eight. These trials
  were used to select changes, separately from the release benchmark.

## What instruction counting changed

The machine denied access to hardware counters. Software profiling with
Callgrind allowed the 94-file and three-file workloads to be separated. Debug
symbols for the installed Ubuntu Poppler package were used to identify stripped
routines.

See the [function table](https://github.com/DJMike2/inkskim/blob/main/benchmarks/data/pdf-functions-20261212.csv) and
[prototype totals](https://github.com/DJMike2/inkskim/blob/main/benchmarks/data/instruction-trials-20261212.csv).

1. **Color management.** Little CMS spent about two billion self instructions
   reversing tone curves for the 94-file profile. Poppler looked up catalog
   output intents for each page. Plain text uses no output color profile.
   Omitting that field in a private catalog copy reduced the cost of
   `cmsReverseToneCurveEx` from 2,000,536,254 to 2,106 instructions. Calls to
   `cmsCreateTransform` fell from 58 to 18. Other color handling still runs.
2. **Font data.** Font construction accounted for about 2.70 billion
   inclusive instructions on the 94 PDFs. About 1.62 billion were inside
   embedded font reads, included in the larger count. Those calls often
   requested the same data to identify a font and read its encoding.
   Reusing expanded font bytes avoided decoding them again. The number of
   font constructions still totals 2,257. A resource survey had found
   1,669 page-level font entries and 1,642 possible uses. Only two entries
   passed the strictest unused-font test. Filtering font dictionaries had
   little upside and risked missing indirect references.
3. **Choosing a narrow decoder.** A broad trial decoded unnamed simple
   streams as well as fonts and object blocks. In one interleaved test the
   broad version took 2.0018 seconds and the targeted version 1.9990 seconds.
   The implementation keeps the more selective rule despite a lower
   instruction count for one broad trial. The trial table records both.
4. **Handwriting.** Replacing coordinates with whitespace left the parser
   walking long byte ranges. The third pass also identified pen widths.
   Compacting both numeric arrays and updating later object offsets reduced
   array insertions on the three files from 2,487,076 to 229,084. The code
   retains appearance streams, which can hold text. Their combined
   document time decreased 64.52% in the separate per-file comparison.
5. **Graphics.** Plain-text rendering can omit isolated painted groups.
   A two-character `std::string_view::find_first_of` search compiled into
   about 12.5 million calls to a library search routine in the prototype.
   A direct delimiter check removed that loop of calls. The 94-file
   profile fell from 4,646,556,551 to 4,368,853,412 instructions in this step.

At the end of this series, the largest remaining self costs included
decompression, lexical scanning and object cleanup. The final reader still
submits 234,711 characters to layout in the split trace.

Equal character counts alone do not establish output parity, so the tests also
compare actual output bytes.

## Inside Poppler

The [next investigation](https://github.com/DJMike2/inkskim/blob/main/benchmarks/internals.md) traces repeated XObject
lookups, character-map decoding and the lexer's byte-level lookahead. It
separates changes that work with the system libraries from changes that
require rebuilding Poppler. The original measurements above describe 0.1.0.

## Scope of preservation

The available project report, source, benchmark counts, observed trial values
and library findings are recorded here and in the benchmark directory. The
original temporary prototype trees and raw split profiler dumps were removed
before this repository existed.

The surviving function CSV, intermediate totals and the new single-process trace
preserve different levels of detail. Missing individual measurements have not
been reconstructed. The 97 real PDFs stay private. The standalone regression
suite uses synthetic documents.

Timing conclusions apply to the workloads and machines described.

## Source trail

The implementation was studied against Poppler 24.02.0, including
`utils/pdftotext.cc`, `poppler/Stream.h`, `Parser.cc`, `Lexer.cc`,
`Page.cc`, `XRef.cc`, `Gfx.cc`, `GfxState.cc`, `GfxFont.cc`, `Annot.cc`
and `TextOutputDev.cc`. See the
[upstream source archive](https://poppler.freedesktop.org/poppler-24.02.0.tar.xz).

The [libdeflate project](https://github.com/ebiggers/libdeflate) explains
whole-buffer decompression. Earlier research included
[poppler-native](https://github.com/sigalor/poppler-native) and the
[Invoice2data backend benchmark](https://invoice2data.readthedocs.io/stable/backend-benchmark.html).
The timings in this repository are local measurements.
