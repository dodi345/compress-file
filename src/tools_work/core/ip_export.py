"""Turn a spreadsheet (Excel/CSV) into "ip,trx_id" text lines."""

from __future__ import annotations

import io
import ipaddress
import re
from dataclasses import dataclass

import pandas as pd

from .errors import ColumnNotFoundError, InvalidFileError, InvalidOptionError, UnsupportedFileError

EXCEL_EXTS = frozenset({".xlsx", ".xlsm", ".xltx", ".xltm", ".xls"})
TEXT_EXTS = frozenset({".csv", ".txt"})
SPREADSHEET_EXTS = EXCEL_EXTS | TEXT_EXTS


@dataclass(frozen=True)
class ExportOptions:
    ip_column: str = "ip_address"
    trx_column: str = "trx_id"
    sheet: str | int | None = None  # name or 0-based number; None = first sheet
    fix_ip: bool = True              # repair IPs that lost their dots (192168100200)
    validate_ip: bool = False        # drop rows whose IP isn't valid
    dedup: bool = False              # drop duplicate ip,trx rows

    def __post_init__(self) -> None:
        if not self.ip_column.strip() or not self.trx_column.strip():
            raise InvalidOptionError("column names can't be empty")
        sheet = self.sheet
        if isinstance(sheet, str):
            sheet = sheet.strip() or None
            if sheet is not None and sheet.isdigit():
                sheet = int(sheet)
        object.__setattr__(self, "sheet", sheet)


@dataclass
class ExportStats:
    rows_read: int = 0
    rows_written: int = 0
    empty_dropped: int = 0
    invalid_dropped: int = 0
    duplicates_dropped: int = 0
    ips_fixed: int = 0

    def summary(self) -> str:
        parts = [f"{self.rows_written} of {_plural(self.rows_read, 'row')} written"]
        for count, noun, verb in ((self.ips_fixed, "IP", "repaired"),
                                  (self.empty_dropped, "empty row", "dropped"),
                                  (self.invalid_dropped, "invalid IP", "dropped"),
                                  (self.duplicates_dropped, "duplicate", "dropped")):
            if count:
                parts.append(f"{_plural(count, noun)} {verb}")
        return ", ".join(parts)


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


@dataclass(frozen=True)
class ExportResult:
    text: str
    stats: ExportStats


def is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def fix_dotless_ip(value: str) -> str:
    """Repair IPv4 addresses that lost their dots.

    Excel with Indonesian number settings reads "192.168.100.200" as the number
    192168100200 ("." is the thousands separator). That only happens when the last
    three parts have 3 digits each, so the dots can be restored unambiguously.
    """
    if re.fullmatch(r"\d{10,12}", value):
        candidate = f"{value[:-9]}.{value[-9:-6]}.{value[-6:-3]}.{value[-3:]}"
        if is_ip(candidate):
            return candidate
    return value


def read_table(data: bytes, ext: str, sheet: str | int | None = None) -> pd.DataFrame:
    """Read every cell as text, so numbers like 192168100200 aren't turned into floats."""
    ext = ext.lower()
    if ext not in SPREADSHEET_EXTS:
        raise UnsupportedFileError(f"unsupported spreadsheet type '{ext or '(none)'}'")
    try:
        if ext in EXCEL_EXTS:
            return pd.read_excel(io.BytesIO(data), sheet_name=0 if sheet is None else sheet,
                                 dtype=str, keep_default_na=False)
        # sep=None lets pandas detect comma / tab / semicolon
        return pd.read_csv(io.BytesIO(data), sep=None, engine="python", dtype=str, keep_default_na=False)
    except ValueError as e:
        if "not found" in str(e).lower() or "worksheet" in str(e).lower():
            raise InvalidOptionError(str(e)) from None  # e.g. "Worksheet named 'x' not found"
        raise InvalidFileError(f"could not read the spreadsheet: {e}") from None
    except Exception as e:  # corrupt zip, bad encoding, ...
        raise InvalidFileError(f"could not read the spreadsheet: {e}") from None


def _clean(s: pd.Series) -> pd.Series:
    """Trim whitespace and remove literal "\\N" (NULL exported from MySQL)."""
    return s.fillna("").astype(str).str.strip().str.replace(r"\\N", "", regex=True).str.strip()


def export_ip_trx(data: bytes, ext: str, options: ExportOptions) -> ExportResult:
    df = read_table(data, ext, options.sheet)
    stats = ExportStats(rows_read=len(df))

    columns = {str(c).strip().lower(): c for c in df.columns}
    ip_col = columns.get(options.ip_column.strip().lower())
    trx_col = columns.get(options.trx_column.strip().lower())
    if ip_col is None or trx_col is None:
        raise ColumnNotFoundError(
            f"columns '{options.ip_column}' / '{options.trx_column}' not found; "
            f"the file has: {', '.join(map(str, df.columns))}")

    ips, trx = _clean(df[ip_col]), _clean(df[trx_col])

    if options.fix_ip:
        fixed = ips.map(fix_dotless_ip)
        stats.ips_fixed = int((fixed != ips).sum())
        ips = fixed

    keep = (ips != "") & (trx != "")
    stats.empty_dropped = int((~keep).sum())
    ips, trx = ips[keep], trx[keep]

    if options.validate_ip:
        valid = ips.map(is_ip).astype(bool)
        stats.invalid_dropped = int((~valid).sum())
        ips, trx = ips[valid], trx[valid]

    lines = ips + "," + trx
    if options.dedup:
        before = len(lines)
        lines = lines.drop_duplicates(keep="first")
        stats.duplicates_dropped = before - len(lines)

    stats.rows_written = len(lines)
    return ExportResult("".join(f"{line}\n" for line in lines), stats)
