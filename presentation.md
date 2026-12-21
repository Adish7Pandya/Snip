# Snip — Project Presentation Guide

This guide explains the current Snip source code in presentation order: the project structure, the database model, how a request moves through the backend, what each API accepts and returns, and what the frontend currently does.

> **Scope note:** This guide describes the simplified backend: companies, workspaces, links, direct link sharing, public redirects, and QR images stored in MinIO. Trash/restore, click analytics, tags, and custom aliases are not implemented.

## 1. Project at a glance

Snip is a team link shortener. A signed-in user creates a short code inside a workspace. Other workspace members can see it, and an eligible Viewer can receive access to one link through a direct share. Anyone with a valid short code can use the public redirect.

The backend is the source of truth for users, permissions, workspaces, links, and shares. The frontend uses the workspace and link APIs; the backend generates QR images and stores them in MinIO.

## 2. Folder structure

```text
Alpha_Fullstack/
├── Backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── access.py
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── storage.py
│   │   │   └── security.py
│   │   ├── routers/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── google_login.py
│   │   │   ├── links.py
│   │   │   ├── redirect.py
│   │   │   ├── shares.py
│   │   │   └── workspaces.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── models.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── codes.py
│   │   │   └── mailer.py
│   │   └── main.py
│   ├── migrations/
│   │   ├── 001_rename_workspace_tenant.sql
│   │   └── 002_simplify_links.sql
│   ├── schema.sql
│   ├── .env.example
│   └── requirements.txt
├── Frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── api.js
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   └── vite.config.js
├── Frontend/.env.example
├── README.md
└── presentation.md
```

The `__init__.py` files mark Python folders as packages. The local `Backend/.env` contains machine-specific settings and should not be committed or copied into a presentation.

## 3. Database concepts

The database separates a **company** from a **workspace**:

| Table | What it represents |
| --- | --- |
| `companies` | A company account, identified by its email domain. |
| `users` | People in a company, with a company-level role and authentication fields. |
| `workspaces` | Groups inside a company. A company can have multiple workspaces. |
| `workspace_members` | Connects users to workspaces and stores their workspace role. |
| `links` | Short links, each owned by a user and placed in a workspace. |
| `link_shares` | Direct access to one link for one user, with an optional expiry. |
| `email_codes` | Hashed OTP, magic-link, and password-reset codes. |
| `sessions` | Hashes of active login tokens, allowing logout and revocation. |

Important relationships:

- A company has many users and workspaces.
- Users can belong to multiple workspaces; `workspace_members` stores that many-to-many relationship.
- A workspace contains links.
- A user can receive a direct share to a link without becoming a workspace member.
- A short code is globally unique because `links.code` has a unique constraint.
- Deleting a link also deletes its `link_shares` rows through the foreign-key cascade.

The schema and indexes are defined in [Backend/schema.sql](Backend/schema.sql). The simplified schema does not contain a click table or soft-delete columns.

## 4. Roles and access rules

There are company-level roles (`admin`, `coordinator`, `member`, `viewer`) and workspace-level roles (`coordinator`, `member`, `viewer`). They are separate values and answer different questions.

| Workspace role | Can view workspace links | Can create links | Can edit links |
| --- | --- | --- | --- |
| Coordinator | Yes | Yes | Any link in that workspace |
| Member | Yes | Yes | Only links they own |
| Viewer | Yes | No | No |

Direct link shares provide access to one link, not the whole workspace. A share must be for an active, verified Viewer in the same company. An expired share no longer grants access.

The shared permission checks live in [Backend/app/core/access.py](Backend/app/core/access.py):

- `workspace_role(db, user, workspace_id)` returns the user's workspace role, or `None` if the workspace is not available to them.
- `get_visible_link(db, user, link_id)` returns a link only when it is in the user's company and the user is a workspace member or has an active direct share. Otherwise it returns `404`.
- `ensure_can_edit(user, link, role)` allows workspace coordinators to edit any link and members to edit their own link. Everyone else receives `403`.

These helpers are used by link and sharing routes so that permission rules are not reimplemented differently in each endpoint.

## 5. How a signed-in API request works

1. A route declares `user=Depends(current_user)`.
2. `current_user` reads the `token` cookie and verifies its JWT signature and expiry.
3. It hashes the token and checks for a matching, unexpired row in `sessions`.
4. It loads the user only if the account is not disabled.
5. The route uses the returned user dictionary (`id`, `company_id`, role, and other user columns) to scope its SQL.
6. Route SQL uses `%s` placeholders and the shared PostgreSQL connection pool returns dictionary-shaped rows.

The pool is configured in [Backend/app/core/database.py](Backend/app/core/database.py). It allows up to 10 connections and sets `dict_row`, which is why routes can use expressions such as `user["company_id"]`.

## 6. API contracts

FastAPI validates request bodies against the Pydantic models in [Backend/app/schemas/models.py](Backend/app/schemas/models.py). Invalid body shapes generally return `422`. Route-specific permission failures return `403`, unavailable records return `404`, and duplicate values can return `409`.

### 6.1 Authentication routes

All email/password routes use the `/auth` prefix from [Backend/app/routers/auth.py](Backend/app/routers/auth.py).

| Method and path | Request | Success result |
| --- | --- | --- |
| `POST /auth/signup` | `{ "full_name", "email", "company_name", "password" }` | `201` and a verification message. Creates a company and its first user, then schedules an OTP email. |
| `POST /auth/login` | `{ "email", "password" }` | Login message and an HttpOnly `token` cookie. Email must already be verified. |
| `POST /auth/otp/request` | `{ "email" }` | Same generic response whether or not the account exists; sends a code when permitted. |
| `POST /auth/otp/verify` | `{ "email", "code" }` | Verifies the email and signs in, setting the session cookie. |
| `POST /auth/magic/request` | `{ "email" }` | Generic response; schedules a one-use sign-in link when the account exists. |
| `GET /auth/magic?token=...` | Query token | Uses a valid one-time token and signs in. |
| `POST /auth/password/forgot` | `{ "email" }` | Generic response; schedules a password-reset link when the account exists. |
| `POST /auth/password/reset` | `{ "token", "new_password" }` | Changes the password and removes that user's active sessions. |
| `GET /auth/me` | Session cookie | `{ "name", "email", "role" }`. |
| `POST /auth/logout` | Session cookie | Deletes the session and expires the cookie. |

`Signup` requires a password between 12 and 72 characters. `ResetPassword` applies the same length bounds. The frontend additionally checks for upper/lowercase letters, a number, and a symbol.

Signup derives the company domain from the email and rejects addresses from the two hard-coded personal domains, `yahoo.com` and `outlook.com`. This is a small project rule, not a complete detector for every personal email provider.

### 6.2 Google OpenID Connect routes

[Backend/app/routers/google_login.py](Backend/app/routers/google_login.py) implements Google sign-in using OAuth 2.0 authorization code flow with OpenID Connect:

| Method and path | Behavior |
| --- | --- |
| `GET /auth/google/login` | Starts the Google authorization flow and redirects the browser to Google. |
| `GET /auth/google/callback?code=...&state=...` | Validates the callback, exchanges the code, verifies Google's ID token, links an existing Snip account, and starts a Snip session. |

The login flow uses a signed `google_flow` cookie for `state`, `nonce`, and the PKCE verifier. The callback validates the state, nonce, issuer, signature, audience, expiry, and verified email. Google sign-in links to an existing Snip email; it does not create a new Snip account.

Settings are read from environment variables: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, optional `GOOGLE_REDIRECT_URI`, and optional `GOOGLE_SUCCESS_URL`.

### 6.3 Workspace routes

All workspace routes use the `/workspaces` prefix from [Backend/app/routers/workspaces.py](Backend/app/routers/workspaces.py).

| Method and path | Request | Success result and rule |
| --- | --- | --- |
| `POST /workspaces` | `{ "name", "description"?, "members"?: [{ "email", "role" }] }` | Returns the created workspace. The creator is added as its coordinator. The caller must have company role `admin` or `coordinator`. |
| `GET /workspaces` | None | Lists non-archived workspaces the signed-in user belongs to, including the user's workspace role. |
| `GET /workspaces/{workspace_id}/members` | UUID path parameter | Lists active users in the workspace with their workspace roles. Caller must belong to it. |
| `POST /workspaces/{workspace_id}/members` | `{ "email", "role" }` | Adds an eligible, verified company user. Only a workspace coordinator can do this. |
| `PATCH /workspaces/{workspace_id}/members/{user_id}` | `{ "role" }` | Changes a non-coordinator member's role. Only a workspace coordinator can do this. |
| `DELETE /workspaces/{workspace_id}/members/{user_id}` | UUID path parameters | Removes a non-coordinator member. Only a workspace coordinator can do this. |
| `POST /workspaces/{workspace_id}/archive` | None | Sets the workspace archive time. Only its coordinator can do this. |

The workspace role cannot exceed the user's company role. Added users must be active, verified, and in the same company. A workspace coordinator cannot be changed or removed through these routes.

### 6.4 Link routes

All link routes use the `/links` prefix from [Backend/app/routers/links.py](Backend/app/routers/links.py).

| Method and path | Request | Success result and rule |
| --- | --- | --- |
| `POST /links` | `{ "destination", "workspace_id", "title"? }` | Returns the created link. Members and coordinators can create; destination must be HTTP or HTTPS with a host. |
| `GET /links?workspace_id={uuid}` | Required query parameter | Lists links in a workspace the user belongs to, including owner name. |
| `GET /links/{link_id}` | UUID path parameter | Returns a link visible through workspace membership or a direct share. |
| `PATCH /links/{link_id}` | Optional `{ "destination", "title" }` | Updates supplied fields if the user may edit the link. |
| `DELETE /links/{link_id}` | UUID path parameter | Permanently deletes the link if the user may edit it. Existing shares are removed by the database cascade. |
| `GET /links/{link_id}/qr.png` | UUID path parameter | Generates or returns the stored PNG QR image after checking link visibility. |
| `GET /links/{link_id}/qr.svg` | UUID path parameter | Generates or returns the stored SVG QR image after checking link visibility. |

Codes are generated as seven random Base62 characters. If a collision occurs, creation retries up to five times, using a fresh database connection for each attempt. A link's code is not editable. `DELETE` is permanent; there is no trash or restore endpoint in this version.

### 6.5 Sharing routes

The sharing router is [Backend/app/routers/shares.py](Backend/app/routers/shares.py).

| Method and path | Request | Success result and rule |
| --- | --- | --- |
| `POST /links/{link_id}/shares` | `{ "email", "days"? }` | Shares a link with an active, verified Viewer in the same company. `days` is `7`, `30`, or `null` for no expiry; it defaults to `30`. |
| `GET /links/{link_id}/shares` | UUID path parameter | Lists active shares with recipient name/email, expiry, and sharer name. |
| `DELETE /links/{link_id}/shares/{user_id}` | UUID path parameters | Revokes one direct share. |
| `GET /shared-with-me` | None | Lists active links directly shared with the signed-in user. |

Only a workspace coordinator or the owner of the link can manage its shares. A workspace member who tries to share with someone who is not a Viewer is told to add that person to the workspace instead.

### 6.6 Public redirect

[Backend/app/routers/redirect.py](Backend/app/routers/redirect.py) registers one public route:

| Method and path | Result |
| --- | --- |
| `GET /{code}` | Known code: `302` to the stored destination. Unknown code: small HTML `404` page. |
| `HEAD /{code}` | Same lookup and redirect headers, with no response body. |

The successful redirect uses `Cache-Control: private, max-age=90`; the not-found page uses `no-store`. Redirects are temporary, so changing a destination affects future visits. No click data is collected.

### 6.7 Request and response examples

Typical authentication responses and cookie behavior are:

```text
POST /auth/signup
{"message": "signed up, verify with the OTP"}

POST /auth/login, POST /auth/otp/verify, or GET /auth/magic
{"message": "logged in"}

GET /auth/me
{"name": "A Person", "email": "person@example.com", "role": "admin"}
```

Successful login responses also set the HttpOnly `token` cookie. The cookie contains a 30-minute session token; the database stores its hash.

The workspace and link routes return database rows as JSON objects. For example, a link create/detail/update response contains `id`, `company_id`, `workspace_id`, `owner_id`, `code`, `destination`, `title`, `created_at`, and `updated_at`. `GET /links?workspace_id=...` returns an array with `id`, `code`, `title`, `destination`, `created_at`, `owner_id`, and `owner_name`.

The share list returns an array with `user_id`, `full_name`, `email`, `ends`, and `shared_by`. `GET /shared-with-me` returns link fields plus `workspace_name`, `shared_by`, and `access_ends`. Create/delete operations that do not return a row use a small `{ "message": "..." }` response.

For workspace bodies, `members` is an optional array of `{ "email", "role" }`; the workspace creator is added automatically. A share duration is omitted for the default 30 days, set to `7` or `30`, or set to `null` for no expiry.

## 7. Backend file-by-file guide

### App entry and shared infrastructure

#### [Backend/app/main.py](Backend/app/main.py)

- Creates the FastAPI `app`.
- Includes auth, Google login, workspace, link, sharing, and redirect routers.
- Includes the redirect router last so its `/{code}` route does not catch API paths first.

#### [Backend/app/core/config.py](Backend/app/core/config.py)

- Calls `load_dotenv()` so local environment variables can come from `.env`.
- Reads `DATABASE_URL`, `JWT_SECRET`, SMTP settings, and `FRONTEND_URL`.
- `JWT_SECRET` is required; the application fails at startup if it is missing.

#### [Backend/app/core/database.py](Backend/app/core/database.py)

- Creates the shared psycopg `ConnectionPool`.
- Sets `row_factory=dict_row`, so SQL results are dictionaries.
- Allows 10 connections and waits up to 3 seconds when the pool is full.

#### [Backend/app/core/security.py](Backend/app/core/security.py)

- `sha(text)`: hashes a session token before saving or looking it up.
- `hash_password(password)`: hashes a password with bcrypt.
- `check_password(password, saved_hash)`: compares a submitted password with its bcrypt hash.
- `start_session(response, user_id)`: creates a signed 30-minute JWT, confirms the user is active, saves the token hash in `sessions`, and sets an HttpOnly cookie.
- `current_user(token)`: validates the JWT and checks the matching database session and user status. Routes use it through `Depends`.

#### [Backend/app/core/access.py](Backend/app/core/access.py)

- `workspace_role(...)`: finds the signed-in user's role in an active workspace within the same company.
- `get_visible_link(...)`: checks same-company scope and workspace membership or a direct share that has not expired.
- `ensure_can_edit(...)`: applies the coordinator-any-link / member-own-link rule.

### Request models

#### [Backend/app/schemas/models.py](Backend/app/schemas/models.py)

The classes here describe incoming JSON:

- `Email`, `Signup`, `Login`, `Otp`, and `ResetPassword` support authentication.
- `WorkspaceCreate`, `WorkspaceMemberInput`, and `WorkspaceMemberRole` support workspace membership.
- `LinkCreate` and `LinkUpdate` support core link operations.
- `ShareCreate` supports time-limited direct sharing.

They are data-validation models, not database ORM models.

### Authentication services

#### [Backend/app/services/codes.py](Backend/app/services/codes.py)

- `hash_code(code)`: HMAC-hashes OTPs and magic/reset tokens using `JWT_SECRET`.
- `new_otp()`: generates a six-digit code.
- `new_token()`: generates a long random token for an email link.
- `save_code(...)`: stores or replaces the hashed code, sets its expiry, and enforces a 60-second resend interval.
- `check_otp(...)`: increments the attempt count, compares hashes safely, and consumes a correct OTP once. The limit is five attempts.
- `use_token(...)`: finds and deletes a valid magic/reset token in one statement, making it one-use.

Expiry periods are stored in `MINUTES`: OTP 10 minutes, magic link 10 minutes, and password reset 30 minutes.

#### [Backend/app/services/mailer.py](Backend/app/services/mailer.py)

- `send_mail(...)`: builds and sends plain-text email over SMTP. It starts TLS and logs in when an SMTP username is configured.
- `send_otp(...)`: sends an OTP message.
- `send_magic_link(...)`: builds a frontend `/magic` URL and sends it.
- `send_reset_link(...)`: builds a frontend `/reset` URL and sends it.

Auth routes schedule these sends with FastAPI `BackgroundTasks`; this is not a separate queue or worker service.

### Router functions

#### [Backend/app/routers/auth.py](Backend/app/routers/auth.py)

- `find_user(...)`: looks up an account by lowercased email.
- `mark_verified(...)`: sets `email_verified_at` once.
- `signup(...)`: validates a company email, inserts a company and admin user in one transaction, stores an OTP, and schedules email.
- `login(...)`: checks the password and verification state, then calls `start_session`.
- `otp_request(...)`: creates and schedules a code without revealing whether the email exists.
- `otp_verify(...)`: checks the code, marks the account verified, and starts a session.
- `magic_request(...)`: saves and emails a sign-in token.
- `magic_login(...)`: consumes a magic token and starts a session.
- `password_forgot(...)`: saves and emails a reset token.
- `password_reset(...)`: consumes the token, changes the password, deletes existing sessions, and marks the email verified.
- `me(...)`: returns the signed-in user's basic profile.
- `logout(...)`: deletes the current token hash and expires the cookie.

#### [Backend/app/routers/google_login.py](Backend/app/routers/google_login.py)

- `settings()`: reads Google client credentials and callback URL.
- `discovery()`: fetches and caches Google's OpenID configuration.
- `jwks_client()`: creates and caches a client for Google's signing keys.
- `google_login()`: creates `state`, `nonce`, and PKCE values, saves them in a signed short-lived cookie, and redirects to Google.
- `google_callback(...)`: validates the callback and Google ID token, links the verified email to an existing user, and starts a Snip session.

#### [Backend/app/routers/workspaces.py](Backend/app/routers/workspaces.py)

- `_require_coordinator(...)`: returns `404` for an unavailable workspace and `403` for a non-coordinator.
- `_check_role_level(...)`: prevents a workspace role from exceeding the company role.
- `_eligible_user(...)`: finds an active, verified member/viewer in the caller's company.
- `create_workspace(...)`: inserts the workspace, adds its creator as coordinator, then adds optional initial members.
- `_add_initial_members(...)`: validates each requested user and inserts the membership.
- `list_workspaces(...)`: returns active workspaces joined to the current user's membership.
- `list_workspace_members(...)`: returns active members for one visible workspace.
- `add_workspace_member(...)`: lets a coordinator add an eligible user.
- `update_workspace_member(...)`: lets a coordinator change a non-coordinator's role.
- `remove_workspace_member(...)`: lets a coordinator remove a non-coordinator.
- `archive_workspace(...)`: marks the workspace archived.

#### [Backend/app/routers/links.py](Backend/app/routers/links.py)

- `_new_code()`: chooses seven characters from the Base62 alphabet.
- `_valid_destination(destination)`: accepts only HTTP/HTTPS URLs with a hostname.
- `create_link(...)`: checks the workspace role and destination, retries code collisions, and inserts the link.
- `list_links(...)`: returns workspace links and owner names for an active workspace member.
- `get_link(...)`: delegates visibility checking to `get_visible_link`.
- `update_link(...)`: allows a coordinator or owning member to update destination/title.
- `get_link_qr(...)`: checks link visibility, asks `storage.py` for the PNG or SVG, and returns it as an image response.
- `delete_link(...)`: checks edit permission and permanently deletes the link.

#### [Backend/app/core/storage.py](Backend/app/core/storage.py)

- `get_qr_image(...)`: reads an existing QR image from the configured private MinIO bucket or generates and uploads it when missing.
- `_make_qr(...)`: encodes `SHORT_BASE_URL/{code}` as PNG or SVG bytes.
- QR objects use `qrcodes/{company_id}/{link_id}/{url-hash}.{format}` as their bucket key; images are not stored in PostgreSQL. The hash changes if the short-link base URL changes.

#### [Backend/app/routers/shares.py](Backend/app/routers/shares.py)

- `_editable_link(...)`: loads a visible link and applies edit permission.
- `create_share(...)`: validates the duration and target Viewer, then inserts or updates the direct share.
- `list_shares(...)`: returns unexpired shares for an editable link.
- `delete_share(...)`: removes a share if it belongs to the link and company.
- `shared_with_me(...)`: lists unexpired shares for the signed-in user.

#### [Backend/app/routers/redirect.py](Backend/app/routers/redirect.py)

- `redirect_code(...)`: looks up a public code and returns a temporary redirect, or a not-found page.

### SQL and dependency files

- [Backend/schema.sql](Backend/schema.sql) is the schema for a new database.
- [Backend/migrations/001_rename_workspace_tenant.sql](Backend/migrations/001_rename_workspace_tenant.sql) converts an older company-like `workspaces` table into `companies` and creates the distinct workspace/link/share tables.
- [Backend/migrations/002_simplify_links.sql](Backend/migrations/002_simplify_links.sql) drops the old click table and legacy tag/trash columns.
- [Backend/requirements.txt](Backend/requirements.txt) lists the Python packages used by the backend.
- [Backend/.env.example](Backend/.env.example) shows local API and MinIO settings without real credentials.
- [Frontend/.env.example](Frontend/.env.example) sets the local short-link URL used to display and encode QR links.

The migration files are plain SQL, not an Alembic-managed migration chain. `002_simplify_links.sql` deletes stored click/trash data; back up first and only run it against a database that has the `links` table.

## 8. Frontend file guide

### App setup and API client

- [Frontend/src/main.jsx](Frontend/src/main.jsx) mounts the React app and imports global CSS.
- [Frontend/src/App.jsx](Frontend/src/App.jsx) maps browser paths to pages: login, signup, OTP verification, forgot/reset password, magic login, home, and demo public pages.
- [Frontend/src/api.js](Frontend/src/api.js) sends cookie-enabled requests and exposes authentication, workspace, link, and QR API functions.
- [Frontend/vite.config.js](Frontend/vite.config.js) proxies `/auth`, `/workspaces`, `/links`, and `/shared-with-me` to `http://localhost:8000`.
- [Frontend/src/index.css](Frontend/src/index.css) contains global styling and utility-layer setup.

### Frontend pages

| File | Purpose |
| --- | --- |
| `Frontend/src/pages/SignupPage.jsx` | Collects name, email, company name, and password; calls signup and navigates to verification. |
| `Frontend/src/pages/LoginPage.jsx` | Password sign-in, email code, magic link, Google sign-in, and link to password recovery. |
| `Frontend/src/pages/VerifyPage.jsx` | Collects a six-digit OTP, supports resend, and signs in after verification. |
| `Frontend/src/pages/ForgotPage.jsx` | Requests a password-reset email. |
| `Frontend/src/pages/ResetPage.jsx` | Reads the reset token, checks both password fields, and submits the new password. |
| `Frontend/src/pages/MagicPage.jsx` | Sends the magic token to the API and navigates after successful sign-in. |
| `Frontend/src/pages/HomePage.jsx` | Dashboard. It loads real workspaces and links from the backend and fetches stored QR images for display/download. |
| `Frontend/src/pages/PublicPages.jsx` | Link preview/error pages and an invitation form. The invite acceptance endpoint is not connected. |

`HomePage.jsx` maps API responses with `mapWorkspace` and `mapLink`. It loads workspaces, links, and shared links, and sends create/edit/delete actions to the backend. Its QR modal requests PNG and SVG images from the backend; the frontend no longer generates QR files itself. Formatting helpers include `Icon`, `shortUrl`, `formatNumber`, `initials`, `roleLabel`, `truncate`, and `formatDate`. The display components include `NavItem`, `PageHeading`, `Overview`, `StatCard`, `LinksPage`, `LinkTable`, `WorkspacesPage`, `SharedPage`, `SettingsPage`, `LinkDetail`, `Modal`, `LinkForm`, `WorkspaceForm`, and `EmptyState`.

`App.jsx` maps `/` to `/login`; it also registers `/signup`, `/verify`, `/login`, `/forgot`, `/reset`, `/magic`, `/invite/accept`, `/preview/:code`, `/link-not-found`, `/link-gone`, and `/home`. Unknown frontend paths go back to `/login`.

Important frontend functions:

- `api.js`: `request()` sends a cookie-enabled fetch and converts non-2xx responses into errors; `post()` prepares JSON POST bodies. It also exposes workspace/link calls and `getQrImage()` for binary PNG/SVG responses.
- `SignupPage`: `update()` updates form state; `submit()` calls signup and navigates to verification.
- `LoginPage`: `signInWithPassword()`, `sendCode()`, and `sendMagicLink()` call their respective auth actions; `submit()` chooses the action selected by the user.
- `VerifyPage`: `submit()` verifies the six digits; `resend()` requests another code. An effect controls the resend countdown.
- `ForgotPage.submit()`: requests a reset link and displays the generic success result.
- `ResetPage.submit()`: checks token/password confirmation, submits the new password, and returns to login after success.
- `MagicPage`: an effect submits the query-string token once, then navigates after authentication.
- `PublicPages`: `PublicPreviewPage()` forwards a preview URL to the public backend redirect; `PublicErrorPage()` renders the not-found/expired view; `InviteAcceptPage()` validates form fields locally but tells the user the backend endpoint is not connected.
- `HomePage`: `DashboardPage()` loads `/auth/me`, `/workspaces`, `/links`, and `/shared-with-me`; `createWorkspace`, `createLink`, and edit/delete actions call the backend. `openQr` fetches the generated images from MinIO-backed QR endpoints.
- `PasswordRequirements.getPasswordChecks()`: returns four password checks used by the signup/reset UI. `OtpInput` uses `updateCode`, `handleChange`, `handleKeyDown`, and `handlePaste` to manage its six-digit input.

### Reusable frontend components

| File | Purpose |
| --- | --- |
| `Alert.jsx` | Status and error messages. |
| `AuthLayout.jsx` | Shared layout for authentication screens. |
| `Button.jsx` | Button variants and loading/success states. |
| `Card.jsx` | Shared card surface. |
| `Field.jsx` | Labeled form input. |
| `Logo.jsx` | Snip logo. |
| `OtpInput.jsx` | Six-digit input with paste and keyboard navigation. |
| `PasswordField.jsx` | Password input with visibility control. |
| `PasswordRequirements.jsx` | Password checks and strength display; exports `getPasswordChecks`. |

`Frontend/package.json` defines Vite's `dev`, `build`, and `preview` scripts and the React dependencies.

## 9. Request walkthroughs for a presentation

### Example A: signup and sign-in

1. The frontend `SignupPage` calls `signup()` in `api.js`.
2. `/auth/signup` lowercases the email, derives its domain, and inserts the company and initial admin user.
3. `codes.py` stores a keyed hash of a six-digit OTP; the raw code is sent through `mailer.py`.
4. The user enters the OTP on `VerifyPage`.
5. `/auth/otp/verify` consumes the correct code, marks the email verified, and calls `start_session`.
6. The browser receives an HttpOnly session cookie, which later protected requests send automatically.

### Example B: creating a workspace link

1. A signed-in member sends `POST /links` with a destination and workspace UUID.
2. `current_user` validates the cookie and retrieves the active user.
3. `workspace_role` verifies that the user belongs to that active workspace in the same company.
4. `_valid_destination` checks for HTTP/HTTPS and a hostname.
5. `_new_code` generates a short code; `create_link` retries if it collides with a code already in use.
6. The API returns the saved row. A public visitor can then request `GET /{code}` and receive a `302`.

### Example C: sharing one link

1. A workspace coordinator or the link owner submits a target email and optional duration to `POST /links/{id}/shares`.
2. `_editable_link` verifies that the caller can edit the link.
3. The route checks that the target is active, verified, and a Viewer in the same company.
4. The share row stores the expiry (`NULL` means no expiry).
5. The recipient sees the link in `GET /shared-with-me`; `get_visible_link` also permits access while the share remains active.

### Example D: generating and storing a QR

1. The frontend calls `GET /links/{link_id}/qr.png` or `GET /links/{link_id}/qr.svg` using the signed-in session.
2. The route checks link visibility before reading from storage.
3. `storage.py` creates the S3-compatible Boto3 client using the private MinIO settings from `Backend/.env`.
4. It looks for the object in the configured bucket. If the object is missing, it generates a QR containing `SHORT_BASE_URL/{code}` and uploads it.
5. The API returns the image bytes to the frontend, which displays or downloads them. Later requests reuse the stored object.

## 10. Run and explain the project

For detailed local commands, see [README.md](README.md). In short:

1. Create a PostgreSQL database and load `Backend/schema.sql`.
2. Start local MinIO, create the private `snip-qrs` bucket, and create a bucket-scoped app key.
3. Set `JWT_SECRET`, database, mail, MinIO, and short-link URL settings in a private `Backend/.env`.
4. Install `Backend/requirements.txt` and run `uvicorn app.main:app --reload` from `Backend`.
5. Run `npm install` and `npm run dev` from `Frontend`.
6. Use `/docs` on the API to inspect and call backend routes.

For a live demonstration, create a workspace and link in the frontend. Opening the QR modal calls the authenticated QR endpoint; the backend stores the PNG/SVG in MinIO and returns the image. Scan it to reach the short-link redirect.

## 11. Current limitations and assumptions

- Signup creates a company-level `admin`; admins and coordinators can create workspaces. The creator becomes a workspace coordinator.
- Workspace creation/member routes accept only users already in the same company; there is no backend invitation table or invite-accept endpoint in this implementation.
- Link deletion is permanent. There is no restore, click tracking, analytics endpoint, tag/search filter, or custom alias.
- Public redirects are unauthenticated by design and do not record analytics.
- Workspace/link and shared-link views call the backend. QR image requests require MinIO to be running with an existing configured bucket and valid backend credentials.
- The backend has OTP retry/resend limits, but no general API rate limiter, row-level security, Redis, or job queue.
- `schema.sql` is for a fresh database. The legacy migration `001` must not be run on a database already created from this schema. The simplification migration `002` drops old data and requires a backup.
- Python syntax and the frontend production build were checked during implementation. A live database/API integration test was not run in this environment because psycopg's native `libpq` DLL was blocked by Windows Application Control.
