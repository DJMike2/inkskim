# SPDX-License-Identifier: GPL-2.0-or-later
cmake_minimum_required(VERSION 3.21)
project(inkskim LANGUAGES CXX)
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
    add_compile_options(/utf-8)
    add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN _CRT_SECURE_NO_WARNINGS _USE_MATH_DEFINES)
endif()

# Local development headers are optional. An external prefix also works
# when the source distribution is built outside the checkout.
list(PREPEND CMAKE_PREFIX_PATH "${CMAKE_CURRENT_SOURCE_DIR}/.deps/usr")
add_subdirectory(native)

option(INKSKIM_TEST_TOOLS "Build bundled decoder, file and lexer checks" OFF)
if(INKSKIM_TEST_TOOLS AND INKSKIM_BUNDLED_POPPLER)
    # Compile the same lexer probe once per engine for a direct comparison.
    find_path(POPPLER_INCLUDE_DIR PDFDoc.h PATH_SUFFIXES poppler REQUIRED)
    find_library(POPPLER_LIBRARY poppler REQUIRED)
    add_executable(inkskim-lexer-reference benchmarks/lexer_check.cpp)
    target_compile_features(inkskim-lexer-reference PRIVATE cxx_std_17)
    target_include_directories(inkskim-lexer-reference SYSTEM PRIVATE ${POPPLER_INCLUDE_DIR})
    target_link_libraries(inkskim-lexer-reference PRIVATE ${POPPLER_LIBRARY})

    add_executable(inkskim-lexer-check benchmarks/lexer_check.cpp)
    add_executable(inkskim-flate-check benchmarks/flate_check.cpp)
    add_executable(inkskim-file-check tests/file_read.cpp)
    target_compile_definitions(inkskim-flate-check PRIVATE INKSKIM_FAST)
    foreach(tool inkskim-lexer-check inkskim-flate-check inkskim-file-check)
        target_link_libraries(${tool} PRIVATE inkskim-poppler inkskim-deflate)
    endforeach()
endif()
