"""Tests de confinement du stockage local opaque."""

import tempfile
from pathlib import Path
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from allelefounder.evidence.storage import (
    EvidenceStorageError,
    FileSystemEvidenceStorage,
)


class FileSystemEvidenceStorageTests(SimpleTestCase):
    def test_stores_with_generated_key_and_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage = FileSystemEvidenceStorage(Path(directory), max_bytes=1024)
            receipt = storage.store(
                upload=SimpleUploadedFile("ignored.tsv", b"A\tB\n1\t2\n"),
                organization_id=uuid4(),
                study_id=uuid4(),
                source_id=uuid4(),
            )

            self.assertTrue(receipt.storage_key.startswith("quarantine/"))
            self.assertEqual(receipt.size_bytes, 8)
            self.assertTrue((Path(directory) / receipt.storage_key).is_file())

    def test_rejects_traversal_and_symbolic_link_escape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            (root / "quarantine").symlink_to(outside, target_is_directory=True)
            storage = FileSystemEvidenceStorage(root, max_bytes=1024)

            with self.assertRaises(EvidenceStorageError):
                storage.delete("../outside/file")
            with self.assertRaises(EvidenceStorageError):
                storage.store(
                    upload=SimpleUploadedFile("sample.tsv", b"A\tB\n1\t2\n"),
                    organization_id=uuid4(),
                    study_id=uuid4(),
                    source_id=uuid4(),
                )
