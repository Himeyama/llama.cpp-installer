"""Exercise the actual release shell with a fake GitHub CLI and temporary files."""

import hashlib
import os
import json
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
    def invoke_release(self, missing=None, prerelease=False, resume=False, draft=None, corrupt=None):
        with tempfile.TemporaryDirectory(prefix="llama-release-gate-") as temp:
            root = Path(temp)
            dist = root / "dist"
            dist.mkdir()
            for name in FILES:
                if name != missing:
                    if name.endswith(".sha256"):
                        digest = hashlib.sha256(b"fixture").hexdigest()
                        (dist / name).write_text(f"{digest}  {name[:-7]}\n", encoding="ascii")
                    else:
                        (dist / name).write_bytes(b"corrupt" if name == corrupt else b"fixture")
            env = os.environ.copy()
            env.update(RELEASE_TAG=TAG, IS_PRERELEASE=str(prerelease).lower(),
                       RESUME_DRAFT=str(resume).lower(), TEST_DRAFT=json.dumps(draft),
                       UPSTREAM_COMMIT="a" * 40, GITHUB_SHA="abc123", GH_REPO="example/repo")
            fake_gh = r'''
if [[ -n "${LLAMA_TEST_JQ_DIR:-}" ]]; then
  export PATH="$(cygpath -u "$LLAMA_TEST_JQ_DIR"):$PATH"
fi
gh() {
  if [[ "$1" == api ]]; then printf '%s\n' "$TEST_DRAFT"; return 0; fi
  printf "%s\n" "$@" >> release-args
}
'''
            (root / "release.sh").write_text(fake_gh + "\n" + release_script(), encoding="utf-8")
            completed = subprocess.run(
                [bash_path(), "release.sh"],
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

    def test_rejects_incorrect_checksum(self):
        result, args = self.invoke_release(corrupt=FILES[-2])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Checksum mismatch", result.stderr)
        self.assertIsNone(args)

    def test_complete_stable_release_includes_all_assets(self):
        result, args = self.invoke_release()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(args[:3], ["release", "create", TAG])
        self.assertEqual(args[args.index("--title") + 1], TAG)
        self.assertIn("https://github.com/ggml-org/llama.cpp/commit/" + "a" * 40, "\n".join(args))
        self.assertTrue(all("dist/" + name in args for name in FILES))

    def test_rejects_prerelease_publication(self):
        result, args = self.invoke_release(prerelease=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Only stable releases can be published", result.stderr)
        self.assertIsNone(args)

    def test_resumes_only_a_managed_draft(self):
        draft = {"draft": True, "author": {"login": "github-actions[bot]"},
                 "name": f"llama.cpp {TAG} (Windows x64)",
                 "body": f"CPU, CUDA, Vulkan and ROCm installers built from [llama.cpp {TAG}](https://example.com)."}
        result, args = self.invoke_release(resume=True, draft=draft)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(args[:3], ["release", "upload", TAG])
        self.assertTrue(all("dist/" + name in args for name in FILES))
        self.assertIn("--clobber", args)
        self.assertEqual(args[args.index("edit") - 1:args.index("edit") + 5],
                         ["release", "edit", TAG, "--title", TAG, "--notes"])
        self.assertEqual(args[-2:], ["--draft=false", "--prerelease=false"])
        draft["author"]["login"] = "someone-else"
        result, args = self.invoke_release(resume=True, draft=draft)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(args, "Unmanaged drafts must not be changed")


if __name__ == "__main__":
    unittest.main()
