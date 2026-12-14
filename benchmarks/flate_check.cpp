// SPDX-License-Identifier: GPL-2.0-or-later
// Differential check of FlateStream: prints one digest line per stream and
// read pattern. Built once against pristine Poppler and once against the
// bundled engine; the two outputs must be equal.
#include <GlobalParams.h>
#include <Object.h>
#include <Stream.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <vector>

static const size_t LIMIT = 96u << 20;

struct Digest {
    uint64_t h = 1469598103934665603ull;
    size_t n = 0;
    void add(int c) {
        h = (h ^ (unsigned)(c & 0x1ff)) * 1099511628211ull;
        ++n;
    }
};

static FlateStream *make(const std::vector<unsigned char> &d, int pred = 1, int columns = 1) {
    return new FlateStream(new MemStream((const char *)d.data(), 0, d.size(), Object(objNull)), pred, columns,
                           1, 8);
}
static void drain(Stream *s, Digest &g, size_t max = LIMIT) {
    for (size_t i = 0; i < max; ++i) {
        const int c = s->getChar();
        g.add(c);
        if (c == EOF)
            break;
    }
}
static void put(const char *tag, size_t i, const Digest &g) {
    std::printf("%zu %s %016llx %zu\n", i, tag, (unsigned long long)g.h, g.n);
}

int main(int argc, char **argv) {
    globalParams = std::make_unique<GlobalParams>();
    globalParams->setErrQuiet(true);
#ifdef INKSKIM_FAST
    if (argc > 3)
        FlateStream::setFastSizes(std::strtoul(argv[2], nullptr, 10), std::strtoul(argv[3], nullptr, 10));
    if (argc > 4)
        FlateStream::setShortSize(std::strtoul(argv[4], nullptr, 10));
#define HINT(s) (s)->expectShortRead(sk[v % 6])
#else
#define HINT(s) (void)0
#endif
    if (argc < 2)
        return 2;
    FILE *f = std::fopen(argv[1], "rb");
    if (!f)
        return 2;
    for (size_t i = 0;; ++i) {
        uint32_t len;
        if (std::fread(&len, 4, 1, f) != 1)
            break;
        std::vector<unsigned char> d(len ? len : 1);
        if (len && std::fread(d.data(), 1, len, f) != len)
            return 3;
        d.resize(len);
        size_t total;
        { // A: plain read
            std::unique_ptr<FlateStream> s(make(d));
            Digest g;
            s->reset();
            drain(s.get(), g);
            total = g.n - 1;
            put("A", i, g);
        }
        { // B: partial passes, then full passes
            std::unique_ptr<FlateStream> s(make(d));
            Digest g;
            s->reset();
            drain(s.get(), g, total / 3 + 1);
            s->reset();
            drain(s.get(), g);
            s->reset();
            drain(s.get(), g, 10);
            g.add(s->lookChar());
            s->reset();
            drain(s.get(), g, total / 2 + 40000);
            s->close();
            drain(s.get(), g);
            put("B", i, g);
        }
        { // C: look/get, then block reads
            std::unique_ptr<FlateStream> s(make(d));
            Digest g;
            s->reset();
            for (int k = 0; k < 5000; ++k) {
                g.add(s->lookChar());
                const int c = s->getChar();
                g.add(c);
                if (c == EOF)
                    break;
            }
            unsigned char block[777];
            for (size_t done = 0; done < LIMIT;) {
                const int n = s->doGetChars(777, block);
                for (int k = 0; k < n; ++k)
                    g.add(block[k]);
                g.add(-n);
                if (n < 777)
                    break;
                done += n;
            }
            g.add(s->getChar());
            g.add(s->lookChar());
            put("C", i, g);
        }
        { // D: predictor
            std::unique_ptr<FlateStream> s(make(d, 12, 4));
            Digest g;
            s->reset();
            drain(s.get(), g);
            s->reset();
            drain(s.get(), g, 100);
            put("D", i, g);
        }
        // E: a stream embedded at some point, read, reset and read again
        static const size_t at[] = {0, 1, 60, 5000, 40000, 100000};
        static const size_t rd[] = {0, 1, 2, 50, 700, 40000};
        for (int v = 0; v < 12; ++v) {
            std::unique_ptr<FlateStream> s(make(d));
            Digest g;
            s->reset();
            drain(s.get(), g, at[v % 6]);
            if (v & 1)
                g.add(s->lookChar());
            {
                EmbedStream e(s.get(), Object(objNull), false, 0);
                e.reset();
                drain(&e, g, rd[(v * 5 + 1) % 6]);
                if (v % 3 == 0)
                    g.add(e.lookChar());
                e.reset();
                drain(&e, g, 300);
                e.reset();
                drain(&e, g, 3);
            }
            drain(s.get(), g);
            char tag[16];
            std::snprintf(tag, sizeof tag, "E%d", v);
            put(tag, i, g);
        }
        // F: a short read is announced; then whatever a caller may still do
        static const size_t sk[] = {1, 4, 300, 5000, 20000, 40000};
        for (int v = 0; v < 24; ++v) {
            std::unique_ptr<FlateStream> s(v >= 20 ? make(d, 12, 4) : make(d));
            Digest g;
            HINT(s);
            s->reset();
            drain(s.get(), g, sk[v % 6]);
            if (v & 1)
                g.add(s->lookChar());
            switch (v % 4) {
            case 0:
                s->reset();
                drain(s.get(), g);
                s->reset();
                drain(s.get(), g, 100);
                break;
            case 1:
                s->close();
                drain(s.get(), g, 70000);
                s->reset();
                drain(s.get(), g);
                break;
            case 2:
                s->unfilteredReset();
                g.add(s->getChar());
                HINT(s);
                s->reset();
                drain(s.get(), g, 7);
                s->reset();
                drain(s.get(), g);
                break;
            default: {
                {
                    EmbedStream e(s.get(), Object(objNull), false, 0);
                    e.reset();
                    drain(&e, g, 50);
                    if (v % 8 == 3)
                        g.add(e.lookChar());
                    e.reset();
                    drain(&e, g, 10);
                }
                drain(s.get(), g, 2000);
                HINT(s);
                s->reset();
                drain(s.get(), g);
                break;
            }
            }
            char tag[16];
            std::snprintf(tag, sizeof tag, "F%d", v);
            put(tag, i, g);
        }
#ifdef INKSKIM_FAST
        FlateStream::trimBuffers();
#endif
    }
    return 0;
}
