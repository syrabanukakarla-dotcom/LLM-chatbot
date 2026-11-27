import io
import unittest
import zipfile

from rag_app.extractors import extract_document


class DocumentExtractionTests(unittest.TestCase):
    @staticmethod
    def make_text_pdf() -> bytes:
        stream = b"BT /F1 12 Tf 72 220 Td (PDF extraction works.) Tj ET"
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] "
                b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
            ),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n"
            + stream
            + b"\nendstream",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for object_number, body in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(f"{object_number} 0 obj\n".encode())
            pdf.extend(body + b"\nendobj\n")

        xref_offset = len(pdf)
        pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
        for offset in offsets[1:]:
            pdf.extend(f"{offset:010d} 00000 n \n".encode())
        pdf.extend(
            b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"
            + f"{xref_offset}\n%%EOF\n".encode()
        )
        return bytes(pdf)

    def test_extracts_pdf_text_with_page_number(self) -> None:
        sections = extract_document("facts.pdf", self.make_text_pdf())

        self.assertIn("PDF extraction works.", sections[0]["text"])
        self.assertEqual(sections[0]["page"], 1)

    def test_extracts_plain_text_and_markdown(self) -> None:
        for filename in ("notes.txt", "notes.md"):
            with self.subTest(filename=filename):
                sections = extract_document(filename, b"First line\n\nSecond line")
                self.assertIn("First line", sections[0]["text"])
                self.assertIn("Second line", sections[0]["text"])

    def test_extracts_csv_rows(self) -> None:
        sections = extract_document("facts.csv", b"name,value\nanswer,42\n")

        self.assertIn("name | value", sections[0]["text"])
        self.assertIn("answer | 42", sections[0]["text"])

    def test_extracts_docx_paragraphs_and_tables(self) -> None:
        document_xml = (
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b"<w:body><w:p><w:r><w:t>Document heading</w:t></w:r></w:p>"
            b"<w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell A</w:t></w:r></w:p></w:tc>"
            b"<w:tc><w:p><w:r><w:t>cell B</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
            b"</w:body></w:document>"
        )
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as docx:
            docx.writestr("word/document.xml", document_xml)

        sections = extract_document("facts.docx", archive.getvalue())

        self.assertIn("Document heading", sections[0]["text"])
        self.assertIn("cell A | cell B", sections[0]["text"])


if __name__ == "__main__":
    unittest.main()
