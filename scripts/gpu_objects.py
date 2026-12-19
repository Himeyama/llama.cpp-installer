"""Distribute GPU compilation while keeping CMake's original link command."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


SHARDS = 4
BUILD = Path("llama.cpp/build")


# Match only ordinary single-output compile edges in CMake's Release graph.
def compile_edges(backend):
    return re.compile(
        rf"^build ([^\s$]+\.(?:obj|o)): (?:HIP|CUDA|CXX|C)_COMPILER__ggml-{backend}(?:_\w+)?_Release [^\n]*\n"
        r"(?:  [^\n]*\n)*", re.MULTILINE
    )


def distribute(graph, backend="hip"):
    edge = compile_edges(backend)
    objects = sorted(m[1] for m in edge.finditer(graph))
    if len(objects) < SHARDS or len(set(objects)) != len(objects):
        raise ValueError("Expected distinct GPU objects in the Release graph")
    # Interleave adjacent template instantiations across runners.
    return [objects[i::SHARDS] for i in range(SHARDS)]


def compile_shard(index, objects, staging):
    # Avoid the Windows command-line length limit for long lists of targets.
    (BUILD / "shard.ninja").write_text(
        "include build-Release.ninja\nbuild shard: phony " + " ".join(objects) + "\n",
        encoding="utf-8",
    )
    subprocess.run(["ninja", "-f", "shard.ninja", "-j", os.environ["NUMBER_OF_PROCESSORS"],
                    "shard"], cwd=BUILD, check=True)
    folder = staging / str(index)
    folder.mkdir(parents=True, exist_ok=True)
    for number, name in enumerate(objects):
        shutil.copyfile(BUILD / name, folder / f"{number}.obj")
    (folder / "manifest.json").write_text(json.dumps(objects), encoding="utf-8")


def assemble(shards, staging):
    for index, objects in enumerate(shards):
        folder = staging / str(index)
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
    parser.add_argument("backend", choices=("hip", "cuda"))
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("compile").add_argument("index", type=int, choices=range(SHARDS))
    commands.add_parser("assemble")
    args = parser.parse_args()
    staging = Path(args.backend + "-objects")
    path = BUILD / "CMakeFiles/impl-Release.ninja"
    graph = path.read_text(encoding="utf-8")
    shards = distribute(graph, args.backend)
    print(args.backend, "objects per shard:", [len(group) for group in shards])
    if args.command == "compile":
        compile_shard(args.index, shards[args.index], staging)
    else:
        assemble(shards, staging)
        # Imported objects become file inputs. Ninja still builds ggml-base
        # and all other link dependencies, without recompiling the shards.
        path.write_text(compile_edges(args.backend).sub("", graph), encoding="utf-8")


if __name__ == "__main__":
    main()
