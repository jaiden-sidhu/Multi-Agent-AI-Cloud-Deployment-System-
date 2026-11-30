import mimetypes
from pathlib import Path


_CONTENT_TYPE_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "application/javascript",
    ".json": "application/json",
    ".svg": "image/svg+xml",
}


def content_type_for(filename):
    filename = str(filename)
    guessed_type = mimetypes.guess_type(filename)[0]
    extension = Path(filename).suffix.lower()
    return _CONTENT_TYPE_OVERRIDES.get(
        extension, guessed_type or "application/octet-stream"
    )
