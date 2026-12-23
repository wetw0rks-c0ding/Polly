# Editable Local Speech Servers Implementation Plan

> **For agentic workers:** Execute task by task with TDD. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Editable local speech server rows (URL, key, Save, Clear, Test connection) in Settings, persisted server-side with SSRF-safe validation.

**Architecture:** A new `EndpointStore` owns `<data_dir>/endpoints.json` (0600, atomic) and merges stored entries into the live `ServerConfig.openai_endpoints` map; FastAPI routes expose list/save/delete/test; the Settings modal gains form rows reusing the existing panel/input styles.

**Tech Stack:** Python 3.11+ (`httpx`, FastAPI, pydantic v1-style models), React 19 + Vitest, existing `ProfileTransport` and `_discovery_ids` machinery.

**Spec:** `docs/superpowers/specs/2026-12-23-local-endpoint-settings-design.md`

## Global Constraints

- Never delete, overwrite, truncate, drop or destroy data without explicit user approval naming the exact target.
- Keys are write-only: never returned by any API, never logged, never written into manifests.
- `OPENAI_API_KEY` never goes to non-official endpoints.
- Keep the pinned-IP SSRF transport rules: exact scheme/host/port, path allowlist, no redirects, identity encoding, size caps.
- Single unwrapped lines for Markdown docs; no new runtime dependencies.

## Review Focus

- Metadata/link-local addresses (`169.254.169.254`, `::ffff:169.254.169.254`) rejected even when `allow_private` is true and even if a hostname resolves to them.
- Env-managed endpoint ids cannot be overwritten or deleted through the API.
- A key typed into the UI is never echoed back or persisted anywhere except the 0600 store.
- Discovery failures (server has no `/models` or `/audio/voices`) still let the user Save and use manual model/voice.
- Concurrent Save/Test while a conversion is running must not corrupt the store (atomic write) and the live map update must be lock-protected.

---

### Task 1: Endpoint store and list/save/delete API

**Files:**
- Create: `audiobook_generator/server/endpoints.py`
- Modify: `audiobook_generator/server/app.py`, `audiobook_generator/server/models.py`, `audiobook_generator/server/config.py`
- Test: `tests/audiobook_generator/server/test_endpoints.py` (new)

**Interfaces:**
- Consumes: `ServerConfig.data_dir`, `config.openai_endpoints`, `_files.checked_file`/`private_directory`, `server.security` auth.
- Produces: `EndpointStore(data_dir, config)` with `list() -> list[dict]`, `save(id, url, key, allow_private) -> dict`, `delete(id) -> None`, `validate_url(url, allow_private) -> httpx.URL`; API `GET/PUT /api/settings/endpoints`, `DELETE /api/settings/endpoints/{id}`.

- [ ] **Step 1: Write failing tests** in `tests/audiobook_generator/server/test_endpoints.py` using `TestClient(create_app(ServerConfig(output_root=temp)))`: list shows built-in ollama/lmstudio as `source: env` (or `builtin`); save a loopback custom endpoint with a canary key returns `has_key: true` and never the key; `/api/providers` afterwards includes the new endpoint id; delete removes it; saving `http://169.254.169.254/v1` returns 422 `forbidden_address`; saving `http://192.168.1.20:8880/v1` without `allow_private` returns 422 and with it succeeds; saving id `official` or an env-managed id returns 409 `env_managed`; the store file mode is 0600 on POSIX.
- [ ] **Step 2: Run and observe RED.**
- [ ] **Step 3: Implement** `EndpointStore` with a lock, JSON `{"version":1,"endpoints":{id:{url,key?,allow_private,label?}}}`, `_load`/`_write` using `checked_file`-style no-follow reads and `os.replace`; `validate_url` enforces http(s), no userinfo/query/fragment, and resolves the host to reject link-local/multicast/unspecified always and private/loopback unless allowed (loopback always). `ServerConfig.__post_init__` loads stored entries after `profiles()` and records their ids as stored (env ids win). Add pydantic request models and the three routes, with `Problem` errors (`forbidden_address`, `env_managed`, `invalid_endpoint`, `invalid_url`).
- [ ] **Step 4: Run GREEN** `~/.local/bin/uv run --offline --no-sync python -m pytest tests/audiobook_generator/server/test_endpoints.py tests/audiobook_generator/server/test_policy.py -q`.
- [ ] **Step 5: Commit** the five files with explicit git identity.

### Task 2: Test-connection probe

**Files:**
- Modify: `audiobook_generator/server/endpoints.py`, `audiobook_generator/server/app.py`, `audiobook_generator/server/models.py`, `audiobook_generator/server/providers.py`
- Test: `tests/audiobook_generator/server/test_endpoints.py`

**Interfaces:**
- Consumes: `ProfileTransport`, `_discovery_ids` parsing rules, `Endpoint`.
- Produces: `EndpointStore.test(url, key, allow_private) -> dict` `{ok, models, voices, error}`; `POST /api/settings/endpoints/test`.

- [ ] **Step 1: Write failing tests** with a fake loopback HTTP server: test returns `ok: true` with its models/voices; a server without `/audio/voices` returns `ok: true, voices: []` and a warning-compatible shape; `http://169.254.169.254/v1` returns `ok: false, error: "forbidden_address"`; connection refused returns `ok: false, error: "connection_failed"`; a canary `OPENAI_API_KEY` in env never appears in the request headers received by the fake server.
- [ ] **Step 2: Observe RED.**
- [ ] **Step 3: Implement** the probe by refactoring `_discovery_ids` into a reusable function taking `(item, url, key, path, keys)` and calling it for `/models` and `/audio/voices`, tolerating 404 on either; map errors through the existing diagnostics.
- [ ] **Step 4: Run GREEN** the new tests plus `tests/audiobook_generator/server/test_policy.py`.
- [ ] **Step 5: Commit** the changed files.

### Task 3: Settings UI rows

**Files:**
- Modify: `frontend/src/CredentialsModal.tsx`, `frontend/src/api/client.ts`, `frontend/src/api/types.ts`, `frontend/src/i18n.tsx`
- Test: `frontend/src/CredentialsModal.test.tsx`

**Interfaces:**
- Consumes: the Task 1/2 routes.
- Produces: `api.endpoints()`, `api.saveEndpoint(body)`, `api.deleteEndpoint(id)`, `api.testEndpoint(body)`; a `LocalServers` section component rendering one row per endpoint.

- [ ] **Step 1: Write failing Vitest cases**: rows render URL inputs pre-filled from the API; Save posts `{id, url, key, allow_private}` and shows Saved; Test connection shows Testing then "Reachable · N voices · M models" on success and a mapped error on failure; Clear calls delete and removes the row; the key input is `type=password` and is cleared after save; the private-network checkbox appears for non-loopback URLs.
- [ ] **Step 2: Observe RED** with `npm --prefix frontend test`.
- [ ] **Step 3: Implement** the API client methods/types and the section, reusing the existing `panel`, `fields`, `row` and button classes; keep the Piper guide below it; add zh/en strings via the existing `t()`.
- [ ] **Step 4: Run GREEN** `npm --prefix frontend test` and `npm --prefix frontend run typecheck`.
- [ ] **Step 5: Commit** the frontend files.

### Task 4: Docs and end-to-end proof

**Files:**
- Modify: `docs/webui.md`, `docs/providers.md`
- Test: extend `tests/audiobook_generator/server/test_endpoints.py` with one fake-server round trip: test → save → appears in `/api/providers` → delete.

**Interfaces:**
- Consumes: Tasks 1-3.
- Produces: documented UI flow plus the round-trip regression test.

- [ ] **Step 1: Add the round-trip test and observe it pass** (it should be green once Tasks 1-2 land; if not, that is a real gap to fix).
- [ ] **Step 2: Update docs** in single unwrapped lines: replace the "URLs only from the environment" paragraph with the new UI flow, keep the env-var path documented as read-only precedence, and state the address policy (loopback allowed, private only with the toggle, link-local always refused).
- [ ] **Step 3: Run the full local verification** `~/.local/bin/uv run --offline --no-sync python -m pytest -q --ignore=tests/audiobook_generator/server/test_live.py`, `npm --prefix frontend test`, and Ruff.
- [ ] **Step 4: Commit** docs and the test.
