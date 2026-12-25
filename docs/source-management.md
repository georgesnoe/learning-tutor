# Source management

Sources belong to a notebook and are always scoped to the authenticated owner. Uploaded files are stored in a **private Vercel Blob store**; the API never exposes Blob delivery URLs. Downloads are proxied through an authenticated endpoint.

## Supported inputs

| Input       | Storage               | Text extraction                              |
| ----------- | --------------------- | -------------------------------------------- |
| HTTP(S) URL | MongoDB source record | HTML/plain-text page extraction              |
| PDF         | Private Vercel Blob   | PDF text extraction                          |
| DOCX        | Private Vercel Blob   | Paragraphs and tables                        |
| PPTX        | Private Vercel Blob   | Slide text and tables                        |
| XLSX        | Private Vercel Blob   | Worksheet cell values                        |
| TXT         | Private Vercel Blob   | UTF-8 text                                   |
| PNG, JPG    | Private Vercel Blob   | Stored as binary; OCR is not yet implemented |

Uploads are limited by `MAX_SOURCE_UPLOAD_SIZE_MB` (20 MB by default). Extracted text is capped at 2 million characters per source. Office archives are checked for excessive expanded size before parsing. Images and scanned PDFs without an embedded text layer are stored, but remain in `stored` status until an OCR processor is added; sources with extracted text use `ready`.

## API

All routes require `Authorization: Bearer <access_token>`.

- `POST /api/v1/notebooks/{notebook_id}/sources` — multipart upload, field name `file`.
- `POST /api/v1/notebooks/{notebook_id}/sources/url` — JSON body: `{"url":"https://example.com/article","title":"Optional title"}`.
- `GET /api/v1/notebooks/{notebook_id}/sources?limit=20&offset=0` — paginated list.
- `GET /api/v1/notebooks/{notebook_id}/sources/{source_id}` — source metadata.
- `PATCH /api/v1/notebooks/{notebook_id}/sources/{source_id}` — rename, JSON body: `{"title":"New title"}`.
- `GET /api/v1/notebooks/{notebook_id}/sources/{source_id}/file` — authenticated file download.
- `DELETE /api/v1/notebooks/{notebook_id}/sources/{source_id}` — delete source and its Blob object.

Deleting a notebook also deletes its source records and uploaded Blob objects.

## Configuration

Set `BLOB_READ_WRITE_TOKEN` in the backend environment and configure the Vercel Blob store as **private**. The Python SDK requires the requested `access` mode to match the store's configured access mode. `MAX_SOURCE_UPLOAD_SIZE_MB` controls the upload limit.

The API fetches URLs server-side, allows only HTTP(S), rejects hosts resolving to non-public IP addresses, revalidates redirect destinations, disables environment proxy settings, and limits fetched pages to 5 MB. This reduces SSRF risk; production deployments should additionally enforce outbound network egress restrictions at the infrastructure layer.
