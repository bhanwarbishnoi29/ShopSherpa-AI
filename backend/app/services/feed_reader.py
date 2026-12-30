"""Read a CSV, Excel or JSON product file into rows of plain text. Nothing here trusts the file."""
import io
import json
import zipfile

import pandas as pd

from app.core.config import get_settings
from app.core.errors import AppError

FORMATS = {"csv": "csv", "xlsx": "xlsx", "json": "json"}
MAX_UNZIPPED = 60 * 1024 * 1024
MAX_COLUMNS = 80
# Hindi or special signs that were saved with the wrong character set look like this.
_WRONG_ENCODING = ("\u00e0\u00a4", "\u00e2\u201a\u00b9", "\u00ef\u00bf\u00bd", "\ufffd")


def bad_file(message: str) -> AppError:
    return AppError(422, "INVALID_FILE", message)


def detect_format(file_name: str, content: bytes) -> str:
    """The extension must be allowed and the content must agree with it."""
    extension = file_name.rsplit(".", 1)[-1].lower()
    if extension not in FORMATS:
        raise bad_file("Upload a .csv, .xlsx or .json file")
    if not content:
        raise bad_file("The file is empty")
    if len(content) > get_settings().max_upload_mb * 1024 * 1024:
        raise AppError(413, "FILE_TOO_LARGE", f"The file is larger than {get_settings().max_upload_mb} MB")
    if (extension == "xlsx") != content.startswith(b"PK"):
        raise bad_file(f"The content is not a real .{extension} file")
    if extension != "xlsx" and b"\x00" in content[:4096]:
        raise bad_file("The file contains binary data")
    return FORMATS[extension]


def read_rows(content: bytes, file_format: str) -> tuple[list[str], list[dict[str, str]]]:
    try:
        frame = {"csv": _csv, "xlsx": _xlsx, "json": _json}[file_format](content)
    except AppError:
        raise
    except Exception as exc:  # pandas and openpyxl raise many different types
        raise bad_file("The file could not be read. Check that it is a valid table") from exc
    if frame.empty:
        raise bad_file("The file has no data rows")
    if len(frame) > get_settings().max_feed_rows:
        raise bad_file(f"The file has more than {get_settings().max_feed_rows} rows")
    if len(frame.columns) > MAX_COLUMNS:
        raise bad_file(f"The file has more than {MAX_COLUMNS} columns")
    frame.columns = [str(c).strip()[:100] for c in frame.columns]
    if frame.columns.duplicated().any():
        raise bad_file("Two columns have the same name")
    rows = [{k: str(v).strip() for k, v in row.items()} for row in frame.to_dict("records")]
    return list(frame.columns), rows


def _csv(content: bytes) -> pd.DataFrame:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise bad_file("The file has the wrong character set. Save it as CSV UTF-8 and upload it again") from exc
    if any(marker in text for marker in _WRONG_ENCODING):
        raise bad_file("Some titles are damaged by a wrong character set. Export the file again as UTF-8")
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, skip_blank_lines=False)


def _xlsx(content: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
            raise bad_file("The Excel file is too large when unpacked")
    return pd.read_excel(io.BytesIO(content), dtype=str, keep_default_na=False, engine="openpyxl")


def _json(content: bytes) -> pd.DataFrame:
    data = json.loads(content)
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise bad_file("The JSON file must be a list of objects")
    if any(isinstance(v, (dict, list)) for r in data for v in r.values()):
        raise bad_file("JSON values must be text or numbers, not nested objects")
    return pd.DataFrame(data).astype(object).where(lambda f: f.notna(), "")
