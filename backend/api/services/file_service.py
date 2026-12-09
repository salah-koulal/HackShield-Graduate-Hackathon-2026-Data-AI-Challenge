import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from config import settings

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

ALLOWED_CONTENT_TYPES: set[str] = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}


@dataclass
class SavedFile:
    original_filename: str
    stored_filename: str
    file_path: str
    file_type: str
    file_size: int


def sanitize_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is missing a filename",
        )
    safe_name = Path(filename.replace("\\", "/")).name.strip()
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )
    return safe_name


def resolve_stored_path(stored_filename: str) -> Path:
    upload_root = settings.upload_path
    destination = (upload_root / stored_filename).resolve()
    if destination.parent != upload_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path",
        )
    return destination


async def save_upload_file(upload: UploadFile) -> SavedFile:
    original_filename = sanitize_filename(upload.filename)
    extension = Path(original_filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported file type '{extension or 'unknown'}'. "
                "Allowed types: PDF, JPG, JPEG, PNG"
            ),
        )

    content_type = (upload.content_type or "").lower().strip()
    if content_type == "image/jpg":
        content_type = "image/jpeg"
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported content type '{upload.content_type or 'unknown'}'",
        )

    expected_content_type = ALLOWED_EXTENSIONS[extension]
    if content_type != expected_content_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Content type '{content_type}' does not match "
                f"file extension '{extension}'"
            ),
        )

    upload_root = settings.upload_path
    upload_root.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}{extension}"
    destination = resolve_stored_path(stored_filename)
    max_bytes = settings.max_file_size_bytes

    size = 0
    try:
        with destination.open("wb") as buffer:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "File exceeds the maximum allowed size of "
                            f"{settings.max_file_size_mb} MB"
                        ),
                    )
                buffer.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store uploaded file",
        ) from exc
    finally:
        await upload.close()

    if size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    return SavedFile(
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_path=str(destination),
        file_type=expected_content_type,
        file_size=size,
    )


def delete_saved_files(files: list[SavedFile]) -> None:
    for saved in files:
        Path(saved.file_path).unlink(missing_ok=True)
