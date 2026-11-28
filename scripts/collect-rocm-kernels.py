"""Collect ROCm 10 Windows BLAS data from AMD's per-GPU wheels."""

from pathlib import Path, PurePosixPath
from shutil import copyfileobj
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


AMD_WHEEL_INDEX = "https://stable.repo.amd.com/rocm/whl-next/"


def collect(payload: Path, version: str, targets: list[str]) -> None:
    for target in targets:
        with TemporaryDirectory() as temporary:
            subprocess.run(
                [
                    sys.executable, "-m", "pip", "download", "--no-deps",
                    "--no-cache-dir", "--only-binary=:all:", "--index-url", AMD_WHEEL_INDEX,
                    "--dest", temporary, f"rocm-sdk-device-{target}=={version}",
                ],
                check=True,
            )
            wheel, = Path(temporary).glob("*.whl")
            with ZipFile(wheel) as archive:
                files = []
                for member in archive.infolist():
                    parts = PurePosixPath(member.filename).parts
                    if member.is_dir() or parts[0] != "_rocm_sdk_libraries":
                        continue
                    if parts[1:4] in (
                        ("bin", "rocblas", "library"), ("bin", "hipblaslt", "library"),
                    ):
                        files.append((member, Path("app", *parts[2:])))
                    elif parts[1:] == (".kpack", f"blas_lib_{target}.kpack"):
                        files.append((member, Path(*parts[1:])))

                if not any(path.parts[0] == ".kpack" for _, path in files):
                    raise ValueError(f"{wheel.name} has no BLAS kpack")
                if not any(path.parts[:3] == ("app", "rocblas", "library") for _, path in files):
                    raise ValueError(f"{wheel.name} has no rocBLAS Tensile data")

                for member, relative in files:
                    destination = payload / relative
                    if not destination.resolve().is_relative_to(payload.resolve()):
                        raise ValueError(f"Invalid wheel path: {member.filename}")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, destination.open("wb") as output:
                        copyfileobj(source, output)
                print(f"Collected {len(files)} BLAS files for {target}", flush=True)


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2], sys.argv[3].split(";"))
