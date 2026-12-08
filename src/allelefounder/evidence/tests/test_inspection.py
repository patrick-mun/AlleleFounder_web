"""Tests des contrôles techniques appliqués avant stockage."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from allelefounder.evidence.inspection import (
    EvidenceInspectionError,
    inspect_uploaded_evidence,
)


class EvidenceInspectionTests(SimpleTestCase):
    def test_accepts_a_delimited_utf8_source_without_small_size_limit(self) -> None:
        upload = SimpleUploadedFile(
            "synthetic.tsv",
            b"sample\tmarker\nSYNTH-01\trs1\n",
            content_type="text/tab-separated-values",
        )

        result = inspect_uploaded_evidence(upload)

        self.assertEqual(result.display_name, "synthetic.tsv")
        self.assertEqual(upload.tell(), 0)

    def test_rejects_a_path_or_binary_content(self) -> None:
        for name, content in (
            ("bad\\source.tsv", b"sample\tmarker\n"),
            ("source.tsv", b"sample\x00marker\n"),
        ):
            with self.subTest(name=name), self.assertRaises(EvidenceInspectionError):
                inspect_uploaded_evidence(
                    SimpleUploadedFile(name, content, content_type="text/plain")
                )

    def test_rejects_empty_forbidden_extension_and_invalid_utf8(self) -> None:
        invalid_uploads = (
            (
                SimpleUploadedFile(
                    "empty.tsv", b"", content_type="text/tab-separated-values"
                ),
                "EMPTY_FILE",
            ),
            (
                SimpleUploadedFile(
                    "synthetic.exe",
                    b"sample\tmarker\n",
                    content_type="application/octet-stream",
                ),
                "UNSUPPORTED_EXTENSION",
            ),
            (
                SimpleUploadedFile(
                    "invalid-encoding.tsv",
                    b"sample\tmarker\nSYNTH-01\t\xff\n",
                    content_type="text/tab-separated-values",
                ),
                "INVALID_UTF8",
            ),
        )

        for upload, expected_code in invalid_uploads:
            with (
                self.subTest(expected_code=expected_code),
                self.assertRaises(EvidenceInspectionError) as raised,
            ):
                inspect_uploaded_evidence(upload)

            self.assertEqual(raised.exception.code, expected_code)
