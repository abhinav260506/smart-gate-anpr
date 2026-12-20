"""Safe handling of user uploads: extension allow-lists, size limits, and server-chosen names."""
import uuid
from pathlib import Path
from typing import Iterable

from fastapi import HTTPException, UploadFile

CHUNK_SIZE = 1024 * 1024  # 1 MB


def checked_extension(filename: str, allowed: Iterable[str]) -> str:
    """Returns the lower-case extension of filename if it is allowed, else raises HTTP 400.

    Only the extension of the client's filename is used; the name itself is never used
    to build a path on disk.
    """
    ext = Path(filename or "").suffix.lower()
    allowed = sorted(set(allowed))
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(allowed)}",
        )
    return ext


def _too_large(max_mb: int) -> HTTPException:
    return HTTPException(status_code=413, detail=f"File is too large (limit {max_mb} MB)")


async def read_upload_limited(file: UploadFile, max_mb: int) -> bytes:
    """Reads an upload into memory, refusing anything larger than max_mb."""
    limit = max_mb * 1024 * 1024
    data = bytearray()
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > limit:
            raise _too_large(max_mb)
    return bytes(data)


async def save_upload_limited(file: UploadFile, dest_dir: Path, ext: str, max_mb: int, prefix: str = "upload") -> Path:
    """Streams an upload to dest_dir under a random server-chosen name, enforcing max_mb.

    The partial file is removed if the limit is exceeded or writing fails.
    """
    limit = max_mb * 1024 * 1024
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"{prefix}_{uuid.uuid4().hex[:12]}{ext}"
    written = 0
    try:
        with open(target, "wb") as out:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                written += len(chunk)
                if written > limit:
                    raise _too_large(max_mb)
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    if written == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return target
