# Authentication Integration Guide

This document is the frontend integration contract for the authentication endpoints currently implemented by the FastAPI backend. It describes the existing behavior, not a proposed future API.

Base path: `/api/v1/auth`

OpenAPI reference while the backend is running: `/docs`.

## 1. Authentication model

The backend uses two different credentials:

- **Access token:** a short-lived JWT (15 minutes by default). The frontend keeps it in application memory and sends it as an HTTP Bearer token on protected requests.
- **Refresh token:** an opaque, rotating token stored by the backend in an **HttpOnly cookie**. JavaScript must not read, copy, persist, or manually attach this token.

Do not store access or refresh tokens in `localStorage`, `sessionStorage`, IndexedDB, or application-readable cookies. In particular, the refresh cookie is intentionally inaccessible to JavaScript.

The API and frontend are served from the same origin in production. During development, Vite proxies `/api` to FastAPI, so use relative API paths rather than hard-coded hostnames.

## 2. Endpoint reference

All request and response bodies are JSON except that refresh-token state is carried by the cookie.

### Register

`POST /api/v1/auth/register`

Request:

```json
{
  "email": "student@example.com",
  "password": "StrongPassword123!",
  "full_name": "Ada Lovelace"
}
```

- `email`: valid email address; backend normalizes it to lowercase and trims whitespace.
- `password`: 8–128 characters.
- `full_name`: optional, maximum 120 characters.

Success: **201 Created**. The response has the same shape as login (see below), and the backend sets the refresh cookie.

### Login

`POST /api/v1/auth/login`

Request:

```json
{
  "email": "student@example.com",
  "password": "StrongPassword123!"
}
```

Success: **200 OK**. The backend sets or replaces the refresh cookie.

### Register/login response

```json
{
  "user": {
    "id": "MongoDB object id",
    "email": "student@example.com",
    "full_name": "Ada Lovelace",
    "role": "student",
    "is_active": true,
    "created_at": "2026-01-01T12:00:00Z"
  },
  "tokens": {
    "access_token": "<jwt>",
    "token_type": "bearer",
    "expires_in": 900
  }
}
```

`expires_in` is a duration in seconds, not an absolute timestamp. The default is 900 seconds (15 minutes). The registered account is assigned the `student` role by the backend; do not let a public registration form submit an arbitrary role.

### Current user

`GET /api/v1/auth/me`

Header:

```http
Authorization: Bearer <access_token>
```

Success: **200 OK**, returning the `user` object shown above (without the enclosing `user` property).

Use this endpoint to validate a restored session after the app starts and to obtain the current server-side user profile. Do not trust a decoded JWT or cached role as authorization.

### Refresh access token

`POST /api/v1/auth/refresh`

- No request body.
- The browser sends the HttpOnly `refresh_token` cookie automatically when cookie scope and request credentials permit it.
- Success: **200 OK**, returning:

```json
{
  "access_token": "<new-jwt>",
  "token_type": "bearer",
  "expires_in": 900
}
```

The backend rotates the refresh token and replaces the cookie in the response. The frontend should replace its in-memory access token with the new value. Do not expect a refresh token in JSON.

If the cookie is missing, expired, revoked, or invalid, the endpoint returns **401**. Treat this as an unauthenticated session and show the sign-in flow.

### Logout this session

`POST /api/v1/auth/logout`

- No request body.
- Sends the refresh cookie automatically.
- Success: **200 OK** with `{"detail":"Logged out"}`; backend revokes the presented refresh token and clears the cookie.

Clear the in-memory access token and user state whether the request succeeds or returns an authentication error. Logout should remain usable from the UI even when the local session has expired.

### Logout all sessions

`POST /api/v1/auth/logout-all`

Header:

```http
Authorization: Bearer <access_token>
```

Success: **200 OK** with `{"detail":"All sessions revoked"}`; backend revokes all refresh-token records for the current user and clears the current browser's cookie.

**Current backend limitation:** existing access JWTs are stateless and remain usable until their expiry (15 minutes by default), even after logout-all. Do not describe this as immediate revocation of every access token. This behavior should be addressed on the backend before relying on logout-all for urgent account compromise response.

## 3. Cookie and browser behavior

The backend sets the refresh cookie with these defaults:

| Attribute | Default                | Meaning                                  |
| --------- | ---------------------- | ---------------------------------------- |
| Name      | `refresh_token`        | Cookie name; frontend must not read it   |
| HttpOnly  | `true`                 | Not accessible to JavaScript             |
| Secure    | `false` in development | Must be enabled over HTTPS in production |
| SameSite  | `lax`                  | Browser cross-site request restriction   |
| Path      | `/api/v1/auth`         | Sent to auth endpoints under this path   |
| Max age   | Refresh expiry         | 14 days by default                       |

For browser requests, use `credentials: "include"` consistently on auth calls (including login, register, refresh, logout and logout-all). This makes cookie behavior explicit and also supports a future separate-origin deployment if the backend is configured for it. The current Vite proxy and production same-origin setup avoid a need for frontend CORS configuration.

If the frontend and API are ever deployed on different sites, cookie `SameSite`, `Secure`, domain, CORS allowed origins, and credential settings must be configured together. Do not change these independently. Cross-site cookies generally require `SameSite=None; Secure`, plus explicit server-side CORS origins and credential support.

Never try to read `Set-Cookie` from JavaScript; browsers deliberately hide it.

## 4. Recommended frontend session lifecycle

A small auth module/context should own:

- `accessToken: string | null` in memory;
- `user: User | null`;
- `isLoading` / initialization state;
- `login`, `register`, `refreshSession`, and `logout` actions.

Suggested startup flow:

1. Start in a loading/unknown state; do not immediately redirect to sign-in.
2. Call `POST /api/v1/auth/refresh` with credentials included. The browser supplies the HttpOnly cookie if one exists.
3. If refresh succeeds, keep the returned access token in memory and call `GET /api/v1/auth/me` with its Bearer header.
4. If both succeed, set the user and render the authenticated application.
5. If refresh returns 401, clear auth state and render the signed-out application. This is an expected outcome for a first visit or expired session, not a fatal application error.
6. If the request fails due to network/server availability, distinguish that from a 401. Show a retry/offline state instead of silently treating every network failure as logout.

After login or registration, store the returned access token in memory and set the returned user state directly. The browser stores the refresh cookie from the response.

For protected API calls, attach `Authorization: Bearer <access_token>`. On a 401:

- allow at most one refresh attempt for a request;
- coordinate concurrent 401s through a single shared refresh promise, so multiple components do not rotate the same cookie simultaneously;
- retry the original request once with the new access token;
- if refresh fails, clear auth state and route to sign-in;
- do not retry the refresh endpoint itself or create an infinite refresh/retry loop.

Refresh tokens rotate. Concurrent refresh requests can race, and the current backend implementation does not make rotation atomic. The single-flight frontend rule is therefore important, but it is not a substitute for fixing the backend race.

On logout, clear the client state immediately and call the logout endpoint. For logout-all, call the endpoint while the access token is still available, then clear state.

## 5. TypeScript types

These types match the current response contract and can be used in the frontend API layer:

```ts
export type UserRole = "student" | "tutor" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface AuthSessionResponse {
  user: User;
  tokens: TokenResponse;
}

export interface MessageResponse {
  detail: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name?: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}
```

The backend serializes `created_at` as an ISO 8601 string. Treat `id` as an opaque string; do not assume a particular MongoDB ID format in UI code.

## 6. Error handling

FastAPI validation and application errors use the standard `detail` response shape.

| Status | Meaning in the current auth API                                      | Frontend behavior                                                                                  |
| ------ | -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| 400    | Not currently a standard auth response                               | Show a safe generic error                                                                          |
| 401    | Missing/invalid/expired access or refresh token; invalid credentials | For protected calls, attempt the controlled refresh flow; for login, show generic credential error |
| 403    | Account inactive during login                                        | Explain that the account cannot currently sign in                                                  |
| 409    | Email already registered                                             | Show an email-already-in-use message                                                               |
| 422    | Invalid request fields                                               | Map field validation errors to the form                                                            |
| 5xx    | Server/database failure                                              | Show a retryable service error; do not clear a valid session solely for this                       |

Examples of current error details include:

- `Invalid email or password`
- `An account with this email already exists`
- `User account is inactive`
- `Refresh token is missing`
- `Invalid refresh token`
- `Refresh token has expired`

Avoid exposing raw server exception messages or database details to end users. Login deliberately uses the same message for an unknown email and a wrong password.

## 7. Authorization and role-aware UI

The user model currently supports `student`, `tutor`, and `admin`. Registration always creates a `student`.

The access JWT currently includes a `role` claim, and `/me` returns the role. The frontend may use the role to decide which navigation and screens to display, but this is only a presentation rule. Every privileged action must also be authorized by the backend; hiding a button is not access control.

There are no role-specific backend authorization dependencies or role-protected business endpoints in the current implementation. Do not assume that tutor/admin permissions are enforced yet.

## 8. Security and implementation boundaries

Frontend requirements:

- Keep access tokens in memory; never persist either token in browser storage.
- Never access the refresh cookie from JavaScript.
- Use HTTPS in production.
- Use a single-flight refresh mechanism and prevent retry loops.
- Do not put passwords or tokens in logs, analytics, URLs, or error-reporting metadata.
- Validate form inputs for usability, but rely on backend validation as the source of truth.
- Do not let users choose their role during public registration.
- Treat `/me` as the authoritative current-user response.

Known backend follow-up items from the current implementation review:

1. Make refresh-token rotation atomic to prevent concurrent requests from issuing multiple valid descendants.
2. Require a strong JWT secret and secure refresh cookies in production; reject unsafe production defaults.
3. Decide and implement immediate access-token/session invalidation semantics for logout-all.
4. Handle the unique-email insert race as a controlled 409 response.
5. Add login/register/refresh rate limiting and explicit CSRF/Origin protections appropriate to the deployment.
6. Add server-side role authorization before exposing tutor/admin operations.

These are backend follow-ups, not frontend workarounds. Frontend code should not attempt to compensate by inventing endpoints or client-side security checks.

## 9. Quick manual test checklist

- [ ] Register with a valid email and password; receive 201, user and access token; refresh cookie is set.
- [ ] Register with an existing email; receive 409 and show a useful form error.
- [ ] Log in with valid credentials; receive 200 and update in-memory session state.
- [ ] Log in with invalid credentials; receive 401 and show a generic credential error.
- [ ] Call `/me` with the access token; render the returned profile.
- [ ] Reload the page; restore the session through refresh followed by `/me`.
- [ ] Refresh; replace the in-memory access token and allow the browser to update the cookie.
- [ ] Log out; clear UI state and verify refresh no longer succeeds.
- [ ] Log out all; verify refresh no longer succeeds for existing sessions.
- [ ] Simulate an expired access token; ensure only one refresh is in flight and the original request is retried at most once.
- [ ] Simulate a network failure during startup; show a retry state rather than incorrectly declaring the user signed out.
