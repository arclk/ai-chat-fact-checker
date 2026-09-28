def make_pdf(pages: list[str]) -> bytes:
    """Crea un PDF minimale valido con una riga di testo per ogni riga delle pagine"""
    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    catalog_id = add(b"")  # placeholder
    pages_id = add(b"")  # placeholder
    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids = []
    for text in pages:
        lines = []
        for i, line in enumerate(text.splitlines()):
            safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            lines.append(f"BT /F1 11 Tf 50 {780 - i * 14} Td ({safe}) Tj ET")
        stream = "\n".join(lines).encode("latin-1")
        content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_ids.append(add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
            % (pages_id, font_id, content_id)
        ))

    objects[catalog_id - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id
    kids = b" ".join(b"%d 0 R" % pid for pid in page_ids)
    objects[pages_id - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(page_ids))

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, catalog_id, xref
    )
    return bytes(out)


def make_png(width: int = 160, height: int = 100, gray: int = 180) -> bytes:
    """Immagine PNG in tinta unita: tonalità diverse danno immagini diverse"""
    import pymupdf

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.clear_with(gray)
    return pix.tobytes("png")


def make_pdf_with_images(pages: list[list[str | bytes]]) -> bytes:
    """PDF con testo e immagini: per ogni pagina righe di testo (str) e immagini
    PNG (bytes), disposte dall'alto verso il basso nell'ordine dato"""
    import pymupdf

    doc = pymupdf.open()
    for items in pages:
        page = doc.new_page()
        y = 72
        for item in items:
            if isinstance(item, str):
                page.insert_text((50, y), item, fontsize=11)
                y += 24
            else:
                page.insert_image(pymupdf.Rect(50, y, 290, y + 120), stream=item)
                y += 140
    return doc.tobytes()
