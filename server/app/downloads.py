"""Download headers. Uploaded file names can hold any character (Hindi, curly quotes, line breaks); HTTP headers are
Latin-1, so the plain `filename` gets an ASCII stand-in and `filename*` (RFC 5987) carries the real name."""

import re
import unicodedata
from urllib.parse import quote


def attachment(name: str) -> dict[str, str]:
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", name).strip() or "download"
    ascii_name = unicodedata.normalize("NFKD", cleaned).encode("ascii", "ignore").decode()
    ascii_name = re.sub(r'["\\/]', "", ascii_name).strip() or "download"
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(cleaned, safe='')}"}
