# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the source archive and wheel, then print their SHA-256 checksums."""

import hashlib
import sys
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTICES = (
    "LICENSE",
    "NOTICE.md",
    "native/deflate/COPYING",
    "native/poppler-data/COPYING",
    "native/poppler/COPYING",
    "native/poppler/COPYING3",
    "native/poppler/AUTHORS",
    "native/poppler/README-XPDF",
    "licenses/Poppler-ubuntu.txt",
    "licenses/UTF8-MIT.txt",
    "licenses/libdeflate-files.txt",
)
EXPRESSION = "(GPL-2.0-only OR GPL-3.0-only) AND MIT"
# A local PDF must never become a fixture just by landing in the test directory.
FIXTURES = {f"tests/fixtures/{name}.pdf" for name in ("plain", "blank", "corrupt", "unicode")} | {
    f"tests/fixtures/{scheme}{suffix}.pdf"
    for scheme in ("RC4-128", "AES-128", "AES-256", "AES-256-R5")
    for suffix in ("", "-locked")
}


def check_paths(paths):
    for path in paths:
        if any(
            p.startswith((".local", ".venv", ".deps"))
            or p in {".git", "__pycache__", "build", "dist", "..", "/", ".env"}
            for p in Path(path).parts
        ):
            raise ValueError(f"Private or unexpected path in release: {path}")


def required_sources():
    """Include new engine files, examples and measurements as the tree evolves."""
    yield from ("CMakeLists.txt", "pyproject.toml", "mkdocs.yml", "README.md", "CHANGELOG.md", *NOTICES)
    yield from FIXTURES
    for line in (ROOT / "native/poppler/sources.txt").read_text().splitlines():
        if line.strip():
            yield "native/poppler/" + line.strip()
    for folder in ("native", "src/inkskim", "docs", "benchmarks", "tests", "tools", "licenses"):
        for path in (ROOT / folder).rglob("*"):
            relative = path.relative_to(ROOT)
            if any(part == "__pycache__" or part.startswith(".") for part in relative.parts):
                continue
            if path.is_file() and path.suffix not in {".pyc", ".log"}:
                yield relative.as_posix()


def check_source(source):
    with tarfile.open(source, "r:gz") as archive:
        check_paths(archive.getnames())
        members = {}
        for member in archive:
            if member.isdir():
                continue
            _, sep, name = member.name.partition("/")
            if not member.isfile() or not sep or name in members:
                raise ValueError(f"Unexpected source entry: {member.name}")
            members[name] = member
        required = set(required_sources())
        if missing := required - members.keys():
            raise ValueError(f"Missing source files: {sorted(missing)}")
        extras = (
            members.keys()
            - required
            - {
                "PKG-INFO",
                ".gitattributes",
                ".gitignore",
                ".github/workflows/ci.yml",
                ".github/workflows/docs.yml",
                ".github/workflows/publish.yml",
                ".github/workflows/wheels.yml",
            }
        )
        if extras:
            raise ValueError(f"Unexpected source files: {sorted(extras)}")
        for name, member in members.items():
            if name.lower().endswith(".pdf") and name not in FIXTURES:
                raise ValueError(f"Unexpected PDF in release: {name}")
            if name != "PKG-INFO" and archive.extractfile(member).read() != (ROOT / name).read_bytes():
                raise ValueError(f"Source differs from checkout: {name}")
        return {name: archive.extractfile(members[name]).read() for name in NOTICES}


def check_wheel(wheel, originals):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        check_paths(names)
        if len(set(names)) != len(names):
            raise ValueError("Duplicate wheel entries")
        # auditwheel adds explicit ZIP directory entries. Accept just the
        # parents of real files and reject extra or nonempty directories.
        parents = {
            parent.as_posix() + "/"
            for name in names
            if not name.endswith("/")
            for parent in Path(name).parents
            if parent != Path(".")
        }
        for entry in archive.infolist():
            if entry.is_dir() and (entry.filename not in parents or entry.file_size):
                raise ValueError(f"Unexpected wheel directory: {entry.filename}")
        names = [p for p in names if not p.endswith("/")]
        (metadata,) = [p for p in names if p.endswith(".dist-info/METADATA")]
        if BytesParser().parsebytes(archive.read(metadata))["License-Expression"] != EXPRESSION:
            raise ValueError("Wheel license expression does not match the bundled software")
        package = {p for p in names if ".dist-info/" not in p}
        windows = wheel.name.rsplit("-", 1)[-1].startswith("win")
        binary = "inkskim/bin/pdftotext-batch" + (".exe" if windows else "")
        expected = {"inkskim/" + p for p in ("__init__.py", "__main__.py", "_reader.py", "py.typed")} | {
            binary
        }
        if package != expected:
            raise ValueError(f"Unexpected wheel contents: {package ^ expected}")
        info = metadata.rsplit("/", 1)[0]
        required = {f"{info}/{name}" for name in ("METADATA", "WHEEL", "RECORD", "entry_points.txt")}
        notices = {f"{info}/licenses/{name}" for name in originals}
        if unexpected := (set(names) - package - notices) ^ required:
            raise ValueError(f"Unexpected wheel metadata: {sorted(unexpected)}")
        for path in package:
            if path.endswith(".py") and archive.read(path) != (ROOT / "src" / path).read_bytes():
                raise ValueError(f"Wheel differs from checkout: {path}")
        worker = archive.getinfo(binary)
        if not windows and not ((worker.external_attr >> 16) & 0o111):
            raise ValueError("Wheel worker lacks execute permissions")
        for name, original in originals.items():
            entry = f"{info}/licenses/{name}"
            if entry not in names or not original or archive.read(entry) != original:
                raise ValueError(f"Missing or altered wheel notice: {name}")


def main(dist):
    (source,) = dist.glob("*.tar.gz")
    wheels = sorted(dist.glob("*.whl"))
    if not wheels:
        raise ValueError("No wheels found")
    originals = check_source(source)
    for wheel in wheels:
        check_wheel(wheel, originals)
    for path in (source, *wheels):
        print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name, sep="  ")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
