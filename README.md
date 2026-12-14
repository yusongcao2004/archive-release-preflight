# Archive release preflight

English · [简体中文](README.zh-CN.md) · [Deutsch](README.de.md)

I use this offline checker to review the ZIP I plan to share. It checks filenames and declared sharing scopes against a policy, searches PDF metadata and page text for listed phrases, and renders each page so I can read it. The report includes the SHA-256 digest of the ZIP I inspected.

## Run the example

I tested these commands on macOS with Python 3.9 and 3.14. I run them from the repository root with Python 3 and the Poppler commands `pdfinfo`, `pdftotext` and `pdftoppm` on my command path. My version of `pdfinfo` supports `-custom`. The checker uses only the Python standard library and these three commands.

```sh
work=$(mktemp -d)
python3 -B tests/make_example.py "$work/example.zip"
rc=0
XDG_CACHE_HOME="$work/cache" python3 -B inspect_bundle.py "$work/example.zip" --renders "$work/pages" || rc=$?
printf 'Inspector exit %s. Page images are in %s/pages/pdf-1/\n' "$rc" "$work"
test "$rc" -eq 1
```

I expect four findings and exit 1. A black bar hides the words `INTERNAL SAMPLE` on page 1, but I can extract them from the page and read them in the PDF Author field. Page 2 has no extractable text. Its image shows a slip marked HOLD. The ZIP declares public sharing while the example policy allows only restricted sharing. I recorded the page review in [visual-review.md](visual-review.md) and the digest and decision in [release-record.md](release-record.md).

## Check another bundle

I keep [field-policy.csv](field-policy.csv) outside the ZIP. I use one `allowed_file` row per required PDF, one `blocked_term` row per phrase to find and one `allowed_scope` row per permitted scope. I include at least one of each. Filenames must match their relative paths exactly. When matching phrases I ignore case, collapse whitespace and accept equivalent Unicode spellings. In PDF document information I search the field labels as well as their values.

I keep each CSV at or below 64 KiB. I include a UTF-8 `sharing.csv` in the ZIP with the header `path,scope` and one row per payload file. I run the example's inspector command with my ZIP path, use `--policy` to select my policy and give `--renders` a new directory in an existing parent directory. The report tells me which PDF corresponds to each numbered directory of page images.

I use exit 0 for a completed check with no findings, exit 1 for findings that need review and exit 2 for an incomplete check. I treat a missing required file or declaration as a finding. If a supplied CSV cannot be read or a PDF check fails, I get exit 2 and use a new render directory for the retry. I use stored or deflated ZIP members and allow at most 64 members, 16 MiB for the ZIP, 16 MiB of member data in total and 20 pages per PDF. The sharing CSV takes one member slot, leaving room for at most 63 PDFs.

## Run the tests

```sh
tests/run.sh
```

I can set `PYTHON` to select an interpreter. The suite builds its own examples. To run the PDF checks I use Poppler with support for the `-tsv` option in `pdftotext`. If Pillow is installed, the tests sample the saved PNGs. Otherwise they sample a separate grayscale render. The suite reports skipped PDF checks when Poppler is missing.

## Limits

I still read every page image, including images on pages that also have selectable text. The checker has no OCR or redaction step. I can miss personal data outside my list of phrases, in attachments, annotations, earlier revisions or encoded metadata. I check live access separately because the sharing CSV only records a declaration.
