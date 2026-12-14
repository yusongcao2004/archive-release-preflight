"""Build the example archive from invented text and pixels."""

import argparse
import io
from pathlib import Path
import zipfile


def scan_pixels():
    """Draw a grayscale slip with an entirely rasterized HOLD stamp."""
    width, height = 150, 80
    pixels = bytearray([255]) * (width * height)

    def rectangle(x, y, w, h, shade):
        for row in range(y, y + h):
            start = row * width + x
            pixels[start:start + w] = bytes([shade]) * w

    rectangle(10, 8, 130, 64, 45)
    rectangle(11, 9, 128, 62, 255)
    glyphs = (
        ("1001", "1001", "1111", "1001", "1001"),
        ("0110", "1001", "1001", "1001", "0110"),
        ("1000", "1000", "1000", "1000", "1111"),
        ("1110", "1001", "1001", "1001", "1110"),
    )
    for index, glyph in enumerate(glyphs):
        for row, pattern in enumerate(glyph):
            for col, bit in enumerate(pattern):
                if bit == "1":
                    rectangle(18 + index * 12 + col * 2, 18 + row * 2, 2, 2, 20)
    for y, length in ((39, 114), (48, 91), (57, 110)):
        rectangle(18, y, length, 2, 100)
    return bytes(pixels)


def pdf_stream(data, properties=b""):
    length = str(len(data)).encode("ascii")
    return b"<< /Length " + length + b" " + properties + b" >>\nstream\n" + data + b"\nendstream"


def example_pdf():
    page_one = (
        b"BT /F1 18 Tf 22 121 Td (Release preview) Tj ET\n"
        b"BT /F1 14 Tf 22 82 Td (Author:) Tj ET\n"
        b"BT /F1 14 Tf 100 82 Td (INTERNAL SAMPLE) Tj ET\n"
        b"0 g 94 73 160 28 re f\n"
    )
    page_two = b"q 300 0 0 160 0 0 cm /Scan Do Q\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 /MediaBox [0 0 300 160] >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /XObject << /Scan 8 0 R >> >> /Contents 7 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        pdf_stream(page_one),
        pdf_stream(page_two),
        pdf_stream(
            scan_pixels(),
            b"/Type /XObject /Subtype /Image /Width 150 /Height 80 "
            b"/ColorSpace /DeviceGray /BitsPerComponent 8",
        ),
        b"<< /Title (Release preview) /Author (INTERNAL SAMPLE) >>",
    ]
    return encode_pdf(objects, info_object=9)


def encode_pdf(objects, info_object=None):
    """Serialize a PDF object list whose first object is the catalog."""
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(("%d 0 obj\n" % number).encode("ascii"))
        output.write(body + b"\nendobj\n")
    xref_offset = output.tell()
    count = len(objects) + 1
    output.write(("xref\n0 %d\n0000000000 65535 f \n" % count).encode("ascii"))
    for offset in offsets:
        output.write(("%010d 00000 n \n" % offset).encode("ascii"))
    info_ref = "" if info_object is None else " /Info %d 0 R" % info_object
    trailer = "trailer\n<< /Size %d /Root 1 0 R%s >>\nstartxref\n%d\n%%%%EOF\n"
    output.write((trailer % (count, info_ref, xref_offset)).encode("ascii"))
    return output.getvalue()


def example_archive():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, content in (
            ("documents/preview.pdf", example_pdf()),
            ("sharing.csv", b"path,scope\ndocuments/preview.pdf,public\n"),
        ):
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    return data.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="path for a new ZIP file")
    args = parser.parse_args()
    archive = example_archive()
    try:
        with args.output.open("xb") as target:
            target.write(archive)
    except OSError as error:
        parser.exit(1, "Could not create ZIP: %s\n" % error.strerror)


if __name__ == "__main__":
    main()
