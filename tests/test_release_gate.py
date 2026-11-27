"""Exercise the actual release shell with a fake GitHub CLI and temporary files."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TAG = "v1.1.0"
BACKENDS = ("cpu", "cuda", "vulkan", "rocm")
FILES = tuple(
    f"llama-{TAG}-win-x64-{backend}-Setup.exe{suffix}"
    for backend in BACKENDS
    for suffix in ("", ".sha256")
)


def release_script():
    lines = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8").splitlines()
    start = lines.index("      - name: Publish GitHub Release")
    start = lines.index("        run: |", start) + 1
    result = []
    for line in lines[start:]:
        if line and not line.startswith("          "):
            break
        result.append(line[10:] if line else "")
    if not result:
        raise AssertionError("Release shell was not found")
    return "\n".join(result)


def bash_path():
    if os.name == "nt":
        git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git/bin/bash.exe"
        if git_bash.is_file():
            return str(git_bash)
    path = shutil.which("bash")
    if path is None:
        raise RuntimeError("bash is required for the release gate test")
    return path


class ReleaseGateTests(unittest.TestCase):
    def invoke_release(self, missing=None, prerelease=False):
        with tempfile.TemporaryDirectory(prefix="llama-release-gate-") as temp:
            root = Path(temp)
            dist = root / "dist"
            dist.mkdir()
            for name in FILES:
                if name != missing:
                    (dist / name).write_bytes(b"fixture")
            env = os.environ.copy()
            env.update(RELEASE_TAG=TAG, IS_PRERELEASE=str(prerelease).lower(),
                       GITHUB_SHA="abc123", GH_REPO="example/repo")
            fake_gh = 'gh() { printf "%s\\n" "$@" > release-args; }\n'
            completed = subprocess.run(
                [bash_path(), "-c", fake_gh + release_script()],
                cwd=root, env=env, capture_output=True, text=True, check=False,
            )
            args_file = root / "release-args"
            args = args_file.read_text(encoding="utf-8").splitlines() if args_file.exists() else None
            return completed, args

    def test_rejects_every_missing_installer_or_checksum(self):
        for missing in FILES:
            with self.subTest(missing=missing):
                result, args = self.invoke_release(missing=missing)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIsNone(args, "Release creation must not be attempted")

    def test_complete_stable_and_prerelease_include_all_assets(self):
        for prerelease in (False, True):
            with self.subTest(prerelease=prerelease):
                result, args = self.invoke_release(prerelease=prerelease)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(args[:3], ["release", "create", TAG])
                self.assertTrue(all("dist/" + name in args for name in FILES))
                self.assertEqual("--prerelease" in args, prerelease)


if __name__ == "__main__":
    unittest.main()
