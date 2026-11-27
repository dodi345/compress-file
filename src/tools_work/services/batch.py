"""Batch use case: run any tool over files and folders on disk.

- mirrors the input folder structure under the output folder
- never lets two inputs overwrite each other (a.png + a.jpg -> a.webp, a-1.webp)
- skips outputs that already exist unless overwrite=True
- one bad file is reported, never stops the batch
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools_work.core.errors import ToolError

from . import tools


@dataclass(frozen=True)
class BatchItem:
    source: Path
    destination: Path | None
    status: str              # ok | kept | skipped | error
    original_size: int
    output_size: int = 0
    note: str = ""


@dataclass(frozen=True)
class SourceFile:
    path: Path      # absolute path
    relative: Path  # path under its input folder (or just the name for single files)


def collect_files(inputs: Sequence[str | Path], accepts: frozenset[str], output_dir: Path,
                  recursive: bool = True) -> tuple[list[SourceFile], list[str]]:
    """Find input files. Returns (files, warnings). Files inside output_dir are ignored."""
    output_dir = output_dir.resolve()
    files, warnings = [], []
    for raw in inputs:
        path = Path(raw).expanduser().resolve()
        if path.is_file():
            if path.suffix.lower() in accepts:
                files.append(SourceFile(path, Path(path.name)))
            else:
                warnings.append(f"skipped {raw}: file type not supported by this tool")
        elif path.is_dir():
            if path == output_dir:
                raise ToolError(f"output folder is the same as input folder ({path}); choose another")
            pattern = path.rglob("*") if recursive else path.glob("*")
            for f in sorted(pattern):
                if f.is_file() and f.suffix.lower() in accepts and output_dir not in f.parents:
                    files.append(SourceFile(f, f.relative_to(path)))
        else:
            warnings.append(f"not found: {raw}")
    return files, warnings


def _unique(path: Path, taken: set[Path]) -> Path:
    candidate, i = path, 1
    while candidate in taken:
        candidate = path.with_name(f"{path.stem}-{i}{path.suffix}")
        i += 1
    taken.add(candidate)
    return candidate


def _work(job: tuple[str, Any, Path]) -> tuple[tools.FileOutput | None, str]:
    """Runs in a worker process: returns (output, "") or (None, error message)."""
    tool_name, options, path = job
    try:
        return tools.process(tool_name, path.name, path.read_bytes(), options), ""
    except ToolError as e:
        return None, str(e)
    except Exception as e:  # noqa: BLE001 - report and keep going with the rest
        return None, f"unexpected error: {e}"


def run_batch(tool_name: str, options: Any, files: Sequence[SourceFile], output_dir: Path, *,
              overwrite: bool = False, dry_run: bool = False, workers: int = 1) -> Iterator[BatchItem]:
    """Process files with a tool, yielding one BatchItem per file in input order."""
    tool = tools.get_tool(tool_name)
    output_dir = output_dir.resolve()

    # Skip early (without processing) when the expected output already exists.
    todo, skipped = [], {}
    for f in files:
        expected = output_dir / f.relative.parent / tool.output_name(f.relative, options)
        if expected.exists() and not overwrite:
            skipped[f.path] = BatchItem(f.path, expected, "skipped", f.path.stat().st_size,
                                        note="output already exists (use --overwrite)")
        else:
            todo.append(f)

    jobs = [(tool_name, options, f.path) for f in todo]
    if workers > 1 and len(jobs) > 1:
        executor = ProcessPoolExecutor(max_workers=workers)
        results = executor.map(_work, jobs)
    else:
        executor = None
        results = map(_work, jobs)

    taken: set[Path] = set()
    try:
        for f in files:
            if f.path in skipped:
                yield skipped[f.path]
                continue
            output, error = next(results)
            size = f.path.stat().st_size
            if output is None:
                yield BatchItem(f.path, None, "error", size, note=error)
                continue
            dest = _unique(output_dir / f.relative.parent / output.filename, taken)
            if dest.exists() and not overwrite:
                yield BatchItem(f.path, dest, "skipped", size, note="output already exists (use --overwrite)")
                continue
            if not dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(output.data)
            yield BatchItem(f.path, dest, output.status, size, len(output.data), output.note)
    finally:
        if executor:
            executor.shutdown(cancel_futures=True)
