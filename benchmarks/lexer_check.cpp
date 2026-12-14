// SPDX-License-Identifier: GPL-2.0-or-later
// Run once per Poppler build, then cmp the two synthetic token logs.
#include <GlobalParams.h>
#include <Lexer.h>
#include <Stream.h>
#include <cstdio>
#include <memory>
#include <string_view>

int main() {
    globalParams = std::make_unique<GlobalParams>();
    globalParams->setErrQuiet(true);
    constexpr std::string_view cases[] = {
        "  % comment\r\n/Name#20A /B 123 -2 +.56 0.0002 (outer(inner)after) <4142> true null false",
        "q 1 0 0 1 -.1 .01 cm /X1 Do Q BT /F 12 Tf [ (A) -13 <0A> ] TJ ET",
        "<< /Type /XObject /Subtype /Form /Length 123 /Resources << /Font 2 0 R >> >>",
        "(line\\\r\ncontinuation\\123\\4\\(\\)end) /X#23Y [2147483648 -123456789012 567.] % eof",
        "15 0 obj <</Subtype/Ink/InkList[[1.0 2.3 4 5]]/AP<</N 7 0 R>>>> endobj"};
    for (const auto bytes : cases) {
        // Include both empty streams and every possible split point.
        for (size_t split = 0; split <= bytes.size(); ++split) {
            Object streams(new Array(nullptr));
            for (auto part : {bytes.substr(0, split), bytes.substr(split)})
                streams.arrayAdd(Object(
                    static_cast<Stream *>(new MemStream(part.data(), 0, part.size(), Object(objNull)))));
            Lexer lexer(nullptr, &streams);
            for (size_t step = 0;; ++step) {
                if (step > 2 * bytes.size() + 1)
                    return 1;
                Object token = lexer.getObj();
                std::printf("%zu %d %lld %d ", split, int(token.getType()),
                            static_cast<long long>(lexer.getPos()), lexer.lookCharLastValueCached);
                token.print();
                std::putchar('\n');
                if (token.isEOF() || token.isError())
                    break;
            }
        }
    }
}
