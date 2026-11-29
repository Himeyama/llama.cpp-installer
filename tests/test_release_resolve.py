"""Exercise release selection using fixture API responses and the real shell/jq."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_release_gate import ROOT, bash_path


def resolve_script():
    lines = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8").splitlines()
    start = lines.index("      - name: Resolve upstream release")
    start = lines.index("        run: |", start) + 1
    result = []
    for line in lines[start:]:
        if line and not line.startswith("          "):
            break
        result.append(line[10:] if line else "")
    if not result:
        raise AssertionError("Release selection shell was not found")
    return "\n".join(result)


FAKE_GH = r'''
if [[ -n "${LLAMA_TEST_JQ_DIR:-}" ]]; then
  export PATH="$(cygpath -u "$LLAMA_TEST_JQ_DIR"):$PATH"
fi
gh() {
  if [[ "$1" != api ]]; then return 2; fi
  if [[ "$2" == --paginate && "$3" == "repos/example/repo/releases?per_page=100" ]]; then jq -c '.[]' <<< "$TEST_OWN"; return 0; fi
  if [[ "$2" == --paginate && "$3" == "repos/ggml-org/llama.cpp/releases?per_page=100" ]]; then printf '%s\n' "$TEST_UPSTREAM"; return 0; fi
  if [[ "$2" == "repos/ggml-org/llama.cpp/releases/latest" ]]; then printf '%s\n' "$TEST_LATEST"; return 0; fi
  if [[ "$2" == repos/ggml-org/llama.cpp/releases/tags/* ]]; then
    if [[ "${3:-}" == --jq ]]; then printf '%s\n' "$TEST_BASELINE"; else printf '%s\n' "$TEST_REQUESTED"; fi
    return 0
  fi
  if [[ "$2" == repos/ggml-org/llama.cpp/commits/* ]]; then printf '%040d\n' 1; return 0; fi
  echo "Unexpected gh invocation: $*" >&2
  return 3
}
'''


class ReleaseResolveTests(unittest.TestCase):
    def resolve(self, own, event, requested="", upstream=(), requested_prerelease=False, error=None):
        env = os.environ.copy()
        env.update(
            GITHUB_REPOSITORY="example/repo", GITHUB_OUTPUT="output.txt",
            EVENT_NAME=event, REQUESTED_TAG=requested, TEST_OWN=json.dumps(own),
            TEST_BASELINE="2026-11-26T09:16:47Z",
            TEST_LATEST=json.dumps({"tag_name": "v1.1.0", "prerelease": False,
                                    "published_at": "2026-11-26T09:16:47Z"}),
            TEST_REQUESTED=json.dumps({"tag_name": requested, "draft": False, "prerelease": requested_prerelease,
                                       "published_at": "2026-11-27T12:00:00Z"}),
            TEST_UPSTREAM="\n".join(json.dumps(item) for item in upstream),
        )
        with tempfile.TemporaryDirectory(prefix="llama-resolve-") as tmp:
            root = Path(tmp)
            # Passing a script file avoids Windows command-line backslash conversion.
            (root / "resolve.sh").write_text(FAKE_GH + "\n" + resolve_script(), encoding="utf-8")
            result = subprocess.run([bash_path(), "resolve.sh"], cwd=root, env=env,
                                    capture_output=True, text=True, check=False)
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertFalse((root / "output.txt").exists())
                return
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            outputs = dict(line.split("=", 1) for line in (root / "output.txt").read_text().splitlines())
            return json.loads(outputs["tags"]), outputs["build"]

    def test_first_scheduled_run_builds_latest_stable(self):
        tags, build = self.resolve([], "schedule")
        self.assertEqual(([item["tag"] for item in tags], build), (["v1.1.0"], "true"))

    def test_manual_run_resolves_latest_or_explicit_tag(self):
        tags, build = self.resolve([], "workflow_dispatch")
        self.assertEqual(([item["tag"] for item in tags], build), (["v1.1.0"], "true"))
        tags, build = self.resolve([], "workflow_dispatch", requested="v1.1.1")
        self.assertEqual(([item["tag"] for item in tags], build), (["v1.1.1"], "true"))
        self.assertFalse(tags[0]["prerelease"])
        self.assertEqual(tags[0]["commit"], "0" * 39 + "1")

    def test_manual_run_rejects_prereleases(self):
        self.resolve([], "workflow_dispatch", requested="b12816", error="Expected a stable release tag")
        self.resolve([], "workflow_dispatch", requested="v1.2.0", requested_prerelease=True,
                     error="must be a published stable release")

    def test_schedule_excludes_published_and_limits_oldest_first(self):
        own = [{"draft": False, "tag_name": "v1.1.0"}, {"draft": False, "tag_name": "v1.2.5"}]
        upstream = [{"tag": f"v1.2.{i}", "prerelease": False,
                     "published_at": f"2026-11-27T12:00:{i:02}Z"} for i in reversed(range(25))]
        upstream += [{"tag": "b12816", "prerelease": True, "published_at": "2026-11-27T12:00:00Z"},
                     {"tag": "v9.9.9", "prerelease": True, "published_at": "2026-11-27T12:00:00Z"}]
        tags, build = self.resolve(own, "schedule", upstream=upstream)
        self.assertEqual(build, "true")
        self.assertEqual([item["tag"] for item in tags], [f"v1.2.{i}" for i in range(21) if i != 5])

    def test_schedule_retries_managed_drafts_but_not_other_drafts(self):
        def draft(tag, author):
            return {"draft": True, "tag_name": tag, "author": {"login": author},
                    "name": f"llama.cpp {tag} (Windows x64)",
                    "body": f"CPU, CUDA, Vulkan and ROCm installers built from [llama.cpp {tag}](https://example.com)."}
        own = [{"draft": False, "tag_name": "v1.1.0"},
               draft("v1.1.1", "github-actions[bot]"), draft("v1.1.2", "someone-else")]
        upstream = [{"tag": tag, "prerelease": False, "published_at": "2026-11-27T12:00:00Z"}
                    for tag in ("v1.1.1", "v1.1.2")]
        tags, build = self.resolve(own, "schedule", upstream=upstream)
        self.assertEqual(build, "true")
        self.assertEqual([item["tag"] for item in tags], ["v1.1.1"])
        self.assertTrue(tags[0]["resume_draft"])

    def test_first_managed_stable_draft_is_retried(self):
        own = [{"draft": True, "tag_name": "v1.1.0", "author": {"login": "github-actions[bot]"},
                "name": "llama.cpp v1.1.0 (Windows x64)",
                "body": "CPU, CUDA, Vulkan and ROCm installers built from [llama.cpp v1.1.0](https://example.com)."}]
        upstream = [{"tag": "v1.1.0", "prerelease": False, "published_at": "2026-11-26T09:16:47Z"}]
        tags, build = self.resolve(own, "schedule", upstream=upstream)
        self.assertEqual(build, "true")
        self.assertEqual([item["tag"] for item in tags], ["v1.1.0"])
        self.assertTrue(tags[0]["resume_draft"])


if __name__ == "__main__":
    unittest.main()
