"""Distribute ggml-hip compilation while keeping CMake's original link command."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


SHARDS = 4
BUILD = Path("llama.cpp/build")
STAGING = Path("hip-objects")
# Match only ordinary single-output compile edges in CMake's Release graph.
EDGE = re.compile(
    r"^build ([^\s$]+\.(?:obj|o)): (?:HIP|CXX|C)_COMPILER__ggml-hip(?:_\w+)?_Release [^\n]*\n"
    r"(?:  [^\n]*\n)*", re.MULTILINE
)


def distribute(graph):
    objects = sorted(m[1] for m in EDGE.finditer(graph))
    if len(objects) < SHARDS or len(set(objects)) != len(objects):
        raise ValueError("Expected distinct ggml-hip objects in the Release graph")
    # Interleave adjacent template instantiations across runners.
    return [objects[i::SHARDS] for i in range(SHARDS)]


def compile_shard(index, objects):
    # Avoid the Windows command-line length limit for long lists of targets.
    (BUILD / "shard.ninja").write_text(
        "include build-Release.ninja\nbuild shard: phony " + " ".join(objects) + "\n",
        encoding="utf-8",
    )
    subprocess.run(["ninja", "-f", "shard.ninja", "-j", os.environ["NUMBER_OF_PROCESSORS"],
                    "shard"], cwd=BUILD, check=True)
    folder = STAGING / str(index)
    folder.mkdir(parents=True, exist_ok=True)
    for number, name in enumerate(objects):
        shutil.copyfile(BUILD / name, folder / f"{number}.obj")
    (folder / "manifest.json").write_text(json.dumps(objects), encoding="utf-8")


def assemble(shards):
    for index, objects in enumerate(shards):
        folder = STAGING / str(index)
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        if manifest != objects:
            raise ValueError(f"Unexpected object list for shard {index}")
        for number, name in enumerate(objects):
            source = folder / f"{number}.obj"
            if not source.stat().st_size:
                raise ValueError(f"Empty object for {name}")
            target = BUILD / name
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("compile").add_argument("index", type=int, choices=range(SHARDS))
    commands.add_parser("assemble")
    args = parser.parse_args()
    path = BUILD / "CMakeFiles/impl-Release.ninja"
    graph = path.read_text(encoding="utf-8")
    shards = distribute(graph)
    print("ROCm objects per shard:", [len(group) for group in shards])
    if args.command == "compile":
        compile_shard(args.index, shards[args.index])
    else:
        assemble(shards)
        # Imported objects become file inputs. Ninja still builds ggml-base
        # and all other link dependencies, without recompiling the shards.
        path.write_text(EDGE.sub("", graph), encoding="utf-8")


if __name__ == "__main__":
    main()
