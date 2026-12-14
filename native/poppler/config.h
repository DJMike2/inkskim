// Modified by InkSkim on 2026-12-13 to select platform and decoder features.
/* Configuration for the InkSkim build of Poppler, 2026-12-12. */
/* config.h.  Generated from config.h.cmake by cmake.  */

/* Build against libcurl. */
/* #undef ENABLE_LIBCURL */

/* Use libjpeg instead of builtin jpeg decoder. */
#ifndef INKSKIM_PORTABLE
#define ENABLE_LIBJPEG 1
#endif

/* Use libopenjpeg instead of builtin jpeg2000 decoder. */
#ifndef INKSKIM_PORTABLE
#define ENABLE_LIBOPENJPEG 1
#endif

/* Build against libtiff. */
/* #undef ENABLE_LIBTIFF */

/* Build against libpng. */
/* #undef ENABLE_LIBPNG */

/* Do not hardcode the library location */
/* #undef ENABLE_RELOCATABLE */

/* Use zlib instead of builtin zlib decoder to uncompress flate streams. */
/* #undef ENABLE_ZLIB_UNCOMPRESS */

/* Build against libnss3 for digital signature validation */
/* #undef ENABLE_NSS3 */

/* Build against libgpgme for digital signature validation */
/* #undef ENABLE_GPGME */

/* Signatures enabled */
/* #undef ENABLE_SIGNATURES */

/* Default signature backend */
#define DEFAULT_SIGNATURE_BACKEND "None"

/* Use cairo for rendering. */
/* #undef HAVE_CAIRO */

/* Do we have any DCT decoder?. */
#define HAVE_DCT_DECODER 1

/* Do we have any JPX decoder?. */
#define HAVE_JPX_DECODER 1

/* Define to 1 if you have the <dirent.h> header file, and it defines `DIR'.
   */
#if !defined(_WIN32)
#define HAVE_DIRENT_H 1
#endif

/* Define to 1 if you have the <dlfcn.h> header file. */
#if !defined(_WIN32)
#define HAVE_DLFCN_H 1
#endif

/* Define to 1 if you have the <fcntl.h> header file. */
#define HAVE_FCNTL_H 1

/* Define to 1 if you have the `fseek64' function. */
/* #undef HAVE_FSEEK64 */

/* Define to 1 if fseeko (and presumably ftello) exists and is declared. */
#if !defined(_WIN32)
#define HAVE_FSEEKO 1
#endif

/* Define to 1 if you have the `ftell64' function. */
/* #undef HAVE_FTELL64 */

/* Define to 1 if you have the `pread64' function. */
#if defined(__linux__) && defined(__GLIBC__)
#define HAVE_PREAD64 1
#endif

/* Define to 1 if you have the `lseek64' function. */
#if defined(__linux__) && defined(__GLIBC__)
#define HAVE_LSEEK64 1
#endif

/* Defines if gettimeofday is available on your system */
#if !defined(_WIN32)
#define HAVE_GETTIMEOFDAY 1
#endif

/* Defines if gmtime_r is available on your system */
#define HAVE_GMTIME_R 1

/* Defines if timegm is available on your system */
#define HAVE_TIMEGM 1

/* Define to 1 if you have the `z' library (-lz). */
/* #undef HAVE_LIBZ */

/* Defines if localtime_r is available on your system */
#define HAVE_LOCALTIME_R 1

/* Define to 1 if you have the `mkstemp' function. */
#if !defined(_WIN32)
#define HAVE_MKSTEMP 1
#endif

/* Defines if strtok_r is available on your system */
#define HAVE_STRTOK_R 1

/* Define to 1 if you have the <ndir.h> header file, and it defines `DIR'. */
/* #undef HAVE_NDIR_H */

/* Define to 1 if you have the `popen' function. */
#define HAVE_POPEN 1

/* Define to 1 if you have the <sys/dir.h> header file, and it defines `DIR'.
   */
#if !defined(_WIN32)
#define HAVE_SYS_DIR_H 1
#endif

/* Define to 1 if you have the <sys/mman.h> header file. */
#if !defined(_WIN32)
#define HAVE_SYS_MMAN_H 1
#endif

/* Define to 1 if you have the <sys/ndir.h> header file, and it defines `DIR'.
   */
/* #undef HAVE_SYS_NDIR_H */

/* Define to 1 if you have the <sys/stat.h> header file. */
#define HAVE_SYS_STAT_H 1

/* Define to 1 if you have the <unistd.h> header file. */
#if !defined(_WIN32)
#define HAVE_UNISTD_H 1
#endif

/* Define to 1 if you have a big endian machine */
/* #undef WORDS_BIGENDIAN */

/* Define as const if the declaration of iconv() needs const. */
#define ICONV_CONST 

/* Generate OPI comments in PS output. */
#define OPI_SUPPORT 1

/* Name of package */
#define PACKAGE "poppler"

/* Define to the address where bug reports for this package should be sent. */
#define PACKAGE_BUGREPORT "https://bugs.freedesktop.org/enter_bug.cgi?product=poppler"

/* Define to the full name of this package. */
#define PACKAGE_NAME "poppler"

/* Define to the full name and version of this package. */
#define PACKAGE_STRING "poppler 24.02.0"

/* Define to the one symbol short name of this package. */
#define PACKAGE_TARNAME "poppler"

/* Define to the home page for this package. */
#define PACKAGE_URL ""

/* Define to the version of this package. */
#define PACKAGE_VERSION "24.02.0"

/* Poppler data dir */
#define POPPLER_DATADIR "/usr/share/poppler"

/* Support for curl based doc builder is compiled in. */
/* #undef POPPLER_HAS_CURL_SUPPORT */

/* Enable word list support. */
#define TEXTOUT_WORD_LIST 1

/* Defines if use cms */
#ifndef INKSKIM_PORTABLE
#define USE_CMS 1
#endif

/* Use single precision arithmetic in the Splash backend */
/* #undef USE_FLOAT */

/* Version number of package */
#define VERSION "24.02.0"

/* Use fontconfig font configuration backend */
#ifndef INKSKIM_PORTABLE
#define WITH_FONTCONFIGURATION_FONTCONFIG 1
#endif

/* Use win32 font configuration backend */
/* #undef WITH_FONTCONFIGURATION_WIN32 */

/* Use android font configuration backend */
/* #undef WITH_FONTCONFIGURATION_ANDROID */

/* OpenJPEG with the OPJ_DPARAMETERS_IGNORE_PCLR_CMAP_CDEF_FLAG flag */
/* #undef WITH_OPENJPEG_IGNORE_PCLR_CMAP_CDEF_FLAG */

/* MS defined snprintf as deprecated but then added it in Visual Studio 2015. */
#if defined(_MSC_VER) && _MSC_VER < 1900
#define snprintf _snprintf
#endif

//------------------------------------------------------------------------
// popen
//------------------------------------------------------------------------
#if defined(_MSC_VER) || defined(__BORLANDC__)
#define popen _popen
#define pclose _pclose
#define strncasecmp _strnicmp
#define strcasecmp _stricmp
#endif

/* Number of bits in a file offset, on hosts where this is settable. */
/* #undef _FILE_OFFSET_BITS */

/* Define to 1 to make fseeko visible on some hosts (e.g. glibc 2.2). */
/* TODO This is wrong, port if needed #undef _LARGEFILE_SOURCE */

/* Define for large files, on AIX-style hosts. */
/* TODO This is wrong, port if needed #undef _LARGE_FILES */
