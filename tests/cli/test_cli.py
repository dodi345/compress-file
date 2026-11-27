import pytest

from tools_work.cli import main


@pytest.fixture
def photos(tmp_path, photo_jpeg, rotated_jpeg):
    src = tmp_path / "photos"
    (src / "sub").mkdir(parents=True)
    (src / "a.jpg").write_bytes(photo_jpeg)
    (src / "sub" / "phone.jpg").write_bytes(rotated_jpeg)
    return src


def test_compress_command(photos, tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["compress", str(photos), "-o", str(out), "--format", "webp", "-j", "1"]) == 0
    assert (out / "a.webp").exists() and (out / "sub" / "phone.webp").exists()
    assert "Done: 2 file(s)" in capsys.readouterr().out


def test_resize_command(photos, tmp_path):
    out = tmp_path / "out"
    assert main(["resize", str(photos), "-o", str(out), "--size", "100x100", "--suffix", "_100"]) == 0
    assert (out / "a_100.jpg").exists()


def test_invalid_option_is_a_clean_error(photos, tmp_path, capsys):
    assert main(["compress", str(photos), "-o", str(tmp_path / "o"), "--quality", "0"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: quality must be between 1 and 100") and "Traceback" not in err


def test_bad_size_format_is_rejected_by_argparse(photos):
    with pytest.raises(SystemExit) as e:
        main(["resize", str(photos), "--size", "big"])
    assert e.value.code == 2


def test_excel_command(tmp_path, ip_xlsx):
    src = tmp_path / "ips.xlsx"
    src.write_bytes(ip_xlsx)
    assert main(["excel", str(src), "-o", str(tmp_path / "out"), "--dedup"]) == 0
    assert "192.168.100.200,B" in (tmp_path / "out" / "ips.txt").read_text()


def test_errors_give_exit_code_1(tmp_path, capsys):
    (tmp_path / "bad.gif").write_bytes(b"GIF89a broken")
    assert main(["gif", str(tmp_path / "bad.gif"), "-o", str(tmp_path / "out")]) == 1
    assert "[ERROR]" in capsys.readouterr().out


def test_no_files(tmp_path, capsys):
    assert main(["gif", str(tmp_path), "-o", str(tmp_path / "out")]) == 1
    assert "No matching files" in capsys.readouterr().out
