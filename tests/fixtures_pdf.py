# SPDX-License-Identifier: GPL-2.0-or-later
"""Small PDF structures for the worker tests. Object numbers are one-based."""

import struct
import zlib
from io import BytesIO

CATALOG = b"<< /Type /Catalog /Pages 2 0 R >>"
FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
BOX = b"[0 0 640 480]"


def stream(data, fields=b"", *, compressed=True):
    if compressed:
        data = zlib.compress(data)
        fields += b" /Filter /FlateDecode"
    return b"<< %s /Length %d >>\nstream\n" % (fields, len(data)) + data + b"\nendstream"


def serialize(objects, packed=()):
    """Write either a classic cross-reference table or a PDF 1.5 object stream."""
    pdf = BytesIO()
    pdf.write(b"%PDF-1.5\n" if packed else b"%PDF-1.4\n")
    offsets = {0: (0, 0, 65535)}

    def emit(key, data):
        offsets[key] = (1, pdf.tell(), 0)
        pdf.write(b"%d 0 obj\n" % key + data + b"\nendobj\n")

    for key, obj in enumerate(objects, 1):
        if key not in packed:
            emit(key, obj)
    size = len(objects) + 1
    if packed:
        table, contents = BytesIO(), BytesIO()
        for index, key in enumerate(packed):
            offsets[key] = (2, size, index)
            table.write(b"%d %d " % (key, contents.tell()))
            contents.write(objects[key - 1] + b"\n")
        attrs = b"/Type /ObjStm /First %d /N %d" % (table.tell(), len(packed))
        emit(size, stream(table.getvalue() + contents.getvalue(), attrs))
        start = pdf.tell()
        offsets[size + 1] = (1, start, 0)
        entries = b"".join(struct.pack(">BIH", *offsets[key]) for key in range(size + 2))
        emit(size + 1, stream(entries, b"/Type /XRef /Root 1 0 R /Size %d /W [1 4 2]" % (size + 2)))
    else:
        start = pdf.tell()
        pdf.write(b"xref\n0 %d\n0000000000 65535 f \n" % size)
        for key in range(1, size):
            pdf.write(b"%010d 00000 n \n" % offsets[key][1])
        pdf.write(b"trailer\n<< /Root 1 0 R /Size %d >>\n" % size)
    pdf.write(b"startxref\n%d\n%%%%EOF\n" % start)
    return pdf.getvalue()


def page(contents, resources, extra=b""):
    return (b"<< /Parent 2 0 R /Type /Page /MediaBox %s /Resources << %s >> /Contents %d 0 R %s >>") % (
        BOX,
        resources,
        contents,
        extra,
    )


def image_page():
    attrs = (
        b"/Type /XObject /Subtype /Image /Width 1 /Height 1 /BitsPerComponent 8 /ColorSpace /DeviceGray"
    )
    return serialize(
        [
            CATALOG,
            b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
            page(4, b"/XObject << /Photo 5 0 R >>"),
            stream(b"q 640 0 0 480 0 0 cm /Photo Do Q", compressed=False),
            stream(b"\x80", attrs, compressed=False),
        ]
    )


def highlighted_table():
    cells = (
        b"BT /F1 12 Tf 40 320 Td (Month) Tj 200 0 Td (Total) Tj ET\n"
        b"BT /F1 12 Tf 40 250 Td (April) Tj 200 0 Td (123) Tj ET"
    )
    objects = [
        CATALOG,
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        page(4, b"/Font << /F1 5 0 R >>", b"/Annots [6 0 R]"),
        stream(cells),
        FONT,
        b"<< /Type /Annot /Subtype /Highlight /Rect [40 248 70 262] "
        b"/QuadPoints [40 262 70 262 40 248 70 248] >>",
    ]
    return serialize(objects, packed=(3, 5, 6))


def compressed_page(
    commands,
    annotation=None,
    packed_font=False,
    *,
    xobject=None,
    unicode_map=None,
    points=b"[[1 2 3 4]]",
):
    resources = b"/Font << /F1 5 0 R >>"
    objects = [CATALOG, b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>", None, stream(commands), FONT]
    extra = b""
    packed = []
    if annotation is not None:
        extra = b"/Annots [6 0 R]"
        ink = b"/InkList " + points
        if packed_font:
            # The font follows a large ink member. Trimming coordinates must preserve both offsets.
            packed.append(6)
            ink = (
                b"/Contents (ignore /InkList in a string) /InkList[["
                + b"1 2 4 8 " * 6000
                + b"]] /ReaddleWidthList[["
                + b"2 " * 4096
                + b"]]"
            )
        objects.append(b"<< /Type /Annot /Subtype/Ink /Rect %s /AP << /N 7 0 R >> %s >>" % (BOX, ink))
        objects.append(
            stream(
                annotation,
                b"/Type /XObject /Subtype /Form /BBox %s /Resources << %s >>" % (BOX, resources),
            )
        )
    if packed_font:
        packed.append(5)
    if xobject:
        payload, attrs = xobject
        objects.append(stream(payload, b"/Type /XObject " + attrs))
        resources += b" /XObject << /X %d 0 R >>" % len(objects)
    if unicode_map:
        objects.append(stream(unicode_map))
        objects[4] = FONT[:-2] + b" /ToUnicode %d 0 R >>" % len(objects)
    objects[2] = page(4, resources, extra)
    return serialize(objects, packed)


def samples(folder):
    """Generate the PDF fixtures in a new folder. Only this step requires pypdf."""
    from pypdf import PdfWriter

    folder.mkdir(parents=True, exist_ok=False)
    labels = [b"First page: April", b"Second page: May", b"Third page: June", b"Fourth page: July"]
    objects = [CATALOG, b"<< /Type /Pages /Count 4 /Kids [4 0 R 6 0 R 8 0 R 10 0 R] >>", FONT]
    for label in labels:
        objects.append(page(len(objects) + 2, b"/Font << /F1 3 0 R >>"))
        objects.append(stream(b"BT /F1 15 Tf 40 200 Td (%s) Tj ET" % label, compressed=False))
    plain = folder / "plain.pdf"
    plain.write_bytes(serialize(objects))
    (folder / "blank.pdf").write_bytes(compressed_page(b""))
    (folder / "corrupt.pdf").write_bytes(b"Incomplete PDF\n")
    cmap = (
        b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        b"/CMapName /Sample def /CMapType 2 def\n1 begincodespacerange <00> <FF> endcodespacerange\n"
        b"2 beginbfchar <41> <D83DDE80> <42> <6F22> endbfchar\nendcmap end end"
    )
    (folder / "unicode.pdf").write_bytes(
        compressed_page(b"BT /F1 17 Tf 64 320 Td (AB) Tj ET", unicode_map=cmap)
    )
    for scheme in ("AES-128", "RC4-128", "AES-256", "AES-256-R5"):
        for suffix, password in [("", ""), ("-locked", "open-fixture")]:
            with PdfWriter(clone_from=plain) as writer:
                writer.encrypt(password, owner_password="test-only", algorithm=scheme)
                writer.write(folder / f"{scheme}{suffix}.pdf")


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=samples.__doc__)
    parser.add_argument("output", type=Path)
    samples(parser.parse_args().output)
