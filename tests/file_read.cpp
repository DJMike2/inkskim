// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise a size change after opening a regular file without mapping it.
#include <goo/gfile.h>
#include <cstdio>
#include <cstdlib>
#include <unistd.h>

int main() {
    if (setenv("INKSKIM_DISABLE_MMAP", "1", 1))
        return 1;
    FILE *tmp = std::tmpfile();
    if (!tmp || ftruncate(fileno(tmp), 65536))
        return 2;
    auto input = GooFile::open(dup(fileno(tmp)));
    if (!input || input->data() || input->size() != 65536)
        return 3;
    if (ftruncate(fileno(tmp), 0))
        return 4;
    char byte;
    if (input->read(&byte, 1, 32768) != 0 || input->size() != 0)
        return 5;
    if (pwrite(fileno(tmp), "x", 1, 0) != 1 || input->read(&byte, 1, 0) != 1 || byte != 'x')
        return 6;
    return std::fclose(tmp) == 0 ? 0 : 7;
}
