"""Check the exact ZIP intended for delivery against an external field policy."""

import argparse
import csv
import hashlib
import io
from pathlib import Path
import stat
import sys
import tempfile
import unicodedata
import zipfile
import zlib

from pdf_review import inspect_pdf


MIB = 1024 * 1024
MAX_MEMBERS = 64
MANIFEST = "sharing.csv"


def pairs(data, header):
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, []) != header:
        raise ValueError("expected CSV header " + ",".join(header))
    for line, row in enumerate(rows, start=2):
        if len(row) != 2 or not all(v and v == v.strip() and v.isprintable() for v in row):
            raise ValueError("expected two nonempty fields on record %d" % line)
        yield tuple(row)


def safe_path(name):
    parts = name.split("/")
    return (name.isprintable() and "\\" not in name and ":" not in name
            and all(part not in ("", ".", "..") for part in parts))


def path_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def load_policy(path):
    with path.open("rb") as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise ValueError("policy exceeds 64 KiB")
    rules = {key: set() for key in ("allowed_file", "blocked_term", "allowed_scope")}
    file_keys = set()
    for field, value in pairs(data, ["field", "value"]):
        if field not in rules or value in rules[field]:
            raise ValueError("unknown or repeated policy rule")
        if field == "allowed_file":
            key = path_key(value)
            if not safe_path(value) or not key.endswith(".pdf") or key in file_keys:
                raise ValueError("expected a unique relative PDF path in policy")
            file_keys.add(key)
        rules[field].add(value)
    if not all(rules.values()):
        raise ValueError("policy requires allowed_file, blocked_term and allowed_scope")
    if len(file_keys) + 1 > MAX_MEMBERS:
        raise ValueError("too many required PDFs to include sharing.csv in the ZIP")
    # Include the directory separator so a file and its descendants sort together.
    paths = sorted(key + "/" for key in file_keys | {MANIFEST})
    if any(following.startswith(path) for path, following in zip(paths, paths[1:])):
        raise ValueError("policy requires the same path as both a file and a directory")
    return rules


def inventory(archive, expected, report):
    entries = archive.infolist()
    if len(entries) > MAX_MEMBERS or sum(entry.file_size for entry in entries) > 16 * MIB:
        raise ValueError("ZIP exceeds 64 members or 16 MiB unpacked")
    directories = {str(parent) for name in expected for parent in Path(name).parents}
    seen = set()
    files = {}
    for entry in entries:
        raw = entry.orig_filename
        directory = raw.endswith("/")
        name = raw[:-1] if directory else raw
        kind = stat.S_IFMT(entry.external_attr >> 16)
        key = path_key(name)
        if (not safe_path(name) or key in seen or raw != entry.filename
                or kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                or (directory and entry.file_size != 0)):
            report("unsafe-member", "ambiguous path, duplicate or special member " + repr(raw))
            continue
        seen.add(key)
        if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("encrypted or unsupported ZIP member " + repr(raw))
        if directory:
            if name not in directories:
                report("filename", "unexpected directory " + repr(raw))
        else:
            files[name] = entry
    for name in sorted(set(files) - expected - {MANIFEST}):
        report("filename", "unexpected file " + repr(name))
    for name in sorted(expected - set(files)):
        report("filename", "missing file " + repr(name))
    return files


def check_sharing(archive, files, scopes, report):
    if MANIFEST not in files:
        report("manifest", "missing " + MANIFEST)
        return
    if files[MANIFEST].file_size > 65536:
        report("manifest-error", "sharing.csv exceeds 64 KiB")
        return
    declared = set()
    try:
        for name, scope in pairs(archive.read(files[MANIFEST]), ["path", "scope"]):
            if name in declared:
                report("manifest", "duplicate scope declaration for " + repr(name))
            declared.add(name)
            if scope not in scopes:
                report("scope", "%r declares %r" % (name, scope))
    except (ValueError, csv.Error) as error:
        report("manifest-error", str(error))
        return
    delivered = set(files) - {MANIFEST}
    for name in sorted(delivered - declared):
        report("manifest", "missing scope declaration for " + repr(name))
    for name in sorted(declared - delivered):
        report("manifest", "scope declared for absent payload " + repr(name))


def check_bundle(args):
    rules = load_policy(args.policy)
    with args.bundle.open("rb") as stream:
        data = stream.read(16 * MIB + 1)
    if len(data) > 16 * MIB:
        raise ValueError("ZIP exceeds 16 MiB")
    print("sha256 " + hashlib.sha256(data).hexdigest())
    counts = []

    def report(code, detail):
        counts.append(code)
        print(code + " " + detail)

    expected = rules["allowed_file"]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = inventory(archive, expected, report)
        check_sharing(archive, files, rules["allowed_scope"], report)
        args.renders.mkdir(mode=0o700, exist_ok=False)
        with tempfile.TemporaryDirectory() as work:
            for index, name in enumerate(sorted(expected.intersection(files)), start=1):
                pdf = Path(work) / "document.pdf"
                pdf.write_bytes(archive.read(files[name]))
                render_dir = args.renders / ("pdf-%d" % index)
                render_dir.mkdir()
                count, findings = inspect_pdf(pdf, render_dir, sorted(rules["blocked_term"]))
                print("document %r pages=%d renders=%s/" % (name, count, render_dir.name))
                for code, page, detail in findings:
                    where = " page=%d" % page if page is not None else ""
                    report(code, "%r%s %s" % (name, where, detail))
    print("findings %d" % len(counts))
    if "pdf-error" in counts or "manifest-error" in counts:
        return 2
    return int(bool(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--policy", type=Path, default=Path(__file__).with_name("field-policy.csv"))
    parser.add_argument("--renders", type=Path, required=True, help="new directory for page images")
    args = parser.parse_args()
    try:
        return check_bundle(args)
    except (ValueError, csv.Error, OSError, zipfile.BadZipFile, EOFError, RuntimeError, zlib.error) as error:
        print("input-error " + (str(error) or "unexpected end of input"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
