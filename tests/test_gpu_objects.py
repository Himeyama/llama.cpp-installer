import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.gpu_objects import distribute


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/gpu_objects.py"


class GpuObjects(unittest.TestCase):
    def test_hip_rules(self):
        graph = "".join(
            f"build hip/{i}.cu.obj: HIP_COMPILER__ggml-hip_unscanned_Release {i}.cu\n"
            "  FLAGS = -O3\n" for i in range(9)
        )
        graph += "build base.obj: CXX_COMPILER__ggml-base_Release base.cpp\n"
        self.assertEqual([len(s) for s in distribute(graph)], [3, 2, 2, 2])
        cuda = graph.replace("HIP_COMPILER__ggml-hip", "CUDA_COMPILER__ggml-cuda")
        self.assertEqual(distribute(cuda + graph, "cuda"), distribute(graph))
        with self.assertRaises(ValueError):
            distribute("")

    @unittest.skipUnless(shutil.which("ninja") and shutil.which("cmake")
                         and (os.name != "nt" or shutil.which("cl")),
                         "Requires CMake, Ninja and a C compiler")
    def test_fresh_link_without_recompilation(self):
        for backend in ("cuda", "hip"):
            with self.subTest(backend=backend):
                self.check_link(backend)

    def check_link(self, backend):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "llama.cpp"
            src.mkdir()
            files = [f"part{i}.c" for i in range(8)]
            for i, name in enumerate(files):
                (src / name).write_text(f"int part{i}(void) {{ return {i}; }}\n")
            (src / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.20)\nproject(test C)\n"
                f"add_library(ggml-{backend} STATIC {' '.join(files)})\n"
            )

            def run(*args, check=True):
                return subprocess.run(args, cwd=root, check=check, capture_output=True,
                                      text=True, env=dict(os.environ, NUMBER_OF_PROCESSORS="2"))

            def configure():
                run("cmake", "-S", src, "-B", src / "build", "-G", "Ninja Multi-Config",
                    "-DCMAKE_CONFIGURATION_TYPES=Release")

            configure()
            for i in range(4):
                run(sys.executable, SCRIPT, backend, "compile", str(i))
            shutil.rmtree(src / "build")
            configure()
            missing = root / f"{backend}-objects/0/manifest.json"
            data = missing.read_bytes()
            missing.unlink()
            self.assertNotEqual(run(sys.executable, SCRIPT, backend, "assemble", check=False).returncode, 0)
            missing.write_bytes(data)
            run(sys.executable, SCRIPT, backend, "assemble")
            for name in files:
                (src / name).write_text("#error unexpected recompilation\n")
            run("cmake", "--build", src / "build", "--config", "Release", "--target", f"ggml-{backend}")
