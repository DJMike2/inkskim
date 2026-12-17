# From a path to text

[Lifecycle](#document-lifecycle) · [Streams](#compressed-data) · [Memory](#worker-memory-in-both-builds) · [Drawings](#drawing-commands) · [Ink](#handwriting-stored-in-object-streams)

## Execution path

The diagram shows one worker. A default batch keeps one native process
open. With `workers > 1`, the Python client assigns whole files to a
thread pool. Each thread owns an independent reader, subprocess and pipes.
The client collects finished results in input order. Unix clients poll the
output pipe directly. On Windows, each worker uses a Python thread for
blocking pipe I/O so the calling thread can enforce the timeout.

This separation keeps Poppler's global state, stream buffers and allocator
local to each single-threaded process. It also lets one reader recover
from a worker exit without restarting the others.

```text
Python batch or Reader                        Raw PDF1 caller
         │                                           │
         └────────── one request at a time ──────────┘
                              │
                 native/pdftotext-batch.cpp
                   one PDFDoc per input
                              │
             ┌────────────────┴────────────────┐
       unannotated page                    other pages
       simple Flate stream                Poppler displayPage
             │                                   │
       check for drawings                 check ink appearance
       compact simple paths                      │
             └────────────────┬──────────────────┘
                     Poppler TextOutputDev
                      bounded byte output
```

A Python caller can retry a rejected document using the installed command.
An empty native response is a successful preview. The Python package has no
document cache, database, model or organizer dependency.

## Document lifecycle

[The executable](https://github.com/DJMike2/inkskim/blob/main/native/pdftotext-batch.cpp) initializes Poppler's
`GlobalParams` once per process. Each request gets a new file, `PDFDoc`,
text output device and string. The worker rejects documents it cannot open,
encrypted files and documents without pages.

The system Poppler build disables
speculative object decoding while opening a document and resets its resource
index before extracting pages. The bundled engine uses its own stream
decoder during both opening and page extraction. The client leaves
password and permission handling to the system tool.

When the client requests [diagnostics](protocol.md), the worker
installs a Poppler error callback at the start of each request. The first
diagnostic sets a flag and removes the callback for that file. Later diagnostics
stay quiet.

The worker sends only the flag with a successful reply and retains no diagnostic
text. A fresh request clears the flag, even when the previous file failed.

A private copy of the catalog omits `OutputIntents` so that
Poppler does not set up a print or display profile for every page. This
change is local to the open in-memory document. There is no save operation.

The text device emits LF line endings and omits page-break characters. Pages are processed at 72 dpi with the media
box, zero extra rotation, and printing disabled. The callback appends only the
bytes that fit in the output cap.

After the current page reaches the cap, later pages are not visited. The code
always stops after page three. Changing those limits would change the benchmark
contract, wire clients and tests. They are intentionally fixed in this release.

## Compressed data

### Shared page checks

[FlateBuffers](https://github.com/DJMike2/inkskim/blob/main/native/flate.h) handles both page contents and ink
appearances. For the preview shortcut the stream must be file-backed
and declare a single `/FlateDecode` filter, an integer length equal to the
byte range and no `F`, `DecodeParms` or `DP`.

The input limit is 512 KiB
and the output buffer holds 2 MiB. A short read, excess input, trailing
bytes, failed checksum or incomplete expansion leaves the page to Poppler.
These checks also decide which streams can return `PDF1 paths`.

### Bundled engine

Windows reads at explicit offsets. On Linux and macOS the default build
opens regular files through a read-only private mapping. That
mapping does not preserve the file if another process truncates it. Use
completed files or set `INKSKIM_DISABLE_MMAP=1` before launching the worker to
use positioned reads throughout.

Any value, including an empty value, disables mapping. Neither method provides a
consistent snapshot during edits.

The [decoder](https://github.com/DJMike2/inkskim/blob/main/native/poppler/poppler/Stream.cc) tries the bundled libdeflate
for contiguous Flate input. It grows a working window from 64 KiB to 4 MiB and
reuses past block boundaries.

If a block cannot make progress in that space, the original incremental inflater
resumes at the requested byte. Unsupported inputs also take the original path.
[Object streams](https://github.com/DJMike2/inkskim/blob/main/native/poppler/poppler/XRef.cc) with a complete view use
lazy member parsing.

Otherwise Poppler reads the header and members sequentially, without copying the
entire expansion. The 4 MiB window applies per fast decoder. Multiple streams
and parsed objects can coexist.

Between requests the worker frees pooled Flate buffers larger than 256 KiB. It
can retain two buffers each at 64 and 256 KiB. The optional `INKSKIM_PORTABLE=OFF`
build caches up to eight ICC profiles of up to 256 KiB each and their
transforms across documents.

The ink compactor accepts members up to 1 MiB and reuses string storage. Font
references belong to one document.

### Installed Poppler build

[ReaderStream](https://github.com/DJMike2/inkskim/blob/main/native/flate.h) intercepts eligible resource requests
in the system build. It reads a validated range in one positioned read.
An object buffer stays separate from the active page, so a nested font or
annotation request cannot overwrite commands that are still being parsed.

| Storage | Limit | Lifetime and purpose |
| --- | ---: | --- |
| Compressed input | 512 KiB | Shared scratch storage, reused by each decode |
| Decoded page | 2 MiB | Mutable commands while the page is being interpreted |
| Objects, fonts and small resources | 8 MiB | Allocated on demand, offset reset between documents |
| One expanded stream | 2 MiB | Also constrained by remaining object space |
| Resource index | 128 entries | Keyed by source offset and compressed length, reset per document |
| Emitted text | 36,000 bytes | One document |

The limits describe InkSkim's buffers. Poppler can allocate additional
memory. Capacity is reused, but the index is cleared for each document.

For requested substreams of at least 32 compressed bytes, the reader checks for
`ObjStm`, a `Length1` field or a supported embedded font subtype (`Type1C`,
`CIDFontType0C`, `OpenType`).

While Poppler is interpreting resources it also accepts simple streams with null
or missing `Type` and `Subtype` up to 4 KiB compressed and 64 KiB expanded.
These often hold `ToUnicode` maps. This is a size and dictionary test, so other
small streams can also qualify.

The separate page inspection path runs first for unannotated pages, with this
extra eligibility switched off.

Eligible material is decoded into the separate storage. A fresh memory stream
gets the new length and a dictionary with the consumed filter removed. Font and
small resource requests reuse bytes while keeping independent cursor positions.

The standard Poppler path handles ineligible blocks, unsupported encodings and
capacity limits. Builds use libdeflate when available and otherwise zlib 1.2.9
or newer.

## Worker memory in both builds

The [optional allocator](https://github.com/DJMike2/inkskim/blob/main/native/alloc.cpp) serves small requests up to 16 KiB
in 64 KiB slabs. It can reserve up to 8 GiB of virtual address space for these
slabs, committing pages on use.

Between documents the worker targets 1 MiB of unused slabs and separately
requests glibc heap trimming. Live allocations, heap fragmentation, cached
transforms and mapped pages affect resident memory. The reserve is not a process
limit.

## Repeated image references

Poppler resolves an XObject at each `Do` before deciding whether to read its
pixels. On the mixed-page path the reader checks for at least eight occurrences
of a space followed by `Do`. This is a cost heuristic. A match inside a string
can cause an extra lookup.

It cannot drop an operator. Only a dictionary with exactly one indirect XObject
qualifies, and the resolved stream must declare `/Subtype /Image` directly. A
private copy of the page's resources holds the resolved image.

Form references stay indirect so Poppler can still interpret their text and
track recursion. Neither the cross-reference table nor the source PDF acquires
an image substitution.

## Drawing commands

[DrawingCheck and compact_paths](https://github.com/DJMike2/inkskim/blob/main/native/paths.h) implement conservative
shortcuts specific to plain text output. The whole-page check is limited
to unannotated pages with a single, successfully decoded, nonempty stream.

The byte alphabet excludes strings, text operators, marked content,
XObject calls and inline images. A standalone lowercase `g` requires a
resource check and is rejected in the whole-page check. Only if every
visited page qualifies does the program send `PDF1 paths`.

On mixed pages the existing decoded bytes feed Poppler's graphics interpreter.
To avoid scanning ordinary text streams twice, compaction considers only streams
of at least 64 KiB with a line or curve marker. Poppler's lexer identifies
actual commands outside text and comments.

The search stops on an error, end of stream, or the beginning of an inline
image.

- A moveto can start a run of at least three straight lines or cubic curves
  followed immediately by stroke or fill. A limited closepath and fill form
  is also recognized. The reader keeps the moveto, the final segment,
  endpoint and paint operation. Unsupported operators and clipping runs remain.
- A non-nested graphics-state save and restore group can be skipped if its
  contents span at least 100 bytes, the delimiters match, the restricted
  alphabet accepts the group, and it ends in a plain stroke or fill.
  State selections are allowed only after checking the local graphics-state
  dictionaries for soft masks, which can run other streams.
- An ink annotation is considered separately on the normal display path.
  If a page supplies inherited graphics states the reader leaves annotation
  display to Poppler. Otherwise a drawing-only appearance can be skipped.
  An unfamiliar appearance or one containing text remains eligible for display.

[AsciiSet](https://github.com/DJMike2/inkskim/blob/main/native/fastscan.h) checks a run of allowed bytes for both
drawing commands and numeric ink arrays. On GCC or Clang x86 builds, CPU
feature detection enables AVX2 for runs of at least 64 bytes. Two table
lookups test the low and high nibbles of each byte in a 32-byte block.

The first disallowed byte stops the scan. High-bit bytes always fail.
Scalar checks handle the tail, other CPUs and builds with `INKSKIM_SCALAR`.
The bracket parser still enforces ink array nesting.

These are heuristics for supported PDF syntax. The program cannot guarantee
equivalence on every malformed PDF. The reader is unsuitable for drawing,
printing, redaction, accessibility tagging or archival conversion.

## Handwriting stored in object streams

[The object compactor](https://github.com/DJMike2/inkskim/blob/main/native/ink.h) targets large compressed dictionaries.
Poppler can load a whole object stream to find a resource, including long
lists of numeric points that never contribute text.

The bundled engine checks one requested member at a time and compacts eligible bytes in temporary storage. A
stream that requires sequential reading skips this optimization. The
installed Poppler build can compact a complete stream as follows.

1. Require at least 32 KiB, a literal ink-list marker, a valid first-object
   offset, and 1–512 objects. Validate the full table of number and offset
   pairs, first offset zero, increasing offsets and in-range boundaries.
   If this fails, return the unchanged stream.
2. Check candidate objects of at least 512 bytes with explicit ink-list and
   subtype markers. Use Poppler tokens to ignore comments, strings and
   nested dictionary keys. Require an Ink subtype, an appearance entry and
   an ink list.
3. Omit only the interiors of at most two simple numeric arrays named
   `InkList` and `ReaddleWidthList`. Keep the array brackets. Unexpected
   syntax, references, excessive nesting or an incomplete object leave
   that candidate unchanged. The appearance and its resources are preserved.
4. Move later objects toward the front and rewrite the affected offsets.
   A smaller offset fits in the original field, so the header size and first
   object position are unchanged. Poppler parses the adjusted stream.

The regression suite places an actual text-bearing ink appearance and a
following font in a shared compressed object stream. It also covers text
inside graphics groups, literal lookalikes, inline images, oversized streams,
different encryption modes and response fragmentation.
