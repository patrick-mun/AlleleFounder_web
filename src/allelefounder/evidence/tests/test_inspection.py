"""Tests des contrôles techniques qui précèdent tout stockage."""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from allelefounder.evidence.inspection import (
    EvidenceInspectionError,
    inspect_uploaded_evidence,
)


class RawUpload(BytesIO):
    def __init__(self, name: str, content: bytes) -> None:
        super().__init__(content)
        self.name = name
        self.size = len(content)
        self.content_type = "text/tab-separated-values"


@override_settings(
    EVIDENCE_MAX_UPLOAD_BYTES=1024,
    EVIDENCE_ALLOWED_EXTENSIONS=frozenset({".csv", ".tsv", ".txt"}),
)
class EvidenceInspectionTests(SimpleTestCase):
    def test_accepts_small_utf8_delimited_text(self) -> None:
        upload = SimpleUploadedFile(
            "SAMPLE-01.tsv", b"SAMPLE_ID\tVALUE\nSAMPLE-01\tA/G\n"
        )

        result = inspect_uploaded_evidence(upload)

        self.assertEqual(result.display_name, "SAMPLE-01.tsv")
        self.assertEqual(result.detected_format, "DELIMITED_TEXT")

    def test_rejects_empty_malformed_binary_and_unsafe_names(self) -> None:
        cases = (
            SimpleUploadedFile("empty.tsv", b""),
            SimpleUploadedFile("single.tsv", b"header\n"),
            SimpleUploadedFile("binary.tsv", b"A\tB\n\x00\x01\n"),
            SimpleUploadedFile("image.tsv", b"A\tB\n1\t2\n", content_type="image/jpeg"),
            RawUpload("../escape.tsv", b"A\tB\n1\t2\n"),
        )

        for upload in cases:
            with (
                self.subTest(name=upload.name),
                self.assertRaises(EvidenceInspectionError),
            ):
                inspect_uploaded_evidence(upload)
