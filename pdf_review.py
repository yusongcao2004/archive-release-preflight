"""Inspect PDF metadata and page text, and save one preview per page."""

import os
import re
import resource
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path
from tempfile import TemporaryFile


MAX_PAGES = 20
MAX_OUTPUT = 8 * 1024 * 1024
PNG_HEADER = b"\x89PNG\r\n\x1a\n"


def _limit_output():
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    limit = MAX_OUTPUT if soft == resource.RLIM_INFINITY else min(soft, MAX_OUTPUT)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limit, hard))


def _run(args, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("PDF inspection exceeded 30 seconds")
    tool = args[0]
    with TemporaryFile() as output, TemporaryFile() as errors:
        try:
            result = subprocess.run(
                args, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                timeout=remaining, env=dict(os.environ, LC_ALL="C"),
                preexec_fn=_limit_output,
            )
        except subprocess.TimeoutExpired:
            raise ValueError(tool + " timed out") from None
        if result.returncode:
            raise ValueError(f"{tool} exited with status {result.returncode}")
        errors.seek(0)
        if re.search(rb"^(Syntax (?:Error|Warning)|I/O Error|Internal Error)\b",
                     errors.read(), re.MULTILINE):
            raise ValueError(tool + " reported a problem reading the PDF")
        if output.tell() >= MAX_OUTPUT:
            raise ValueError(tool + " reached the output limit")
        output.seek(0)
        return output.read()


def _matches(value, terms):
    def normalized(text):
        return " ".join(unicodedata.normalize("NFC", text).casefold().split())

    value = normalized(value)
    return [term for term in terms if normalized(term) in value]


def inspect_pdf(pdf: Path, render_dir: Path, terms: list):
    """Return (page count, [(code, page number or None, detail), ...])."""
    findings = []
    count = 0
    page = None
    for tool in ("pdfinfo", "pdftotext", "pdftoppm"):
        if not shutil.which(tool):
            return count, [("pdf-error", None, "Missing Poppler tool: " + tool)]

    deadline = time.monotonic() + 30
    filename = str(pdf.resolve())
    try:
        render_dir.mkdir(parents=True, exist_ok=True)
        if any(render_dir.iterdir()):
            raise ValueError("Preview directory must be empty")
        info = _run(["pdfinfo", "-enc", "UTF-8", filename], deadline)
        counts = re.findall(rb"^Pages:[ \t]*([0-9]+)[ \t]*$", info, re.MULTILINE)
        if not counts:
            raise ValueError("Missing PDF page count")
        count = int(counts[-1])
        if not 1 <= count <= MAX_PAGES:
            raise ValueError(f"PDF page count is outside 1 to {MAX_PAGES}")

        fields = _run(["pdfinfo", "-custom", "-enc", "UTF-8", filename], deadline).decode("utf-8")
        parts = re.split(r"^([^:\n]+):[ \t]*", fields, flags=re.MULTILINE)
        located = set()
        for name, value in zip(parts[1::2], parts[2::2]):
            for term in _matches(value, terms):
                label = name if name in {"Author", "Title", "Subject", "Keywords",
                                         "Creator", "Producer"} else "Document information"
                findings.append(("metadata-term", None, f"{label} contains {term!r}"))
                located.add(term)
        # A custom key or a continuation such as "Status: draft" also contains text.
        # pdfinfo displays both with a colon, so check the full listing too.
        for term in _matches(fields, (term for term in terms if term not in located)):
            findings.append(("metadata-term", None, f"Document information contains {term!r}"))
        xmp = _run(["pdfinfo", "-meta", filename], deadline).decode("utf-8-sig")
        stream_flags = re.findall(rb"^Metadata Stream:[ \t]*(yes|no)[ \t]*$", info, re.MULTILINE)
        if stream_flags[-1:] == [b"yes"] and not xmp.rstrip().endswith(">"):
            raise ValueError("Incomplete PDF metadata stream from pdfinfo")
        for term in _matches(xmp, terms):
            findings.append(("metadata-term", None, f"XMP contains {term!r}"))

        for page in range(1, count + 1):
            select_page = ["-f", str(page), "-l", str(page)]
            content = _run(["pdftotext", *select_page, "-enc", "UTF-8",
                            "-nopgbrk", filename, "-"], deadline).decode("utf-8")
            if not content.strip():
                findings.append(("image-review", page, "No extractable text; inspect the preview"))
            for term in _matches(content, terms):
                findings.append(("text-term", page, f"Extracted text contains {term!r}"))
            image = _run(["pdftoppm", *select_page, "-singlefile", "-scale-to", "1200",
                          "-png", filename], deadline)
            if not image.startswith(PNG_HEADER):
                raise ValueError("Renderer did not return a PNG")
            with (render_dir / f"page-{page}.png").open("xb") as preview:
                preview.write(image)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # A local path may appear in an operating system exception.
        detail = error.strerror if isinstance(error, OSError) else str(error)
        findings.append(("pdf-error", page, detail or "PDF inspection failed"))
    return count, findings
