# Snip: a team link shortener (a learning project)

Snip lets a company create short links like `snip.to/diwali-mix`, share them through posters, QR codes and chats, and see how many people clicked. Each company is separated by its email domain, and access is controlled by roles.

**I built this to learn how a real multi-tenant backend works**, not to deploy it. I wanted to understand authentication, role-based access, tenant isolation, fast public redirects, rate limiting, object storage, and where a Postgres-only design starts to break under load. This README explains how each part works and why I built it that way.

## Status

| Part | State |
| --- | --- |
| Authentication, invites, companies, workspaces, roles | Built |
| Links, Trash and restore, QR codes, per-link sharing | Built |
| Public redirects, click records, rate limiting | Built |
| Load-test lab (acceptance criteria AC1 to AC13) | Done |
| Module 4: RabbitMQ queues, reports, notifications, email retries (AC14 onwards) | Planned, not built yet |

## Tech stack

| Layer | Technology | Why |
| --- | --- | --- |
| API | FastAPI (Python) | Typed routes, automatic docs at `/docs` |
| Database | PostgreSQL | Main data store, relations and constraints |
| Cache and limiter | Redis (Lua script) | Atomic, fast redirect rate limiting |
| File storage | MinIO (S3-compatible) | Stores generated QR images in a private bucket |
| Email | SMTP (Mailpit in development) | Sign-in codes, invites, password resets |
| Frontend | React + Vite | Single-page app that calls the API |

## Architecture at a glance

```mermaid
flowchart LR
    B[Browser: React app] -->|JSON over HTTP| API[FastAPI backend]
    P[Public visitor or QR scan] -->|GET /code| API
    API --> PG[(PostgreSQL)]
    API --> R[(Redis)]
    API --> M[(MinIO: QR images)]
    API --> S[SMTP / Mailpit]
```

There are two kinds of traffic:

1. **Signed-in traffic** comes from the React app. Every request carries the user's session, and the backend checks who they are and what they may do.
2. **Public traffic** is anyone opening a short link. There's no login and no Snip page. The backend decides where to send them and replies with a redirect.

## Core ideas

**Multi-tenancy by email domain.** A company is identified by its email domain, for example `@acme.in`. Every user belongs to exactly one company. Workspace and link queries are filtered by the signed-in user's company, so one company can never read another's data. Public email domains such as gmail.com can't create a company, and invites only work for addresses on the company's own domain.

**Roles.** There are two levels. The *company role* is set at signup or invite time. The *workspace role* decides what someone can do inside one workspace.

| Role | What they can do |
| --- | --- |
| Admin | Signs the company up. Invites, resends and manages users. Can also create workspaces. |
| Coordinator | Creates workspaces, manages their people, edits any link in their workspaces, shares links, restores from Trash |
| Member | Creates links. Edits and deletes only their own. Sees all links in their workspaces. |
| Viewer | Read-only access to links and stats, either through a workspace or through a single shared link |

Shared permission checks live in one file, `core/access.py`. Routes call these checks instead of repeating the rules, so a rule only has to be right in one place.

## Workflows, step by step

### 1. Sign up (creating a company)

1. The person fills in company name, work email and password in the React app.
2. The frontend calls the signup route on the API.
3. The backend reads the domain from the email and refuses public domains. If a company already exists for that domain, it refuses with a message that doesn't reveal who has an account.
4. A company row and an admin user row are created. The signup user gets the company role `admin`.
5. A verification code is emailed. The person enters it, the backend verifies it, and the account becomes active.
6. A session is created and the user lands in the app.

```mermaid
sequenceDiagram
    participant U as User (React)
    participant A as FastAPI
    participant DB as PostgreSQL
    participant M as SMTP
    U->>A: signup (company, email, password)
    A->>DB: check domain, create company and admin user
    A->>M: send verification code
    U->>A: submit code
    A->>DB: verify code, activate user, create session
    A-->>U: signed in
```

### 2. Sign in

There are several ways in, and all of them end in the same session: email and password, an emailed sign-in code, a magic link, and Google sign-in. Error messages never reveal whether an email has an account. Forgot-password works through an emailed code. Logout ends the session.

### 3. Inviting a teammate (magic link)

There are no temporary passwords.

1. An Admin opens the Invites page and enters the teammate's email, which must be on the company domain.
2. The backend creates an invite and emails a one-time link.
3. The teammate clicks the link. Opening it proves they own that inbox, so no code is needed.
4. The backend accepts the invite once, activates the account and signs them in.
5. The link expires after 24 hours and works only once. Resending replaces the old link with a new one, and the old one stops working.

```mermaid
sequenceDiagram
    participant Ad as Admin
    participant A as FastAPI
    participant DB as PostgreSQL
    participant T as Teammate
    Ad->>A: send invite (email)
    A->>DB: create invite, store hashed token
    A->>T: email with magic link
    T->>A: GET /invites/{token}
    A->>DB: valid, unused, not expired?
    A->>DB: activate user, mark invite used
    A-->>T: signed in
```

### 4. Workspaces and people

A workspace groups the links of one team or campaign. Admins and Coordinators create workspaces and can add or remove people, choosing Member or Viewer inside it. People only see workspaces they belong to. Workspaces can be archived. Only active users of the same company can be added.

### 5. Creating and managing links

1. A Coordinator or Member submits a destination URL and a workspace.
2. The backend checks the user belongs to that workspace and may create links there. It validates the URL, which must be http or https.
3. A short code is generated and saved with the owner, workspace and destination.
4. The destination can be edited later, but **the short code never changes**. That's why a printed QR code keeps working.

Editing and deleting follow ownership: Members can change only their own links, and Coordinators can change any link in their workspace.

### 6. Trash and restore

1. Deleting moves a link to Trash by setting a deleted timestamp. The row stays in the database.
2. From that moment the short link returns `410 Gone`.
3. The link can be restored within 30 days.
4. A cleanup service (`services/cleanup.py`) removes links older than 30 days in Trash, and also deletes old rate-limit windows.

### 7. QR codes

1. A signed-in user asks for the PNG or SVG QR of a link they can see.
2. The backend builds the QR code. It encodes the short link, such as `snip.to/diwali-mix`, **not the destination**.
3. The image is stored in a private MinIO bucket, and the backend serves it from there on later requests.
4. The browser never gets MinIO credentials. Everything goes through the API.

### 8. Sharing one link with a Viewer

There are two ways to give a Viewer access, and both exist:

| | Option A: workspace access | Option B: single-link share |
| --- | --- | --- |
| Who grants it | A Coordinator adds the Viewer to the workspace | The link owner or a Coordinator shares one link |
| What they see | Every link in the workspace | Only that link and its stats |
| How it ends | Removed from the workspace | Access end date (7 days, 30 days or never), or removed |

For Option B, the backend only accepts an active, verified Viewer from the same company. Expiry is enforced when the link is read, by comparing the end date to the current time, so no background job is needed. Viewers see their shares on a "Shared with me" page.

### 9. The public redirect (the hot path)

This is the most performance-sensitive code in Snip.

```mermaid
sequenceDiagram
    participant V as Visitor
    participant A as FastAPI
    participant R as Redis
    participant DB as PostgreSQL
    V->>A: GET /diwali-mix
    A->>R: Lua script: within limits?
    alt over limit
        A-->>V: 429 Too Many Requests
    else allowed
        A->>DB: save counter update in rate_limits
        A->>DB: find link by code
        alt not found
            A-->>V: 404
        else in Trash
            A-->>V: 410 Gone
        else live
            A->>DB: INSERT click (hashed IP)
            A-->>V: 302 Location: destination
        end
    end
```

What happens, in order:

1. **Rate limit.** A Redis Lua script checks two counters: 300 requests per minute per client IP (IPv6 is grouped by `/64`), and 5,000 per minute per short code. Lua runs atomically inside Redis, so two simultaneous requests can't both slip past the limit.
2. **Counter persistence.** The counter update is also saved in the `rate_limits` table in Postgres. Postgres is **not** queried to decide allow or deny. Redis does that.
3. **Find the link** by its unique code.
4. **Answer:** 404 for an unknown code, 410 for a link in Trash, 302 for a live link.
5. **Record the click.** One row is written with the time, link, referrer, device and a **hashed IP**, so raw addresses are never stored. Bot requests and requests with the header `X-Snip-Test-Run: true` are skipped.

I use 302, not 301. Browsers cache a 301 forever, which would lose clicks and make it impossible to change a destination.

If a proxy sits in front of the API, client IP headers such as `X-Forwarded-For` are trusted only from addresses listed in `TRUSTED_PROXY_IPS`. Otherwise anyone could fake their IP and dodge the limiter.

## The scaling lab (AC13)

Module 2 was deliberately built on Postgres alone, so I could watch where it stops scaling. Every redirect meant two writes and one read, and the lab asks the questions that follow from that:

- **Hot rows:** one busy IP, for example a campus Wi-Fi network, means thousands of updates fighting over one counter row.
- **Dead tuples:** every `UPDATE` leaves an old row version behind, so tables bloat until autovacuum catches up.
- **Connection pool:** with a pool of 20, request 21 has to wait, and p95 latency jumps.
- **Fixed-window burst:** a fixed one-minute window allows up to twice the limit around the minute boundary.

I ran the same load script at four levels (10, 100, 500 and 1,000 concurrent users) and recorded p50 and p95 latency, requests per second, connections in use, lock waits, and dead tuples.

| Load | p50 | p95 | Req/s | Observation |
| --- | --- | --- | --- | --- |
| 10 users | _fill in_ | _fill in_ | _fill in_ | _fill in_ |
| 100 users, one IP | _fill in_ | _fill in_ | _fill in_ | _fill in_ |
| 500 users | _fill in_ | _fill in_ | _fill in_ | _fill in_ |
| 1,000 users | _fill in_ | _fill in_ | _fill in_ | _fill in_ |

Moving the limiter decision to Redis was the first fix this lab pointed to.

## API routes

| Method and path | What it does |
| --- | --- |
| `POST /workspaces` | Create a workspace and optionally add members |
| `GET /workspaces` | List the user's workspaces |
| `GET /workspaces/{id}/members` | List workspace members |
| `POST /workspaces/{id}/members` | Add a member or viewer |
| `PATCH /workspaces/{id}/members/{user_id}` | Change a member's workspace role |
| `DELETE /workspaces/{id}/members/{user_id}` | Remove a member |
| `POST /workspaces/{id}/archive` | Archive a workspace |
| `POST /links` | Create a link (`destination`, `workspace_id`) |
| `GET /links?workspace_id={id}` | List links in a workspace |
| `GET /links/trash?workspace_id={id}` | List links in Trash |
| `GET /links/{id}` | View a link if visible to the user |
| `PATCH /links/{id}` | Update destination or title if permitted |
| `DELETE /links/{id}` | Move a link to Trash |
| `POST /links/{id}/restore` | Restore within 30 days |
| `GET /links/{id}/qr.png` and `qr.svg` | Generate or fetch the stored QR image |
| `POST /links/{id}/shares` | Share a link (`email`, optional `days`: 7, 30 or null) |
| `GET /links/{id}/shares` | List active shares |
| `DELETE /links/{id}/shares/{user_id}` | Revoke a share |
| `GET /shared-with-me` | Links shared with the signed-in user |
| `GET /admin/users` | List pending invites (Admin) |
| `POST /admin/users` | Send an invite (Admin) |
| `POST /admin/users/{id}/resend` | Replace and resend an invite (Admin) |
| `GET /invites/{token}` | Accept a valid invite once and sign in |
| `GET /{code}` or `HEAD /{code}` | Public redirect |

Signup, sign-in, verification, password reset and logout live in `routers/auth.py`. Open `/docs` on the running backend for the full list.

## Code layout

| File | Purpose |
| --- | --- |
| `Backend/schema.sql` | Tables for companies, users, workspaces, links, sharing and authentication |
| `Backend/app/main.py` | Creates the FastAPI app and registers routes |
| `Backend/app/routers/auth.py` | Signup, sign-in, verification, password reset, logout |
| `Backend/app/routers/workspaces.py` | Workspace creation, listing, members, archiving |
| `Backend/app/routers/links.py` | Link creation, listing, editing, Trash, restore |
| `Backend/app/routers/shares.py` | Create, list and revoke shares |
| `Backend/app/routers/redirect.py` | Public short-code redirects |
| `Backend/app/core/access.py` | Membership, visibility and edit-rights checks |
| `Backend/app/core/rate_limit.py` | Redis Lua limits and Postgres counter persistence |
| `Backend/app/core/storage.py` | QR generation and MinIO read/write |
| `Backend/app/services/clicks.py` | Writes one click row per eligible redirect |
| `Backend/app/services/cleanup.py` | Removes old Trash links and old rate-limit windows |
| `Backend/app/schemas/models.py` | Request data shapes |

## Run it locally

1. Create a PostgreSQL database and load the schema:

   ```powershell
   cd Backend
   psql -d snip -f schema.sql
   ```

2. Create a virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Copy `Backend/.env.example` to `Backend/.env` and set:

   ```env
   DATABASE_URL=dbname=snip
   JWT_SECRET=replace-with-a-long-random-value
   SMTP_HOST=localhost
   SMTP_PORT=1025
   FRONTEND_URL=http://localhost:3000
   SHORT_BASE_URL=http://localhost:8000
   MINIO_ENDPOINT=localhost:9000
   MINIO_ACCESS_KEY=your-bucket-access-key
   MINIO_SECRET_KEY=your-bucket-secret-key
   MINIO_BUCKET=snip-qrs
   MINIO_SECURE=false
   REDIS_URL=redis://localhost:6379/0
   TRUSTED_PROXY_IPS=
   ```

   Start MinIO, create a private `snip-qrs` bucket and an access key limited to it, and start Redis. Set `TRUSTED_PROXY_IPS` only to proxy IPs you control. Never commit `.env`.

4. Copy `Frontend/.env.example` to `Frontend/.env`. Keep `VITE_SHORT_LINK_BASE_URL` equal to `SHORT_BASE_URL`.

5. Start the API from `Backend`:

   ```powershell
   uvicorn app.main:app --reload
   ```

6. In a second terminal, from the repository root:

   ```powershell
   cd Frontend
   npm install
   npm run dev
   ```

## Migrations

- `001_rename_workspace_tenant.sql` is for an older layout. Don't run it on a database created from `schema.sql`.
- `002_simplify_links.sql` removes old click and trash data. Back up first.
- For an existing database that already matches the current schema, apply `004` to `008` in order (invites, Redis counters, company normalization, Trash, click records). Migration `007` checks that each link's company matches its workspace before removing the redundant `links.company_id`.

## What I learned

- Why a short link must return **302**, not 301, and why the QR code holds the short link rather than the destination.
- How **tenant isolation** works: scoping every query by company, and keeping access rules in one shared place.
- How **magic-link invites** replace temporary passwords, and why a link must be single use and expire.
- How a **fixed-window rate limiter** works, why Lua in Redis makes it atomic, and why a Postgres counter becomes a hot row under load.
- How to store files outside the database with **MinIO** and serve them only through the authenticated API.
- How to read a load test: hot rows, dead tuples, pool exhaustion and burst behaviour.

## Roadmap: Module 4 (not built yet)

The next step is moving slow work off the request path with RabbitMQ:

- Click recording behind a queue, so a redirect never waits for Postgres
- Background PDF and CSV reports
- In-app and email notifications
- Email retries with a dead-letter queue
- Idempotent consumers, so a redelivered message has no second effect

None of this is implemented in the current code.

## Not included

Custom aliases and tags are not part of this build. Billing, SSO and custom domains were never in scope.