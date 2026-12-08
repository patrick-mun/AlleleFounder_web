"""Tests de l'adaptateur local de stockage opaque."""

import tempfile
from pathlib import Path
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from allelefounder.evidence.storage import (
    EvidenceStorageError,
    FileSystemEvidenceStorage,
)


class EvidenceStorageTests(SimpleTestCase):
    def test_streams_to_an_opaque_key_and_returns_integrity_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            storage = FileSystemEvidenceStorage(Path(root))
            receipt = storage.store(
                upload=SimpleUploadedFile("visible.tsv", b"synthetic\n"),
                organization_id=uuid4(),
                study_id=uuid4(),
                source_id=uuid4(),
            )

            stored = Path(root).joinpath(*receipt.storage_key.split("/"))
            self.assertTrue(stored.is_file())
            self.assertEqual(receipt.size_bytes, 10)
            self.assertEqual(len(receipt.sha256), 64)
            self.assertNotIn("visible.tsv", receipt.storage_key)

    def test_rejects_keys_outside_the_managed_root(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            storage = FileSystemEvidenceStorage(Path(root))
            for unsafe_key in ("../outside", "/absolute", "bad\\key"):
                with (
                    self.subTest(unsafe_key=unsafe_key),
                    self.assertRaises(EvidenceStorageError),
                ):
                    storage.delete(unsafe_key)
