import asyncio
import ipaddress
import os
import re
import socket
import uuid
import zipfile
from io import BytesIO
from pathlib import PurePath
from urllib.parse import urljoin, urlsplit

import httpx
from beanie import PydanticObjectId
from bs4 import BeautifulSoup
from docx import Document as WordDocument
from fastapi import HTTPException, UploadFile
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader
from vercel import blob

from app.core.config import get_settings
from app.models.source import Source

MAX_EXTRACTED_TEXT = 2_000_000
MAX_ZIP_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_ZIP_ENTRIES = 10_000

FILE_TYPES = {
  ".pdf": ("pdf", "application/pdf"),
  ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
  ".pptx": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
  ".xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
  ".txt": ("txt", "text/plain"),
  ".png": ("png", "image/png"),
  ".jpg": ("jpg", "image/jpeg"),
  ".jpeg": ("jpg", "image/jpeg"),
}


def _clean_filename(filename: str) -> str:
  name = PurePath(filename.replace("\\", "/")).name
  name = re.sub(r"[^\w. -]", "_", name, flags=re.UNICODE).strip(" .")
  return name[:180] or "upload"


def _check_zip_safety(content: bytes) -> None:
  try:
    with zipfile.ZipFile(BytesIO(content)) as archive:
      entries = archive.infolist()
      if (
        len(entries) > MAX_ZIP_ENTRIES
        or sum(item.file_size for item in entries) > MAX_ZIP_UNCOMPRESSED_BYTES
      ):
        raise HTTPException(
          status_code=413, detail="Office document expands beyond the allowed limit"
        )
      if any(item.file_size < 0 for item in entries):
        raise HTTPException(status_code=422, detail="Invalid Office document")
  except zipfile.BadZipFile as exc:
    raise HTTPException(status_code=422, detail="Invalid Office document") from exc


class TextAccumulator:
  def __init__(self) -> None:
    self.parts: list[str] = []
    self.length = 0

  def append(self, value: str | None) -> None:
    if value and self.length < MAX_EXTRACTED_TEXT:
      chunk = value[: MAX_EXTRACTED_TEXT - self.length]
      self.parts.append(chunk)
      self.length += len(chunk)

  def get_text(self) -> str:
    return "\n".join(self.parts).strip()


def extract_file_text(content: bytes, source_format: str) -> str:
  """Extract searchable text from supported document formats."""
  text_buffer = TextAccumulator()
  try:
    if source_format == "pdf":
      reader = PdfReader(BytesIO(content))
      if reader.is_encrypted:
        raise HTTPException(status_code=422, detail="Password-protected PDFs are not supported")
      for page in reader.pages:
        text_buffer.append(page.extract_text())
    elif source_format == "docx":
      _check_zip_safety(content)
      document = WordDocument(BytesIO(content))
      for paragraph in document.paragraphs:
        text_buffer.append(paragraph.text)
      for table in document.tables:
        for row in table.rows:
          text_buffer.append(" | ".join(cell.text for cell in row.cells))
    elif source_format == "pptx":
      _check_zip_safety(content)
      presentation = Presentation(BytesIO(content))
      for slide in presentation.slides:
        for shape in slide.shapes:
          if getattr(shape, "has_text_frame", False):
            text_buffer.append(shape.text)  # pyright: ignore[reportAttributeAccessIssue]
          if getattr(shape, "has_table", False):
            for row in shape.table.rows:  # pyright: ignore[reportAttributeAccessIssue]
              text_buffer.append(" | ".join(cell.text for cell in row.cells))
    elif source_format == "xlsx":
      _check_zip_safety(content)
      workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
      try:
        for sheet in workbook.worksheets:
          text_buffer.append(f"[{sheet.title}]")
          for row_number, row in enumerate(sheet.iter_rows(values_only=True)):
            if row_number >= 50_000 or text_buffer.length >= MAX_EXTRACTED_TEXT:
              break
            values = [str(value) for value in row if value is not None]
            if values:
              text_buffer.append(" | ".join(values))
      finally:
        workbook.close()
    elif source_format == "txt":
      try:
        text = content.decode("utf-8-sig")
      except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="TXT files must use UTF-8 encoding") from exc
      text_buffer.append(text)
    elif source_format in {"png", "jpg"}:
      with Image.open(BytesIO(content)) as image:
        image.verify()
      return ""
  except HTTPException:
    raise
  except Exception as exc:
    raise HTTPException(
      status_code=422, detail=f"Could not read {source_format.upper()} file"
    ) from exc
  return text_buffer.get_text()


def _validate_file(content: bytes, extension: str) -> None:
  if not content:
    raise HTTPException(status_code=400, detail="Uploaded file is empty")
  if extension == ".pdf" and not content.startswith(b"%PDF-"):
    raise HTTPException(status_code=422, detail="File content does not match PDF extension")
  if extension == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
    raise HTTPException(status_code=422, detail="File content does not match PNG extension")
  if extension in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
    raise HTTPException(status_code=422, detail="File content does not match JPG extension")
  if extension in {".docx", ".pptx", ".xlsx"} and not content.startswith(b"PK\x03\x04"):
    raise HTTPException(
      status_code=422, detail="File content does not match Office document extension"
    )
  if extension in {".docx", ".pptx", ".xlsx"}:
    _check_zip_safety(content)


def _ensure_blob_credentials() -> None:
  token = get_settings().blob_read_write_token
  if not token:
    raise HTTPException(status_code=503, detail="File storage is not configured")
  # The SDK reads credentials from the process environment; BaseSettings also
  # supports loading the repository's .env without mutating it.
  os.environ.setdefault("BLOB_READ_WRITE_TOKEN", token)


async def upload_to_blob(pathname: str, content: bytes, content_type: str):
  _ensure_blob_credentials()
  try:
    return await blob.put_blob(
      pathname,
      content,
      access="private",
      content_type=content_type,
      add_random_suffix=True,
    )
  except Exception as exc:
    raise HTTPException(status_code=502, detail="Could not store uploaded file") from exc


async def delete_blob(pathname: str | None) -> None:
  if not pathname:
    return
  _ensure_blob_credentials()
  try:
    await blob.delete_blob(pathname)
  except Exception as exc:
    raise HTTPException(status_code=502, detail="Could not delete stored file") from exc


async def download_from_blob(pathname: str) -> bytes:
  _ensure_blob_credentials()
  try:
    result = await blob.get_blob(pathname, access="private")
    return result.body
  except Exception as exc:
    raise HTTPException(status_code=502, detail="Could not retrieve stored file") from exc


def _validate_public_url(url: str) -> None:
  parsed = urlsplit(url)
  if (
    parsed.scheme not in {"http", "https"}
    or not parsed.hostname
    or parsed.username
    or parsed.password
  ):
    raise HTTPException(status_code=422, detail="Only public HTTP and HTTPS URLs are supported")
  try:
    addresses = {
      item[4][0]
      for item in socket.getaddrinfo(
        parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
      )
    }
  except OSError as exc:
    raise HTTPException(status_code=422, detail="URL host could not be resolved") from exc
  if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
    raise HTTPException(status_code=422, detail="URLs must resolve to public IP addresses")


async def fetch_url_text(url: str) -> tuple[str, str, str, str]:
  current_url = url
  timeout = httpx.Timeout(15.0, connect=5.0)
  try:
    async with httpx.AsyncClient(
      timeout=timeout, follow_redirects=False, trust_env=False
    ) as client:
      for _ in range(6):
        await asyncio.to_thread(_validate_public_url, current_url)
        async with client.stream(
          "GET", current_url, headers={"User-Agent": "LearningTutor/1.0"}
        ) as response:
          if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location")
            if not location:
              raise HTTPException(status_code=422, detail="URL returned an invalid redirect")
            current_url = urljoin(current_url, location)
            continue
          response.raise_for_status()
          content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
          if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
            raise HTTPException(
              status_code=415, detail="URL must point to an HTML or plain-text page"
            )
          body = bytearray()
          async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > 5 * 1024 * 1024:
              raise HTTPException(status_code=413, detail="Web page exceeds the 5 MB limit")
          encoding = response.encoding or "utf-8"
          html = bytes(body).decode(encoding, errors="replace")
          if content_type == "text/plain":
            text = html[:MAX_EXTRACTED_TEXT].strip()
            if not text:
              raise HTTPException(status_code=422, detail="No readable text found at this URL")
            return text, current_url, "", content_type
          soup = BeautifulSoup(html, "html.parser")
          title = soup.title.get_text(" ", strip=True) if soup.title else ""
          for element in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
            element.decompose()
          text = soup.get_text("\n", strip=True)[:MAX_EXTRACTED_TEXT]
          if not text:
            raise HTTPException(status_code=422, detail="No readable text found at this URL")
          return text, current_url, title, content_type
  except HTTPException:
    raise
  except httpx.HTTPStatusError as exc:
    raise HTTPException(
      status_code=422, detail=f"Could not fetch URL (HTTP {exc.response.status_code})"
    ) from exc
  except (httpx.HTTPError, UnicodeError) as exc:
    raise HTTPException(status_code=422, detail="Could not fetch or decode URL") from exc
  raise HTTPException(status_code=422, detail="Too many redirects")


async def read_upload(upload: UploadFile, max_bytes: int) -> bytes:
  content = await upload.read(max_bytes + 1)
  if len(content) > max_bytes:
    raise HTTPException(
      status_code=413, detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit"
    )
  return content


async def create_file_source(
  *,
  owner_id: PydanticObjectId,
  notebook_id: PydanticObjectId,
  upload: UploadFile,
  max_bytes: int,
) -> Source:
  filename = _clean_filename(upload.filename or "upload")
  extension = PurePath(filename).suffix.lower()
  if extension not in FILE_TYPES:
    raise HTTPException(status_code=415, detail="Unsupported file type")
  source_format, mime_type = FILE_TYPES[extension]
  content = await read_upload(upload, max_bytes)
  _validate_file(content, extension)
  extracted_text = await asyncio.to_thread(extract_file_text, content, source_format)
  pathname = f"users/{owner_id}/notebooks/{notebook_id}/{uuid.uuid4().hex}/{filename}"
  uploaded = await upload_to_blob(pathname, content, mime_type)
  pathname = uploaded.pathname
  url = uploaded.url
  source = Source(
    owner_id=owner_id,
    notebook_id=notebook_id,
    title=filename,
    source_type="file",
    source_format=source_format,  # pyright: ignore[reportArgumentType]
    status="ready" if extracted_text else "stored",
    indexing_status="pending" if extracted_text else "skipped",
    filename=filename,
    mime_type=mime_type,
    file_size=len(content),
    blob_pathname=pathname,
    blob_url=url,
    extracted_text=extracted_text,
  )
  try:
    await source.insert()
  except Exception:
    await delete_blob(pathname)
    raise
  return source
