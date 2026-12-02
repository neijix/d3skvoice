#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Scan what is about to be published for anything about the owner: their private-terms list plus
generic signs of a local setup (machine paths, private addresses, personal e-mails, runner labels).

    uv run scan_release.py <path>... [--repo <dir>] [--terms <file>] [--gh-private <owner>]

A <path> is a folder (every file under it), an archive (.nupkg .snupkg .zip .whl .jar .vsix .tgz
.tar.gz .tar) read member by member, or any other file. An NSIS installer (its bytes carry the NSIS signature) is unpacked with `7z x` and each
file scanned as `<installer>!<member path>`, never its compressed bytes; no usable `7z` = exit 2. Binaries (DLL, PDB, EXE) are read as text
twice, UTF-8 and UTF-16LE, which is how .NET stores strings and a PDB its source paths.
The terms list is found like the git guard's: $AI_PRIVATE_TERMS_FILE (empty or `none` = no list),
else <code root>/.ai-root/private-terms.txt (code root = parent of --repo, default the current
repo), else ~/.private-terms. One term per line, case-insensitive; `re:` = extended regex.
--gh-private <owner> also flags the names of that owner's private GitHub repos (`gh repo list
--visibility private`), as whole words: a public package or README naming them leaks them.
A zip or tar the extension names that cannot be read (bad CRC, encrypted member, truncated or corrupt
stream, not an archive) = exit 2 naming it, never a traceback or a text scan. The zip archive and member
comments, a `dir/` zip entry that carries data, a tar member's link target and pax header values and a
.tgz/.tar.gz header's FNAME/FCOMMENT are scanned as text (`<archive>!<where>`). An NSIS installer's packed
files are read through 7z; its stub (PE resources) is not scanned. A file or member over 1 GB (SCAN_RELEASE_MAX_BYTES can only lower that) = exit 2.
Output: one `<file>[!<member>]: <rule>: <snippet>` line per hit (the term itself is not printed
for a list hit, only its line number in the list). Exit 0 clean, 1 hits, 2 usage error or anything the scan cannot read.
"""
from __future__ import annotations

import argparse
import io
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
import zlib
from pathlib import Path

ZIPS = (".nupkg", ".snupkg", ".zip", ".whl", ".jar", ".vsix", ".aar")
TARS = (".tgz", ".tar.gz", ".tar")
# Over the cap = exit 2, never a silent skip. SCAN_RELEASE_MAX_BYTES can only lower it (tests do).
DEFAULT_MAX_BYTES = 1_000_000_000


def _cap() -> int:
    raw = os.environ.get("SCAN_RELEASE_MAX_BYTES")
    try:
        return min(int(raw), DEFAULT_MAX_BYTES) if raw else DEFAULT_MAX_BYTES
    except ValueError:
        print(f"scan_release: SCAN_RELEASE_MAX_BYTES={raw!r} is not an integer - using {DEFAULT_MAX_BYTES}",
              file=sys.stderr)
        return DEFAULT_MAX_BYTES


MAX_BYTES = _cap()
# Split so this file (copied into a public repo, then scanned) does not itself carry the marker.
NSIS_MARKER = b"Nullsoft" + b"Inst"


class ScanError(Exception):
    """The scan cannot go on (exit 2)."""


def check_size(name: str, size: int) -> None:
    if size > MAX_BYTES:
        raise ScanError(f"scan_release: {name} is {size} bytes, over the {MAX_BYTES}-byte scan cap - "
                        "it was not scanned; split or trim it and rerun")
# Names docs and fixtures use for "some user": not the owner's.
PLACEHOLDER = r"(?!(?:me|you|user|username|name|example|runner|runneradmin|alice|bob|foo|Shared|Public|Default|<)\b)"
GENERIC: list[tuple[str, re.Pattern[str]]] = [
    ("machine-path", re.compile(r"(?:/Users/|/home/|\b[A-Za-z]:\\Users\\)" + PLACEHOLDER + r"[A-Za-z0-9._-]+", re.I)),
    # A source path baked into a DLL/PDB or a log: any drive-rooted path outside a CI runner's work dir.
    ("drive-path", re.compile(r"\b[A-Za-z]:[\\/](?!(?:a|_work|actions-runner|Windows|Program Files|Users)[\\/])[A-Za-z0-9._ -]+[\\/][A-Za-z0-9._-]+", re.I)),
    ("private-ip", re.compile(r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("private-host", re.compile(r"\b(?:[a-z0-9-]+\.)+(?:lan|internal|intranet|corp|home\.arpa)\b", re.I)),
    ("self-hosted-runner", re.compile(r"self-hosted\s*,\s*[A-Za-z0-9_-]+|Runner name:\s*'?[A-Za-z0-9_.-]+|Machine name:\s*'?[A-Za-z0-9_.-]+", re.I)),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com\b|example\.(?:com|org|net)\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
]
PRIVATE_REPOS: list[tuple[str, re.Pattern[str]]] = []


def find_list(repo: Path, explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit)
    env = os.environ.get("AI_PRIVATE_TERMS_FILE")
    if env is not None:
        return Path(env) if env not in ("", "none") and Path(env).is_file() else None
    try:
        top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        candidate = Path(top).parent / ".ai-root" / "private-terms.txt"
        if candidate.is_file():
            return candidate
    except (OSError, subprocess.CalledProcessError):
        pass
    home = Path.home() / ".private-terms"
    return home if home.is_file() else None


def load_terms(path: Path | None) -> list[tuple[int, re.Pattern[str]]]:
    if path is None:
        return []
    terms = []
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        pattern = line[3:] if line.startswith("re:") else re.escape(line)
        terms.append((number, re.compile(pattern, re.I)))
    return terms


def private_repo_names(owner: str) -> list[tuple[str, re.Pattern[str]]]:
    out = subprocess.run(["gh", "repo", "list", owner, "--visibility", "private", "-L", "1000",
                          "--json", "name", "-q", ".[].name"], capture_output=True, text=True, check=True)
    return [(name, re.compile(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", re.I))
            for name in out.stdout.split()]


def texts(data: bytes) -> list[str]:
    out = [data.decode("utf-8", errors="replace")]
    if b"\x00" in data[:4096] or len(data) % 2 == 0 and data.count(b"\x00") > len(data) // 8:
        out.append(data.decode("utf-16-le", errors="replace"))
        out.append(data[1:].decode("utf-16-le", errors="replace"))
    return out


def scan_bytes(name: str, data: bytes, terms, hits: list[str]) -> None:
    seen: set[str] = set()
    for text in texts(data):
        for repo, pattern in PRIVATE_REPOS:
            if pattern.search(text):
                key = f"{name}: private-repo: {repo}"
                if key not in seen:
                    seen.add(key)
                    hits.append(key)
        for number, pattern in terms:
            for match in pattern.finditer(text):
                key = f"{name}: private-terms list line {number}"
                if key not in seen:
                    seen.add(key)
                    hits.append(key)
        for rule, pattern in GENERIC:
            for match in pattern.finditer(text):
                snippet = match.group(0).strip()
                key = f"{name}: {rule}: {snippet}"
                if key not in seen:
                    seen.add(key)
                    hits.append(key)


def unreadable(name: str, error: Exception) -> ScanError:
    return ScanError(f"scan_release: {name} cannot be read as an archive ({error}) - it was not scanned; "
                     "repair or rebuild it and rerun")


READ_ERRORS = (zipfile.BadZipFile, tarfile.TarError, zlib.error, lzma.LZMAError, EOFError, OSError,
               NotImplementedError, RuntimeError, ValueError)


def gzip_extras(data: bytes) -> list[tuple[str, bytes]]:
    """The gzip header's FNAME and FCOMMENT: text the member reader never shows."""
    if data[:3] != b"\x1f\x8b\x08" or len(data) < 10:
        return []
    flags, pos, out = data[3], 10, []
    if flags & 4:
        pos += 2 + int.from_bytes(data[pos:pos + 2], "little")
    for bit, label in ((8, "gzip FNAME"), (16, "gzip FCOMMENT")):
        if flags & bit:
            end = data.find(b"\x00", pos)
            end = len(data) if end < 0 else end
            out.append((label, data[pos:end]))
            pos = end + 1
    return [(label, text) for label, text in out if text]


def zip_extras(archive: zipfile.ZipFile) -> list[tuple[str, bytes]]:
    """The zip archive comment and each member's comment."""
    out = [("zip comment", archive.comment)] if archive.comment else []
    return out + [(f"{info.filename} comment", info.comment) for info in archive.infolist() if info.comment]


def tar_extras(member: tarfile.TarInfo) -> list[tuple[str, bytes]]:
    """A tar member's link target and pax header values."""
    out = [(f"{member.name} linkname", member.linkname.encode("utf-8", "replace"))] if member.linkname else []
    return out + [(f"{member.name} pax {key}", str(value).encode("utf-8", "replace"))
                  for key, value in member.pax_headers.items()]


def scan_archive(name: str, data: bytes, terms, hits: list[str]) -> bool:
    """A zip or tar the extension names is read member by member; one that cannot be read is exit 2."""
    lower = name.lower()
    try:
        if lower.endswith(ZIPS):
            if not zipfile.is_zipfile(io.BytesIO(data)):
                raise zipfile.BadZipFile("not a zip file")
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for where, text in zip_extras(archive):
                    scan_bytes(f"{name}!{where}", text, terms, hits)
                for info in archive.infolist():
                    if info.is_dir() and not info.file_size:
                        continue
                    check_size(f"{name}!{info.filename}", info.file_size)
                    scan_member(f"{name}!{info.filename}", archive.read(info), terms, hits)
            return True
        if lower.endswith(TARS):
            if lower.endswith((".tgz", ".tar.gz")):
                for where, text in gzip_extras(data):
                    scan_bytes(f"{name}!{where}", text, terms, hits)
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                for member in archive.getmembers():
                    for where, text in tar_extras(member):
                        scan_bytes(f"{name}!{where}", text, terms, hits)
                    handle = archive.extractfile(member) if member.isfile() else None
                    if handle is not None:
                        check_size(f"{name}!{member.name}", member.size)
                        scan_member(f"{name}!{member.name}", handle.read(), terms, hits)
            return True
    except READ_ERRORS as error:
        raise unreadable(name, error) from error
    return False


def scan_installer(name: str, data: bytes, terms, hits: list[str]) -> bool:
    """An NSIS installer: its bytes are compressed (a real leak hides, noise looks like an e-mail),
    so unpack it with 7z and scan each file as `<name>!<member path>`; False when not NSIS."""
    if NSIS_MARKER not in data:
        return False
    tmp = Path(tempfile.mkdtemp(prefix="scan_release-"))
    try:
        src = tmp / "installer"
        src.write_bytes(data)
        out = tmp / "out"
        try:
            proc = subprocess.run(["7z", "x", f"-o{out}", str(src), "-y"], capture_output=True, text=True)
        except OSError as error:
            raise ScanError(f"scan_release: {name} is an NSIS installer and 7z is not usable ({error}) - "
                            "install p7zip (7z) and rerun") from error
        if proc.returncode != 0:
            raise ScanError(f"scan_release: 7z could not unpack {name} (exit {proc.returncode}) - "
                            "check the installer or the 7z install and rerun")
        for file in sorted(p for p in out.rglob("*") if p.is_file()):
            member = f"{name}!{file.relative_to(out).as_posix()}"
            check_size(member, file.stat().st_size)
            scan_member(member, file.read_bytes(), terms, hits)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return True


def scan_member(name: str, data: bytes, terms, hits: list[str]) -> None:
    if not scan_archive(name, data, terms, hits) and not scan_installer(name, data, terms, hits):
        scan_bytes(name, data, terms, hits)


def scan_path(path: Path, terms, hits: list[str]) -> None:
    files = sorted(p for p in path.rglob("*") if p.is_file() and ".git" not in p.parts) if path.is_dir() else [path]
    for file in files:
        check_size(str(file), file.stat().st_size)
        scan_member(str(file), file.read_bytes(), terms, hits)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--repo", default=".", help="repo whose code root holds .ai-root (default .)")
    parser.add_argument("--terms", help="terms list to use instead of the lookup")
    parser.add_argument("--gh-private", metavar="OWNER", help="also flag OWNER's private repo names")
    args = parser.parse_args(argv)
    missing = [p for p in args.paths if not Path(p).exists()]
    if missing:
        print(f"scan_release: not found: {', '.join(missing)}", file=sys.stderr)
        return 2
    list_path = find_list(Path(args.repo), args.terms)
    terms = load_terms(list_path)
    if not terms:
        print("scan_release: no private-terms list - generic checks only", file=sys.stderr)
    if args.gh_private:
        try:
            PRIVATE_REPOS.extend(private_repo_names(args.gh_private))
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"scan_release: gh repo list failed ({error}) - private repo names not checked", file=sys.stderr)
    hits: list[str] = []
    try:
        for p in args.paths:
            scan_path(Path(p), terms, hits)
    except ScanError as error:
        print(error, file=sys.stderr)
        return 2
    for hit in hits:
        print(hit)
    print(f"scan_release: {len(hits)} hit(s)" + (f" (list: {list_path})" if terms else ""), file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
