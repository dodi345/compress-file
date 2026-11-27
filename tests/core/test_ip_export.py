import pytest

from tools_work.core.errors import ColumnNotFoundError, InvalidFileError, InvalidOptionError
from tools_work.core.ip_export import ExportOptions, export_ip_trx, fix_dotless_ip


@pytest.mark.parametrize("raw, fixed", [
    ("192168100200", "192.168.100.200"),
    ("1123123123", "1.123.123.123"),
    ("1.2.3.4", "1.2.3.4"),
    ("999999999999", "999999999999"),   # would be invalid -> unchanged
    ("12345", "12345"),
])
def test_fix_dotless_ip(raw, fixed):
    assert fix_dotless_ip(raw) == fixed


def test_default_export(ip_xlsx):
    r = export_ip_trx(ip_xlsx, ".xlsx", ExportOptions())
    lines = r.text.splitlines()
    assert lines[1] == "192.168.100.200,B"       # number from Excel repaired
    assert "\\N,D" not in r.text and ",D" not in r.text  # "\N" = empty -> dropped
    assert r.stats.ips_fixed == 1 and r.stats.empty_dropped == 1
    assert "nan" not in r.text


def test_validate_and_dedup(ip_xlsx):
    r = export_ip_trx(ip_xlsx, ".xlsx", ExportOptions(validate_ip=True, dedup=True))
    assert r.text.splitlines() == ["1.2.3.4,A", "192.168.100.200,B", "2001:db8::1,C"]
    assert r.stats.invalid_dropped == 1 and r.stats.duplicates_dropped == 1


def test_no_fix_keeps_number(ip_xlsx):
    assert "192168100200,B" in export_ip_trx(ip_xlsx, ".xlsx", ExportOptions(fix_ip=False)).text


def test_csv_semicolon_and_case_insensitive_columns(ip_csv):
    r = export_ip_trx(ip_csv, ".csv", ExportOptions())
    assert r.text == "1.2.3.4,A\n"
    assert r.stats.summary() == "1 of 3 rows written, 2 empty rows dropped"


def test_sheet_by_number_string(ip_xlsx):
    assert ExportOptions(sheet="0").sheet == 0
    assert export_ip_trx(ip_xlsx, ".xlsx", ExportOptions(sheet="0")).stats.rows_read == 6


def test_missing_sheet(ip_xlsx):
    with pytest.raises(InvalidOptionError):
        export_ip_trx(ip_xlsx, ".xlsx", ExportOptions(sheet="Nope"))


def test_missing_column(ip_xlsx):
    with pytest.raises(ColumnNotFoundError, match="the file has: ip_address, trx_id"):
        export_ip_trx(ip_xlsx, ".xlsx", ExportOptions(ip_column="ip"))


def test_corrupt_file():
    with pytest.raises(InvalidFileError):
        export_ip_trx(b"not a zip", ".xlsx", ExportOptions())
