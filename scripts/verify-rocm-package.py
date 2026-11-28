"""Verify the manifest and embedded archive of the HSIS v0.11.2 ROCm installer."""

import hashlib
import json
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory


def verify(setup: Path, payload: Path, seven_zip: str) -> None:
    checksum = setup.with_suffix(setup.suffix + ".sha256").read_text().strip()
    with setup.open("rb") as executable:
        digest = hashlib.file_digest(executable, "sha256").hexdigest()
        if checksum != f"{digest}  {setup.name}":
            raise ValueError("Installer SHA-256 sidecar does not match")

        footer = executable.seek(-32, 2)
        magic, bundle_size, payload_size, mode = struct.unpack("<8sqqq", executable.read(32))
        if magic != b"HSISPKG3" or mode != 0 or not 0 < bundle_size < footer:
            raise ValueError("Invalid HSIS installer footer")
        if bundle_size + payload_size != footer:
            raise ValueError("Invalid HSIS payload range")

        executable.seek(bundle_size)
        magic, manifest_size = struct.unpack("<8sI", executable.read(12))
        if magic not in (b"HSIS7Z01", b"HSIS7Z02") or not 0 < manifest_size < payload_size - 12:
            raise ValueError("Invalid HSIS payload header")
        files = json.loads(executable.read(manifest_size))["Files"]
        expected = {
            PureWindowsPath("app", *file.relative_to(payload).parts)
            for file in payload.rglob("*")
            if file.is_file()
        }
        destinations = {PureWindowsPath(file["Destination"]) for file in files}
        if len(destinations) != len(files) or destinations != expected:
            raise ValueError(
                f"Payload manifest mismatch: missing={expected - destinations}, "
                f"unexpected={destinations - expected}"
            )

        with TemporaryDirectory() as temporary:
            archive = Path(temporary) / "payload.7z"
            remaining = footer - executable.tell()
            with archive.open("wb") as output:
                while remaining:
                    block = executable.read(min(8 * 1024 * 1024, remaining))
                    if not block:
                        raise ValueError("Truncated HSIS archive")
                    output.write(block)
                    remaining -= len(block)
            subprocess.run([seven_zip, "t", str(archive)], check=True)
            listing = subprocess.check_output(
                [seven_zip, "l", "-slt", "-ba", str(archive)], text=True, encoding="utf-8"
            )
            archived = {
                PureWindowsPath(line.removeprefix("Path = "))
                for line in listing.splitlines()
                if line.startswith("Path = ") and line != "Path = files"
            }
            stored = {
                PureWindowsPath(file["Entry"]) for file in files if not file.get("RuntimePath")
            }
            if archived != stored:
                raise ValueError("Embedded archive file list does not match the HSIS manifest")
        print(f"Verified installer SHA-256, archive integrity, and {len(files)} payload files")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
