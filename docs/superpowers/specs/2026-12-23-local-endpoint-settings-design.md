# Editable Local Speech Servers In Settings

Status: approved by explicit user request (2026-12-23, with screenshots of the current Settings modal). Mockup shown in chat: rows for Ollama, LM Studio and a custom OpenAI-compatible server with URL input, API key input, Save and Test connection.

## Overview

Today the Settings modal shows self-hosted/local services as read-only copyable snippets (`frontend/src/CredentialsModal.tsx:458-475`), and server URLs are accepted only from the environment to prevent SSRF (`docs/webui.md:92-100`). The user wants the same editable form UX as the cloud key panels: type the URL and API key, Save, and Test connection. The server must keep strict SSRF validation while allowing an authenticated operator to add local endpoints.

## Goals

- Settings shows editable rows for Ollama (`http://localhost:11434/v1`), LM Studio (`http://localhost:1234/v1`) and any custom OpenAI-compatible server, each with URL, write-only API key, Save, Clear and Test connection.
- Save persists to `<data_dir>/endpoints.json` (0600, atomic replace, symlink/hardlink checked) and takes effect in the running server without restart.
- Test connection probes the URL through the existing pinned-IP `ProfileTransport` and reports reachability plus discovered models/voices, or a safe error code.
- Validation keeps SSRF defenses: http(s) only, no userinfo/query/fragment, reject link-local, multicast, unspecified and metadata addresses always; private/loopback only when the endpoint is marked local (`allow_private` true for private LAN, loopback always allowed).
- The official OpenAI endpoint and cloud providers are untouched; `OPENAI_API_KEY` is never sent to these endpoints.

## Non-Goals

- Saving arbitrary public endpoints as cloud providers, or replacing cloud credential storage.
- Runtime editing of the official endpoint or `ETA_OPENAI_ENDPOINTS`-managed profiles (env still wins and is read-only in the UI, consistent with credentials).
- Auto-discovery of LAN servers.
- Redesigning the rest of the Settings modal.

## User Scenarios

1. A user runs Ollama locally, opens Settings, sees the Ollama row pre-filled with the loopback URL, optionally pastes a key, clicks Test connection, sees "Reachable · N voices", clicks Save, and the Studio endpoint list includes it.
2. A user runs Kokoro-FastAPI on their LAN at `http://192.168.1.20:8880/v1`, enters the URL, ticks "Allow private network", tests, and saves; the server refuses the address without the tick.
3. A user enters `http://169.254.169.254/v1`, the test returns a forbidden-address error, and nothing is saved.
4. A user clears a saved endpoint and it disappears from Studio after the response.

## Functional Requirements

- FR1: `GET /api/settings/endpoints` returns configured endpoints with id, url, label, local flag, has_key, allow_private and source (`env` read-only or `stored`). Keys are never returned.
- FR2: `PUT /api/settings/endpoints` accepts `{id, url, key?, allow_private?}` with id matching `[A-Za-z0-9_-]{1,64}`, validates the URL and address class, writes the store atomically and updates the live profile map. Ids from environment profiles are rejected with 409 `env_managed`.
- FR3: `DELETE /api/settings/endpoints/{id}` removes a stored endpoint; env-managed ids are rejected.
- FR4: `POST /api/settings/endpoints/test` accepts `{url, key?, allow_private?}` and returns `{ok, models, voices, error?}` without persisting anything. It uses `ProfileTransport` semantics (pinned address, path allowlist `/models`, `/audio/voices`, no redirects, identity encoding, size caps, 5 s timeout) and maps failures to the existing safe diagnostic vocabulary.
- FR5: Address policy: loopback always allowed; RFC1918/ULA private addresses only when `allow_private` is true; link-local (including 169.254.169.254), multicast, unspecified always rejected. `openai_endpoints` entries saved from the UI must satisfy the same policy at save time and at probe time.
- FR6: The Settings section renders one row per endpoint with URL input, password key input, Save, Test connection, Clear (when stored), an "Allow private network" checkbox for non-loopback hosts, and inline status (`Testing…`, `Reachable · N voices · M models`, or a mapped error message). Existing cloud key panels and Piper guide remain unchanged.
- FR7: Studio's endpoint choices refresh after save/delete through the existing provider catalog refresh (`onUpdated`).

## Success Criteria

- Against a fake loopback OpenAI-compatible server, the user can test (reports reachable with its voices), save, see it in `/api/providers`, and delete it, all without restarting the server.
- Without the private-network checkbox, `http://192.168.1.20:8880/v1` is refused by both test and save; `http://169.254.169.254/v1` is refused even with the checkbox.
- `OPENAI_API_KEY` never appears in any request to a saved endpoint, in the API responses, or in `endpoints.json` for endpoints saved with a different key.
- All existing server, provider and frontend tests keep passing.

## Assumptions

- A single shared auth token protects the WebUI, so an authenticated operator may manage endpoints; address-class validation is the SSRF boundary, not URL secrecy.
- The store merges with, and never overrides, environment profiles of the same id.
- Endpoint keys saved in `endpoints.json` are write-only like provider credentials; environment variables still take precedence.
