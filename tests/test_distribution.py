# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that omissions and private inputs stop the release check."""

import sys
import tarfile
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
    import check_dist


class DistributionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.notices = {name: name.encode() for name in check_dist.NOTICES}

    def test_source_inventory_and_unexpected_input(self):
        new_header = "native/new_header.h"
        with patch.object(check_dist, "ROOT", self.root):
            sources = self.root / "native/poppler/sources.txt"
            sources.parent.mkdir(parents=True)
            sources.write_text("poppler/XRef.cc\n")
            (self.root / new_header).touch()
            required = set(check_dist.required_sources())
            for name in required:
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    path.write_bytes(self.notices.get(name, b""))
            self.assertIn(new_header, required)
            self.assertIn("native/poppler/poppler/XRef.cc", required)
            path = self.root / "test.tar.gz"
            unexpected = "tests/fixtures/private.PDF"
            for names in (
                required,
                required - {new_header},
                required | {"extra.pdf"},
                required | {".env"},
                required | {unexpected},
            ):
                if unexpected in names:
                    (self.root / unexpected).touch()
                with tarfile.open(path, "w:gz") as archive:
                    for name in names:
                        member = tarfile.TarInfo("project/" + name)
                        data = (self.root / name).read_bytes() if name in required else b""
                        member.size = len(data)
                        archive.addfile(member, BytesIO(data))
                if names == required:
                    self.assertEqual(check_dist.check_source(path), self.notices)
                    (self.root / new_header).write_bytes(b"changed")
                    with self.assertRaisesRegex(ValueError, "differs from checkout"):
                        check_dist.check_source(path)
                    (self.root / new_header).write_bytes(b"")
                elif unexpected in names:
                    with self.assertRaisesRegex(ValueError, "Unexpected PDF"):
                        check_dist.check_source(path)
                else:
                    with self.assertRaises(ValueError):
                        check_dist.check_source(path)

    def test_complete_license_text_in_wheel(self):
        path = self.root / "test.whl"
        for missing in (None, *check_dist.NOTICES, "license metadata"):
            with zipfile.ZipFile(path, "w") as wheel:
                license_id = (
                    "GPL-2.0-or-later" if missing == "license metadata" else check_dist.EXPRESSION
                )
                wheel.writestr("inkskim.dist-info/METADATA", f"License-Expression: {license_id}\n")
                for name in ("WHEEL", "RECORD", "entry_points.txt"):
                    wheel.writestr("inkskim.dist-info/" + name, b"")
                for name in ("__init__.py", "__main__.py", "_reader.py", "py.typed"):
                    wheel.write(ROOT / "src/inkskim" / name, "inkskim/" + name)
                worker = zipfile.ZipInfo("inkskim/bin/pdftotext-batch")
                worker.external_attr = 0o755 << 16
                wheel.writestr(worker, b"")
                for name, text in self.notices.items():
                    if name != missing:
                        wheel.writestr("inkskim.dist-info/licenses/" + name, text)
            if missing is None:
                check_dist.check_wheel(path, self.notices)
                with self.assertRaisesRegex(ValueError, "altered wheel notice"):
                    check_dist.check_wheel(path, {**self.notices, "NOTICE.md": b"changed"})
                with zipfile.ZipFile(path, "a") as wheel:
                    wheel.writestr("inkskim.dist-info/private.pdf", b"unexpected")
                with self.assertRaisesRegex(ValueError, "Unexpected wheel metadata"):
                    check_dist.check_wheel(path, self.notices)
            else:
                with self.assertRaisesRegex(
                    ValueError, "license expression" if missing == "license metadata" else missing
                ):
                    check_dist.check_wheel(path, self.notices)
