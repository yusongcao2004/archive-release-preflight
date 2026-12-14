# Read the rendered pages

I match the ZIP digest and the PDF path in the report to my release record. For each PDF I compare the reported page count with the numbered PNGs, then open every PNG in order. A missing or unreadable image leaves the review open.

| Page in the example | What I can see | What the file reveals |
| --- | --- | --- |
| 1 | “Release preview” and “Author:” beside a solid black rectangle. No letters show through the rectangle. | The text extractor still reads the covered phrase `INTERNAL SAMPLE`. The PDF Author field also contains it. |
| 2 | A bordered slip with a pixelated HOLD stamp and three gray lines. | Text extraction returns no words. I have to read the stamp from the image. |

For another delivery I record the PDF path, page number and visible details that affect release. I check margins, stamps, images and overlays, including on pages that contain ordinary text. If a preview is too small to read, I open the original page locally at higher magnification. After editing a document I rebuild the ZIP and review the new digest and page images.
