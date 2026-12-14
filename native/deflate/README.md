# libdeflate decoder for InkSkim

InkSkim builds a subset of [libdeflate 1.27](https://github.com/ebiggers/libdeflate/tree/v1.27)
into the bundled worker. The [MIT notice](COPYING) accompanies the source
and wheel. The upstream repository contains the full library, release notes,
compression tools and examples.

[The native build](../CMakeLists.txt) selects the raw DEFLATE and zlib
decoders, Adler-32, allocation helpers and CPU feature detection. Keep
the x86 and ARM headers together when updating the subset.

The preview code uses the zlib wrapper to validate simple page streams.
The bundled Poppler inflater uses the additional `inkskim_inflate` entry
point to resume at a block boundary and to hand unsupported streams back
to Poppler. Its declarations are in [libdeflate.h](libdeflate.h).

Build from the InkSkim project root. Follow the [decoder checks](../../docs/build.md#sanitizer-build)
when changing this copy. The system Poppler configuration uses an installed
libdeflate or zlib and skips this directory.
