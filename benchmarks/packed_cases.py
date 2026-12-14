# SPDX-License-Identifier: GPL-2.0-or-later
"""Check private worker builds against pdftotext with a packed catalog."""

import argparse
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from random import Random

from corpus import preview, text_reply


def stream(payload, attrs=b""):
    data = zlib.compress(payload)
    return (
        b"<< /Length %d /Filter /FlateDecode " % len(data)
        + attrs
        + b" >>\nstream\n"
        + data
        + b"\nendstream"
    )


def document(seed, *, padding=0):
    # The page and the form use the same font tag with different mappings.
    # The catalog, pages and fonts are packed in a different order on each run.
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode %d 0 R >>"
    packed = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        3: (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 500] /Contents 4 0 R "
            b"/Resources << /Font 5 0 R /XObject << /Widget 8 0 R >> >> >>"
        ),
        5: b"<< /F 6 0 R /Unused 7 0 R >>",
        6: font % 9,
        7: b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    }
    for key in range(13, 13 + seed * 3):
        packed[key] = b"<< /Example [42 (unused) true null -4.0] >>"
    mapping = (
        b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        b"/CMapName /Test def /CMapType 2 def\n1 begincodespacerange <00> <FF> endcodespacerange\n"
        b"1 beginbfchar <41> <%04X> endbfchar\nendcmap end end\n"
    )
    order = list(packed)
    Random(seed).shuffle(order)
    payload = header = b""
    entries = {0: (0, 0, 65535)}
    for idx, num in enumerate(order):
        entries[num] = (2, 11, idx)
        header += b"%d %d " % (num, len(payload))
        payload += packed[num] + b"\n"
    direct = {
        4: stream(b"BT /F 16 Tf 12 390 Td (A) Tj ET /Widget Do BT /F 16 Tf 12 300 Td (A) Tj ET"),
        8: stream(
            b"BT /F 16 Tf 12 340 Td (A) Tj ET",
            b"/Type /XObject /Subtype /Form /BBox [0 0 500 500] /Resources << /Font << /F "
            + font % 10
            + b" >> >>",
        ),
        9: stream(mapping % ord("Ω")),
        10: stream(mapping % ord("Ж")),
        11: stream(
            header + payload + b" " * padding,
            b"/Type /ObjStm /N %d /First %d" % (len(order), len(header)),
        ),
    }
    pdf = b"%PDF-1.5\n"
    for num, body in direct.items():
        entries[num] = (1, len(pdf), 0)
        pdf += b"%d 0 obj\n" % num + body + b"\nendobj\n"
    pos = len(pdf)
    entries[12] = (1, pos, 0)
    table = b"".join(struct.pack(">BIH", *entries[i]) for i in range(len(entries)))
    pdf += b"12 0 obj\n" + stream(table, b"/Type /XRef /Size %d /Root 1 0 R /W [1 4 2]" % len(entries))
    return pdf + b"\nendobj\nstartxref\n%d\n%%%%EOF\n" % pos


def packed_reply(path):
    text = preview(path, timeout=30)
    if text.decode().split() != ["Ω", "Ж", "Ω"]:
        raise ValueError("Synthetic reference did not preserve font scope")
    return text_reply(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path)
    parser.add_argument("--library-dir", type=Path)
    args = parser.parse_args()
    env = os.environ.copy()
    if args.library_dir:
        env["LD_LIBRARY_PATH"] = str(args.library_dir.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        requests = expected = b""
        cases = [(seed, 0) for seed in range(24)] + [(5, n << 20) for n in (4, 16)]
        for seed, padding in cases:
            path = Path(tmp) / f"packed-{seed}-{padding}.pdf"
            path.write_bytes(document(seed, padding=padding))
            expected += packed_reply(path)
            requests += os.fsencode(path) + b"\0"
        actual = subprocess.check_output([args.worker.resolve()], input=requests, env=env, timeout=20)
        if actual != expected:
            raise ValueError("Packed catalog, font or form result changed")
        print(f"{len(cases)}/{len(cases)} packed catalogs and nested fonts matched")


if __name__ == "__main__":
    main()
