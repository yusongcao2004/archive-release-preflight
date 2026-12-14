"""Exercise the public commands on temporary release bundles."""

import csv
import hashlib
import io
from contextlib import redirect_stderr
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from unittest.mock import Mock, patch
import zipfile

from make_example import encode_pdf, pdf_stream


ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
DOCUMENT = "documents/preview.pdf"
EXAMPLE = WORK / "example.zip"


def run(*args):
    return subprocess.run(args, cwd=WORK, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=40)


def inspect(archive, directory, *extra):
    return run(sys.executable, ROOT / "inspect_bundle.py", archive,
               "--renders", directory, *extra)


def expect(condition, message):
    if not condition:
        raise AssertionError(message)


def has_finding(result, code, *details):
    for line in result.stdout.splitlines():
        if line.startswith(code + " ") and all(detail in line for detail in details):
            return True
    return False


def fixture():
    generator = ROOT / "tests" / "make_example.py"
    made = run(sys.executable, generator, EXAMPLE)
    expect(made.returncode == 0, made.stdout)
    digest = hashlib.sha256(EXAMPLE.read_bytes()).hexdigest()
    record = (ROOT / "release-record.md").read_text(encoding="utf-8")
    expect(digest in record, "example ZIP differs from the release record")
    with zipfile.ZipFile(EXAMPLE) as archive:
        expect(archive.namelist() == [DOCUMENT, "sharing.csv"], "wrong example members")
        expect(archive.testzip() is None, "corrupt example")
    existing = WORK / "keep this.zip"
    existing.write_bytes(b"keep this file")
    repeated = run(sys.executable, generator, existing)
    expect(repeated.returncode == 1 and existing.read_bytes() == b"keep this file",
           "generator overwrote the example")


def input_errors():
    renders = WORK / "input review"
    empty = WORK / "empty input.zip"
    empty.touch()
    for path in (empty, WORK / "missing file.zip"):
        result = inspect(path, renders)
        expect(result.returncode == 2 and has_finding(result, "input-error"), result.stdout)
    with patch.dict(os.environ, PATH=""):
        result = inspect(EXAMPLE, renders)
    expect(result.returncode == 2 and has_finding(result, "pdf-error", "Missing Poppler"),
           result.stdout)


def bundle(name, entries):
    path = WORK / (name + ".zip")
    with zipfile.ZipFile(path, "w") as archive:
        for member, content in entries:
            archive.writestr(member, content)
    return path


def filenames_and_scope():
    archive = bundle("extra", [
        ("unexpected.txt", b"delivery draft"),
        ("sharing.csv", b"path,scope\nunexpected.txt,public\n"),
    ])
    result = inspect(archive, WORK / "extra-review")
    expect(result.returncode == 1, result.stdout)
    expect(has_finding(result, "filename", "unexpected.txt"), result.stdout)
    expect(has_finding(result, "scope", "unexpected.txt"), result.stdout)


def incomplete_manifest():
    archive = bundle("bad-manifest", [("sharing.csv", b"path,scope\nmissing.pdf,restricted\n")])
    result = inspect(archive, WORK / "manifest-review")
    expect(result.returncode == 1 and has_finding(result, "manifest", "missing.pdf"), result.stdout)


def unreadable_manifest():
    for label, content in (
        ("bad-encoding", b"path,scope\nitem.pdf,\xff"),
        ("bad-csv", b'path,scope\n"item.pdf,restricted'),
        ("over-limit", b"x" * 65537),
    ):
        archive = bundle(label, [("sharing.csv", content)])
        result = inspect(archive, WORK / (label + "-pages"))
        expect(result.returncode == 2 and has_finding(result, "manifest-error"), result.stdout)


def conflicting_policy():
    empty = bundle("empty", [])
    for index, paths in enumerate((("main.pdf/part.pdf", "MAIN.PDF"),
                                   ("Sharing.csv/part.pdf",))):
        policy = WORK / ("policy-%d.csv" % index)
        policy.write_text("field,value\nblocked_term,hold\nallowed_scope,restricted\n"
                          + "".join("allowed_file," + path + "\n" for path in paths),
                          encoding="utf-8")
        result = inspect(empty, WORK / ("policy-pages-%d" % index), "--policy", policy)
        expect(result.returncode == 2 and "both a file and a directory" in result.stdout,
               result.stdout)


def policy_file_limit():
    empty = bundle("limit", [])
    for count, status in ((63, 1), (64, 2)):
        policy = WORK / ("limit-%d.csv" % count)
        policy.write_text("field,value\nblocked_term,hold\nallowed_scope,restricted\n"
                          + "".join("allowed_file,%d.pdf\n" % n for n in range(count)),
                          encoding="utf-8")
        result = inspect(empty, WORK / ("limit-pages-%d" % count), "--policy", policy)
        expect(result.returncode == status, result.stdout)


def zip_boundaries():
    sys.path.insert(0, str(ROOT))
    try:
        import inspect_bundle
    finally:
        sys.path.pop(0)

    # Exercise the metadata boundary without needing any optional ZIP codec.
    entry = zipfile.ZipInfo("documents/")
    archive = Mock()
    archive.infolist.return_value = [entry]
    for compression, flags in ((zipfile.ZIP_BZIP2, 0), (zipfile.ZIP_STORED, 1)):
        entry.compress_type = compression
        entry.flag_bits = flags
        try:
            inspect_bundle.inventory(archive, {DOCUMENT}, print)
        except ValueError as error:
            expect("unsupported ZIP member" in str(error), str(error))
        else:
            raise AssertionError("accepted an unsupported directory entry")

    archive.infolist.return_value = [zipfile.ZipInfo("")]
    codes = []
    inspect_bundle.inventory(archive, set(), lambda code, detail: codes.append(code))
    expect(codes == ["unsafe-member"], "empty member name was not reported")

    errors = io.StringIO()
    with patch.object(inspect_bundle, "check_bundle", side_effect=EOFError), \
            patch.object(sys, "argv", ["checker", "input.zip", "--renders", "pages"]), \
            redirect_stderr(errors):
        expect(inspect_bundle.main() == 2 and "unexpected end of input" in errors.getvalue(),
               "unexpected end of input was not reported")


def picture(png, pdf, number):
    """Prefer the delivered PNG pixels. With no Pillow, sample a separate gray render."""
    header = png.read_bytes()[:24]
    expect(header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR",
           "review output is not PNG")
    png_width, png_height = struct.unpack(">II", header[16:24])
    expect(png_width * 160 == png_height * 300, "review page has wrong proportions")
    try:
        from PIL import Image
    except ImportError:
        prefix = WORK / ("reference-%d" % number)
        rendered = run("pdftoppm", "-gray", "-r", "72", "-f", str(number), "-l",
                       str(number), "-singlefile", pdf, prefix)
        expect(rendered.returncode == 0, rendered.stdout)
        with prefix.with_suffix(".pgm").open("rb") as stream:
            expect(stream.readline().strip() == b"P5", "invalid grayscale reference")
            width, height = map(int, stream.readline().split())
            expect(stream.readline().strip() == b"255", "unexpected grayscale depth")
            return width, height, stream.read()
    with Image.open(png) as image:
        return image.width, image.height, image.convert("L").tobytes()


def shades(picture_data, box):
    width, height, pixels = picture_data
    expect(len(pixels) == width * height, "incomplete page raster")
    left, top, right, bottom = box
    for row in range(int(top * height / 160), int(bottom * height / 160)):
        start = row * width + int(left * width / 300)
        yield from pixels[start:row * width + int(right * width / 300)]


def covered_author_and_scan():
    output = WORK / "example-review"
    result = inspect(EXAMPLE, output)
    expect(result.returncode == 1 and "findings 4" in result.stdout.splitlines(), result.stdout)
    digest = hashlib.sha256(EXAMPLE.read_bytes()).hexdigest()
    expect("sha256 " + digest in result.stdout.splitlines(), result.stdout)
    for code, details in (("scope", ("public",)), ("metadata-term", ("Author", "INTERNAL SAMPLE")),
                          ("text-term", ("page=1", "INTERNAL SAMPLE")),
                          ("image-review", ("page=2",))):
        expect(has_finding(result, code, DOCUMENT, *details), result.stdout)
    pages = sorted((output / "pdf-1").glob("*.png"))
    expect([p.name for p in pages] == ["page-1.png", "page-2.png"], "missing or extra preview")
    pdf = WORK / "fixture.pdf"
    with zipfile.ZipFile(EXAMPLE) as archive:
        pdf.write_bytes(archive.read(DOCUMENT))
    boxes = run("pdftotext", "-f", "1", "-l", "1", "-tsv", pdf, "-")
    expect(boxes.returncode == 0, boxes.stdout)
    words = {row["text"]: row for row in csv.DictReader(boxes.stdout.splitlines(), delimiter="\t")
             if row["level"] == "5"}
    first = picture(pages[0], pdf, 1)
    for word in ("INTERNAL", "SAMPLE"):
        coords = words[word]
        x, y, w, h = (float(coords[key]) for key in ("left", "top", "width", "height"))
        box = x, y, x + w, y + h
        expect(max(shades(first, box)) == 0, "word can be seen inside its text bounding box")
    expect(min(shades(first, (260, 63, 270, 75))) >= 250, "missing white space beside bar")
    second = picture(pages[1], pdf, 2)
    expect(min(shades(second, (35, 34, 125, 59))) < 64, "raster stamp is missing")
    expect(min(shades(second, (0, 0, 12, 12))) >= 250, "unexpected raster margin")


def clean_release():
    pdf = encode_pdf([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 160] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        pdf_stream(b"BT /F1 14 Tf 22 82 Td (Ready for review) Tj ET"),
    ])
    archive = bundle("clean", [(DOCUMENT, pdf),
                              ("sharing.csv", b"path,scope\ndocuments/preview.pdf,restricted\n")])
    output = WORK / "clean-review"
    result = inspect(archive, output, "--policy", ROOT / "field-policy.csv")
    expect(result.returncode == 0 and "findings 0" in result.stdout.splitlines(), result.stdout)
    page = output / "pdf-1" / "page-1.png"
    expect(page.is_file(), "clean file did not render")
    before = page.read_bytes()
    repeated = inspect(archive, output)
    expect(repeated.returncode == 2 and page.read_bytes() == before,
           "existing review directory was reused")


def metadata_matching():
    pdf = encode_pdf([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 160] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        pdf_stream(br"BT /F1 14 Tf 22 82 Td (Caf\351) Tj ET"),
        br"<< /Title (Notes\nPublication status: review) /Draft#20Flag (yes) >>",
    ], info_object=6)
    archive = bundle("metadata", [("preview.pdf", pdf),
                                  ("sharing.csv", b"path,scope\npreview.pdf,restricted\n")])
    policy = WORK / "metadata.csv"
    policy.write_text("field,value\nallowed_file,preview.pdf\nallowed_scope,restricted\n"
                      "blocked_term,notes publication status\nblocked_term,draft flag\n"
                      "blocked_term,cafe\u0301\n", encoding="utf-8")
    result = inspect(archive, WORK / "metadata-review", "--policy", policy)
    lines = result.stdout.splitlines()
    expect(result.returncode == 1 and "findings 3" in lines, result.stdout)
    for code, term in (("metadata-term", "notes publication status"),
                       ("metadata-term", "draft flag"), ("text-term", "cafe\u0301")):
        expect(has_finding(result, code, term), result.stdout)


def incomplete_pdf_metadata():
    pdf = encode_pdf([
        b"<< /Type /Catalog /Pages 2 0 R /Metadata 4 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 160] /Resources << >> >>",
        pdf_stream(b"", b"/Type /Metadata /Subtype /XML"),
    ])
    archive = bundle("empty-metadata", [("documents/preview.pdf", pdf), ("sharing.csv",
                     b"path,scope\ndocuments/preview.pdf,restricted\n")])
    result = inspect(archive, WORK / "empty-metadata-review")
    expect(result.returncode == 2 and has_finding(result, "pdf-error", "metadata stream"), result.stdout)


def main():
    checks = [fixture, input_errors, filenames_and_scope, incomplete_manifest, unreadable_manifest,
              conflicting_policy, policy_file_limit, zip_boundaries]
    pdf_checks = [covered_author_and_scan, clean_release, metadata_matching, incomplete_pdf_metadata]
    missing = [tool for tool in ("pdfinfo", "pdftotext", "pdftoppm") if not shutil.which(tool)]
    skipped = 0
    if missing:
        print("SKIP: PDF rendering and extraction need " + ", ".join(missing))
        skipped = len(pdf_checks)
    else:
        checks.extend(pdf_checks)
    failed = 0
    for check in checks:
        try:
            check()
        except Exception as error:
            print("FAIL %s: %s" % (check.__name__, error))
            failed += 1
    print("%d passed, %d failed, %d skipped" % (len(checks) - failed, failed, skipped))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
