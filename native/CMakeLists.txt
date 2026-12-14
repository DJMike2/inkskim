# SPDX-License-Identifier: GPL-2.0-or-later
cmake_minimum_required(VERSION 3.21)
project(pdftotext-batch LANGUAGES C CXX)

option(INKSKIM_BUNDLED_POPPLER "Build the worker with the trimmed Poppler copy in native/poppler" ON)
option(INKSKIM_PORTABLE "Use Poppler’s built-in codecs and omit PDF editing dependencies" ON)
option(INKSKIM_LTO "Optimize the worker and the bundled libraries as one program" ON)
option(USE_LIBDEFLATE "Use libdeflate for bounded PDF streams when available" ON)
option(INKSKIM_ALLOCATOR "Serve small allocations of the worker from native/alloc.cpp (glibc only)" ON)

add_executable(pdftotext-batch pdftotext-batch.cpp alloc.cpp)
target_compile_features(pdftotext-batch PRIVATE cxx_std_17)
if(NOT INKSKIM_ALLOCATOR)
    target_compile_definitions(pdftotext-batch PRIVATE INKSKIM_SYSTEM_ALLOCATOR)
endif()
target_link_libraries(pdftotext-batch PRIVATE ${CMAKE_DL_LIBS})

if(INKSKIM_BUNDLED_POPPLER)
    file(STRINGS poppler/sources.txt POPPLER_SOURCES)
    list(TRANSFORM POPPLER_SOURCES PREPEND poppler/)
    # The bundled decoder adds an incremental entry point for Poppler.
    add_library(inkskim-deflate STATIC
        deflate/lib/deflate_decompress.c deflate/lib/zlib_decompress.c
        deflate/lib/adler32.c deflate/lib/utils.c
        deflate/lib/x86/cpu_features.c deflate/lib/arm/cpu_features.c)
    set_target_properties(inkskim-deflate PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON C_VISIBILITY_PRESET hidden)
    target_include_directories(inkskim-deflate PUBLIC deflate)
    if(INKSKIM_PORTABLE)
        list(REMOVE_ITEM POPPLER_SOURCES poppler/poppler/DCTStream.cc poppler/poppler/JPEG2000Stream.cc
            poppler/poppler/FlateEncoder.cc poppler/goo/ft_utils.cc poppler/goo/JpegWriter.cc)
        list(APPEND POPPLER_SOURCES poppler/poppler/JPXStream.cc)
    endif()

    # Convert the original hex tables at build time. A packaged reader can
    # then resolve common CJK fonts even without a system poppler-data tree.
    foreach(collection IN ITEMS CNS1 GB1 Japan1 Korea1)
        set(table "${CMAKE_CURRENT_SOURCE_DIR}/poppler-data/cidToUnicode/Adobe-${collection}")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${table}")
        file(READ "${table}" codes)
        string(REGEX REPLACE "([0-9a-fA-F]+)" "0x\\1," ${collection}_CODES "${codes}")
    endforeach()
    configure_file(cid_maps.h.in cid_maps.h @ONLY)
    add_library(inkskim-poppler STATIC ${POPPLER_SOURCES})
    target_include_directories(inkskim-poppler PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    # This subset omits the PostScript writer. UBSan's vptr check alone
    # would pull in its missing RTTI through the unused printing branch.
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        set_property(SOURCE poppler/poppler/GfxFont.cc APPEND PROPERTY
                     COMPILE_OPTIONS -fno-sanitize=vptr)
    endif()
    target_compile_features(inkskim-poppler PUBLIC cxx_std_17)
    set_target_properties(inkskim-poppler PROPERTIES C_STANDARD 11 CXX_EXTENSIONS OFF)
    target_include_directories(inkskim-poppler SYSTEM PUBLIC
        poppler poppler/poppler poppler/goo poppler/fofi)
    target_compile_definitions(inkskim-poppler PRIVATE _DEFAULT_SOURCE)
    # Poppler is written for these settings. Contraction would change
    # floating-point results on targets with fused multiply-add.
    if(MSVC)
        target_compile_options(inkskim-poppler PRIVATE /W0 /fp:precise)
        target_compile_options(inkskim-deflate PRIVATE /W0)
        target_link_options(pdftotext-batch PRIVATE /STACK:8388608)
    else()
        target_compile_options(inkskim-deflate PRIVATE -w)
        target_compile_options(inkskim-poppler PRIVATE -fno-exceptions -fno-common -ffp-contract=off -w)
        target_compile_options(pdftotext-batch PRIVATE -ffp-contract=off)
    endif()
    target_link_libraries(inkskim-poppler PRIVATE inkskim-deflate)
    if(INKSKIM_PORTABLE)
        target_compile_definitions(inkskim-poppler PUBLIC INKSKIM_PORTABLE)
    else()
        find_package(JPEG)
        # Debian and Ubuntu keep this header of libjpeg in a directory of its own.
        find_path(JPEG_CONFIG_INCLUDE_DIR jconfig.h)
        find_path(OPENJPEG_INCLUDE_DIR openjpeg.h PATH_SUFFIXES openjpeg-2.5 openjpeg-2.4 openjpeg-2.3)
        find_library(OPENJPEG_LIBRARY openjp2)
        find_path(LCMS2_INCLUDE_DIR lcms2.h)
        find_library(LCMS2_LIBRARY lcms2)
        find_path(FONTCONFIG_INCLUDE_DIR fontconfig/fontconfig.h)
        find_library(FONTCONFIG_LIBRARY fontconfig)
        find_path(FREETYPE_INCLUDE_DIR ft2build.h PATH_SUFFIXES freetype2)
        find_library(FREETYPE_LIBRARY freetype)
        find_package(ZLIB)
        foreach(needed JPEG_FOUND JPEG_CONFIG_INCLUDE_DIR OPENJPEG_INCLUDE_DIR OPENJPEG_LIBRARY
                LCMS2_INCLUDE_DIR LCMS2_LIBRARY FONTCONFIG_INCLUDE_DIR FONTCONFIG_LIBRARY
                FREETYPE_INCLUDE_DIR FREETYPE_LIBRARY ZLIB_FOUND)
            if(NOT ${needed})
                message(FATAL_ERROR
                    "The bundled engine needs the development files of libjpeg, OpenJPEG, lcms2, "
                    "fontconfig, FreeType and zlib (${needed} is not set). Run tools/local_headers.sh, "
                    "install the packages listed in docs/build.md, or configure with "
                    "-DINKSKIM_BUNDLED_POPPLER=OFF to build against the installed Poppler.")
            endif()
        endforeach()
        target_include_directories(inkskim-poppler SYSTEM PRIVATE
            ${JPEG_INCLUDE_DIRS} ${JPEG_CONFIG_INCLUDE_DIR} ${OPENJPEG_INCLUDE_DIR} ${LCMS2_INCLUDE_DIR}
            ${FONTCONFIG_INCLUDE_DIR} ${FREETYPE_INCLUDE_DIR})
        target_link_libraries(inkskim-poppler PRIVATE
            ${JPEG_LIBRARIES} ${OPENJPEG_LIBRARY} ${LCMS2_LIBRARY}
            ${FONTCONFIG_LIBRARY} ${FREETYPE_LIBRARY} ZLIB::ZLIB)
    endif()
    target_compile_definitions(pdftotext-batch PRIVATE INKSKIM_BUNDLED_POPPLER HAVE_LIBDEFLATE)
    target_link_libraries(pdftotext-batch PRIVATE inkskim-poppler inkskim-deflate)
    if(INKSKIM_LTO)
        set_target_properties(inkskim-deflate inkskim-poppler pdftotext-batch PROPERTIES INTERPROCEDURAL_OPTIMIZATION ON)
    endif()
    message(STATUS "InkSkim engine: bundled Poppler 24.02.0 subset")
else()
    find_path(POPPLER_INCLUDE_DIR PDFDoc.h PATH_SUFFIXES poppler REQUIRED)
    find_library(POPPLER_LIBRARY poppler REQUIRED)
    target_include_directories(pdftotext-batch SYSTEM PRIVATE ${POPPLER_INCLUDE_DIR})
    target_link_libraries(pdftotext-batch PRIVATE ${POPPLER_LIBRARY})
    message(STATUS "InkSkim engine: installed Poppler")

    if(USE_LIBDEFLATE)
        find_path(LIBDEFLATE_INCLUDE_DIR libdeflate.h)
        find_library(LIBDEFLATE_LIBRARY deflate)
    endif()
    if(USE_LIBDEFLATE AND LIBDEFLATE_INCLUDE_DIR AND LIBDEFLATE_LIBRARY)
        message(STATUS "InkSkim decoder: libdeflate")
        target_compile_definitions(pdftotext-batch PRIVATE HAVE_LIBDEFLATE)
        target_include_directories(pdftotext-batch SYSTEM PRIVATE ${LIBDEFLATE_INCLUDE_DIR})
        target_link_libraries(pdftotext-batch PRIVATE ${LIBDEFLATE_LIBRARY})
    else()
        message(STATUS "InkSkim decoder: zlib")
        find_package(ZLIB 1.2.9 REQUIRED)
        target_link_libraries(pdftotext-batch PRIVATE ZLIB::ZLIB)
    endif()
endif()

if(SKBUILD)
    install(TARGETS pdftotext-batch RUNTIME DESTINATION inkskim/bin)
else()
    install(TARGETS pdftotext-batch RUNTIME DESTINATION bin)
endif()
