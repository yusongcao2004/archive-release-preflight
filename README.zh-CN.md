# Archive release preflight

[English](README.md) · 简体中文 · [Deutsch](README.de.md)

我用这个离线检查器来审查我打算分享的 ZIP。它根据一份策略检查文件名和声明的共享范围，在 PDF 元数据和页面文字里搜索列出的短语，并把每一页渲染出来供我阅读。报告里包含我检查的那个 ZIP 的 SHA-256 摘要。

## 运行示例

我在 macOS 上用 Python 3.9 和 3.14 测试过这些命令。我在仓库根目录运行它们，命令路径上要有 Python 3 和 Poppler 的 `pdfinfo`、`pdftotext`、`pdftoppm` 三个命令。我的 `pdfinfo` 版本支持 `-custom`。检查器只用 Python 标准库和这三个命令。

```sh
work=$(mktemp -d)
python3 -B tests/make_example.py "$work/example.zip"
rc=0
XDG_CACHE_HOME="$work/cache" python3 -B inspect_bundle.py "$work/example.zip" --renders "$work/pages" || rc=$?
printf 'Inspector exit %s. Page images are in %s/pages/pdf-1/\n' "$rc" "$work"
test "$rc" -eq 1
```

我期望得到四条发现，退出码为 1。第 1 页上有一条黑条遮住了 `INTERNAL SAMPLE` 这几个词，但我能从页面里把它们提取出来，也能在 PDF 的 Author 字段里读到。第 2 页没有可提取的文字。它的图片上是一张标着 HOLD 的单据。ZIP 声明的是公开共享，而示例策略只允许受限共享。我把页面审查记录在 [visual-review.md](visual-review.md) 里，把摘要和决定记录在 [release-record.md](release-record.md) 里。

## 检查另一个包

我把 [field-policy.csv](field-policy.csv) 放在 ZIP 外面。每个必需的 PDF 我用一行 `allowed_file`，每个要查找的短语用一行 `blocked_term`，每个允许的范围用一行 `allowed_scope`。每种至少写一行。文件名必须和它们的相对路径完全一致。匹配短语时，我忽略大小写、合并空白，并接受等价的 Unicode 写法。在 PDF 文档信息里，我既搜索字段的值，也搜索字段的标签。

我让每个 CSV 不超过 64 KiB。我在 ZIP 里放一个 UTF-8 的 `sharing.csv`，表头为 `path,scope`，每个载荷文件一行。我用示例里的检查命令，换上我的 ZIP 路径，用 `--policy` 选择我的策略，并给 `--renders` 一个新目录，这个目录的父目录要已经存在。报告会告诉我每个编号的页面图片目录对应哪个 PDF。

完成检查且没有发现时我用退出码 0，有需要审查的发现时用 1，检查未完成时用 2。缺少必需文件或声明我当作一条发现处理。如果提供的 CSV 读不了，或者某项 PDF 检查失败，我会得到退出码 2，重试时要用一个新的渲染目录。我使用 stored 或 deflated 方式的 ZIP 成员，最多允许 64 个成员，ZIP 本身最大 16 MiB，成员数据总共最多 16 MiB，每个 PDF 最多 20 页。共享 CSV 占一个成员名额，所以最多还能放 63 个 PDF。

## 运行测试

```sh
tests/run.sh
```

我可以设置 `PYTHON` 来选择解释器。测试套件会自己构建示例。要运行 PDF 检查，我用的 Poppler 需要 `pdftotext` 支持 `-tsv` 选项。如果装了 Pillow，测试会对保存下来的 PNG 取样。否则它们会对另外渲染的一份灰度图取样。缺少 Poppler 时，测试套件会报告跳过的 PDF 检查。

## 局限

我仍然会看每一张页面图片，包括那些同时有可选中文字的页面上的图片。检查器没有 OCR 或涂黑步骤。我列出的短语以外的个人数据，以及附件、批注、早期修订版本或编码过的元数据里的个人数据，我都可能漏掉。实际的访问权限我会另外检查，因为共享 CSV 只记录一份声明。
