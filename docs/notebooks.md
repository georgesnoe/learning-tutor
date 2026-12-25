# Notebook Management API

Notebook management is available under `/api/v1/notebooks`. Every route requires a valid access token in the `Authorization: Bearer <token>` header. A notebook belongs to the authenticated user; its owner is assigned by the server and cannot be supplied or changed by the client.

## Data model

- `id`: MongoDB ObjectId, serialized as a string.
- `title`: required, trimmed, 1–120 characters.
- `description`: optional, nullable, up to 2,000 characters.
- `created_at`, `updated_at`: UTC timestamps managed by the backend.

## Endpoints

| Method | Route | Behavior |
| --- | --- | --- |
| `POST` | `/api/v1/notebooks` | Create a notebook (`201`). |
| `GET` | `/api/v1/notebooks` | List the current user's notebooks (`200`). |
| `GET` | `/api/v1/notebooks/{notebook_id}` | Retrieve one owned notebook (`200`). |
| `PATCH` | `/api/v1/notebooks/{notebook_id}` | Update title and/or description (`200`). |
| `DELETE` | `/api/v1/notebooks/{notebook_id}` | Permanently delete an owned notebook (`204`). |

### Create

```json
{
  "title": "Biology",
  "description": "Cell biology notes"
}
```

### List and pagination

`GET /api/v1/notebooks?limit=20&offset=0`

- `limit`: 1–100, defaults to 20.
- `offset`: zero or greater, defaults to 0.
- Results are ordered by most recently updated first, with a stable ID tie-breaker.
- The response contains `items`, `total`, `limit`, and `offset`.

### Update

PATCH accepts either field. Omitted fields remain unchanged; `description: null` clears the description. An empty update is rejected. A title cannot be null or blank.

## Ownership and errors

- Requests without a valid access token receive `401`.
- A notebook that does not exist or belongs to another user receives `404` for read, update, and delete operations.
- Invalid IDs and invalid payloads receive `422`.
- An empty PATCH body receives `400`.

Deletion is currently a hard delete. Source management is not implemented yet, so cascading deletion of associated sources will need to be added when that domain is introduced.
