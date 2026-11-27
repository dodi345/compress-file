from pathlib import Path

import pytest

from tools_work.core.compress import CompressOptions
from tools_work.core.errors import ToolError
from tools_work.services import batch, tools

ACCEPTS = tools.get_tool("compress").accepts


@pytest.fixture
def folder(tmp_path, photo_jpeg, photo_png, tiny_png) -> Path:
    src = tmp_path / "in"
    (src / "sub").mkdir(parents=True)
    (src / "photo.jpg").write_bytes(photo_jpeg)
    (src / "photo.png").write_bytes(photo_png)       # same stem as photo.jpg
    (src / "sub" / "blank.png").write_bytes(tiny_png)
    (src / "broken.jpg").write_bytes(b"not an image")
    (src / "notes.txt").write_text("ignored")
    return src


def run(folder: Path, out: Path, opts=None, **kwargs) -> dict[str, batch.BatchItem]:
    files, _ = batch.collect_files([folder], ACCEPTS, out)
    items = batch.run_batch("compress", opts or CompressOptions(), files, out, **kwargs)
    return {i.source.name: i for i in items}


def test_mirrors_structure_and_reports_each_file(folder, tmp_path):
    out = tmp_path / "out"
    r = run(folder, out)
    assert r["photo.jpg"].status == "ok" and (out / "photo.jpg").exists()
    assert r["blank.png"].status == "kept" and (out / "sub" / "blank.png").exists()
    assert r["broken.jpg"].status == "error" and "not a valid image" in r["broken.jpg"].note
    assert "notes.txt" not in r


def test_name_collisions_get_a_number(folder, tmp_path):
    out = tmp_path / "out"
    r = run(folder, out, CompressOptions(format="webp"))
    names = sorted(p.name for p in out.glob("*.webp"))
    assert names == ["photo-1.webp", "photo.webp"]
    assert {r["photo.jpg"].destination.name, r["photo.png"].destination.name} == set(names)


def test_existing_outputs_are_skipped_unless_overwrite(folder, tmp_path):
    out = tmp_path / "out"
    run(folder, out)
    again = run(folder, out)
    assert again["photo.jpg"].status == "skipped"
    assert run(folder, out, overwrite=True)["photo.jpg"].status == "ok"


def test_dry_run_writes_nothing(folder, tmp_path):
    out = tmp_path / "out"
    r = run(folder, out, dry_run=True)
    assert r["photo.jpg"].status == "ok"
    assert not out.exists()


def test_parallel_gives_same_result(folder, tmp_path):
    serial = run(folder, tmp_path / "a")
    parallel = run(folder, tmp_path / "b", workers=2)
    assert {k: v.status for k, v in serial.items()} == {k: v.status for k, v in parallel.items()}


def test_output_inside_input_is_ignored(folder):
    out = folder / "compressed"
    run(folder, out)
    files, _ = batch.collect_files([folder], ACCEPTS, out)
    assert all(out not in f.path.parents for f in files)


def test_output_same_as_input_is_refused(folder):
    with pytest.raises(ToolError, match="same as input"):
        batch.collect_files([folder], ACCEPTS, folder)


def test_missing_input_is_a_warning(tmp_path):
    files, warnings = batch.collect_files([tmp_path / "nope"], ACCEPTS, tmp_path / "out")
    assert files == [] and "not found" in warnings[0]
