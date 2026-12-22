# Polly (epub-to-audiobook) — Code Map

Generated 2026-12-22 from a direct read of the working tree at commit `a6a74062535870bb8387ac9dcd2fc3c649dbc9d6` (`v0.17.1`).

## 1. Scope & counts

- Total files in the repository (excluding `.git/`, `node_modules/`, `__pycache__/`): **207**.
- Files read line-by-line: **206** (50,085 lines). The generated lockfile `uv.lock` (1,974 lines) is inventoried but not read line-by-line. Binary assets (3 files: `docs/images/webui.png`, `examples/audiobookshelf.png`, `examples/The_Life_and_Adventures_of_Robinson_Crusoe.epub`, plus 5 test corpus EPUBs) were inventoried by path/size only. `frontend/package-lock.json` was read as part of the frontend partition.
- Commands used for counts: `find . -type f -not -path './.git/*' -not -path './node_modules/*' -not -path './frontend/node_modules/*' -not -path '*/__pycache__/*' | wc -l` → `207`; per-partition `wc -l` summed in a Python walk over the same exclusion set.

| Partition | Files | Lines | Notes |
|---|---:|---:|---|
| Entry spine / packaging | 8 | 836 | `AGENTS.md`, `README.md`, `pyproject.toml`, `main.py`, `main_ui.py`, `cli.py`, `version.py`, package init |
| Core pipeline | 11 | 2,605 | `audiobook_generator/core/` |
| Parsers / config / utils / UI launcher | 17 | 2,600 | `book_parsers/`, `config/`, `utils/`, `ui/` |
| TTS providers | 9 | 2,429 | `tts_providers/` |
| Server (HTTP, auth, storage, providers) | 18 | 5,087 | `audiobook_generator/server/` |
| Frontend SPA | 38 | 12,474 | `frontend/` including tests, configs and `package-lock.json` |
| Tests | 64 | 16,224 | `tests/` including 5 corpus EPUBs and fixtures |
| Docs / examples | 23 | 6,671 | `docs/`, `examples/` |
| Platform / CI / release | 18 | 1,159 | `Dockerfile`, `entrypoint.sh`, compose files, `.github/`, repo hygiene |
| Generated lockfile | 1 | 1,974 | `uv.lock` (inventoried only) |
| **Total** | **207** | **52,059** | Sum closes: 206 read + 1 lockfile = 207 |

## 2. Inventory

Grouped by layer; one line per file or tight file group. Large files are called out with LOC.

### Data / parsing
- `audiobook_generator/book_parsers/epub_book_parser.py` (1,271) — EPUB metadata, spine cleanup, TOC boundary resolution, titles, footnotes, search/replace, zh conversion, chapter splitting.
- `audiobook_generator/book_parsers/epub_reader.py` (132) — hardened `epub.read_epub` wrapper with verified decorative-asset recovery.
- `audiobook_generator/book_parsers/base_book_parser.py` (73) — `ParsedChapter`, `BaseBookParser`, `get_book_parser()` factory (EPUB only).
- `audiobook_generator/book_parsers/language.py` (169) — conservative OPF/text language hints and sampling.
- `audiobook_generator/config/general_config.py` (91), `ui_config.py` (10) — config dataclasses and coercion.
- `audiobook_generator/utils/` — `filename_sanitizer.py` (216), `utils.py` (162), `log_handler.py` (127), `logging_utils.py` (104), `docker_helper.py` (66), `pauses.py` (33).

### Domain / core
- `audiobook_generator/core/audiobook_generator.py` — orchestrator and CLI exit-code contract.
- `audiobook_generator/core/conversion_service.py` — worker lifecycle, progress/ETA, planning, M4B packaging hand-off.
- `audiobook_generator/core/audiobook_generator.py`, `conversion_service.py`, `audio_io.py`, `audio_packager.py`, `audio_tags.py`, `audio_tools.py`, `cover_image.py`, `diagnostics.py`, `job_manifest.py`, `synthesis_log.py`, `__init__.py` — 11 files, 2,605 lines total.
- `audiobook_generator/core/job_manifest.py` — `.eta_manifest.json` compatibility, reuse, atomic commit and folder locking.

### TTS provider boundary
- `audiobook_generator/tts_providers/base_tts_provider.py` (76) and `registry.py` (125) — contract, lazy built-ins, allowlisted entry-point plugins.
- `microsoft.py` (69) — shared Azure/Edge voice and break helpers.
- `azure_tts_provider.py` (466), `edge_tts_provider.py` (448), `gemini_tts_provider.py` (339), `openai_tts_provider.py` (287), `piper_tts_provider.py` (619) — five provider implementations.

### Presentation / server
- `audiobook_generator/server/app.py` (364) — FastAPI factory and ~30 routes, SPA shell and assets mount.
- `audiobook_generator/server/job_manager.py` (963) — admission/idempotency, SQLite queue, scheduler, worker supervision, finalization, cancellation, recovery.
- `audiobook_generator/server/streaming.py` (350) — durable SSE replay, file/artifact serving, bounded ZIP.
- `audiobook_generator/server/worker.py` (617) — spawn-only worker entry points and JSON pipe IPC.
- `audiobook_generator/server/providers.py` (699) — provider catalog, option schema, SSRF-hardened endpoint transport and voice cache.
- `audiobook_generator/server/models.py` (412), `storage.py` (318), `security.py` (244), `db.py` (199), `credentials.py` (172), `_windows.py` (160), `config.py` (156), `job_views.py` (92), `publication.py` (82), `_files.py` (77), `terminal.py` (163) — contracts, persistence, auth/CSRF, storage guards, Windows isolation, log rendering.

### Presentation / frontend
- `frontend/src/App.tsx` (394) — root shell, auth bootstrap, theme/i18n, health poll, history router.
- `frontend/src/Studio.tsx` (661) — upload/recent books, provider + narration controls, chapter inspection, quote, submit.
- `frontend/src/Jobs.tsx` (611) — job list with status filter/pagination and job detail with SSE follow mode and log/terminal pane.
- `frontend/src/CredentialsModal.tsx` (486) — settings dialog for provider credential status/save/clear.
- `frontend/src/SchemaForm.tsx` (465) — schema-driven provider option fields, voice combobox, validation/restore.
- `frontend/src/Submission.tsx` (275) — idempotent submission ticket, lookup/recovery, stale/quote-confirm states.
- `frontend/src/Settings.tsx` (272) — accessible settings dialog shell (focus trap, layout, escape).
- `frontend/src/JobFiles.tsx` (254) — artifact list, verified download, archive link.
- `frontend/src/JobActions.tsx` (194) — cancel/delete/retry with chapter selection and reuse-config handoff.
- `frontend/src/JobDiagnostics.tsx` (161) — diagnostics list and log download/labels.
- `frontend/src/Chapters.tsx` (132) — chapter search/list for job detail.
- `frontend/src/api/client.ts` (216), `sse.ts` (87), `types.ts` (280) — fetch/CSRF client, EventSource stream with polling fallback, API contract types.
- `frontend/src/shared.tsx` (151), `i18n.tsx` (388), `preferences.ts` (152), `style.css` (791) — router/helpers, zh/en i18n, localStorage studio prefs, Tailwind styles.
- `frontend/src/main.tsx`, test helpers/fixtures, 10 test modules, Vite/Vitest/Playwright/tsconfig, `package.json`/`package-lock.json`.

### Entry / CLI / launcher
- `main.py` (7), `main_ui.py` (7), `audiobook_generator/cli.py` (504), `audiobook_generator/version.py` (12), `audiobook_generator/ui/cli.py` (146), `audiobook_generator/server/__main__.py` (4).
- `pyproject.toml` (71), `README.md` (154), `AGENTS.md` (81).

### Platform / CI / release
- `Dockerfile` (43), `entrypoint.sh` (18), three `docker-compose*.yml` examples, `.dockerignore`, `.gitignore`, `.gitattributes`, `.node-version`, `LICENSE`, `forbidden-distributions.txt`.
- `.github/workflows/ci.yml` (310), `prepare.yml` (65), `publish.yml` (216), `.github/release.py` (166), `.github/check_dist.py` (80), `.github/dependabot.yml`, `.github/CODEOWNERS`.

### Docs / examples
- `docs/api.md`, `cli.md`, `development.md`, `docker.md`, `installation.md`, `providers.md`, `releasing.md`, `troubleshooting.md`, `webui.md`, nine release notes (`docs/releases/v0.13.0.md`–`v0.17.1.md`), `examples/submit_book.py` (148), `examples/search_and_replace.example.txt`.

### Tests
- `tests/` (64 files, 16,224 lines): 30 Python unit test modules (629 test methods), server tests (156 methods including quality), `tests/e2e_server.py`, quality corpus and harness.
- `frontend/src/*.test.ts(x)` + `frontend/src/api/sse.test.ts` + `frontend/e2e/smoke.spec.ts` (~78 frontend test cases).

## 3. Architecture

```mermaid
flowchart TB
  subgraph Entry["Entry points"]
    CLI["main.py / audiobook_generator.cli<br/>argparse → GeneralConfig"]
    UI["main_ui.py → ui.cli<br/>uvicorn launcher"]
    SRV["python -m audiobook_generator.server"]
    SPA["frontend SPA<br/>React 19 + Vite"]
  end

  subgraph Core["Core pipeline"]
    GEN["AudiobookGenerator<br/>CLI orchestration"]
    CONV["ConversionService<br/>workers, progress, ETA"]
    PARSE["EPUB parser<br/>book_parsers/"]
    MAN["Job manifest<br/>reuse / lock / atomic commit"]
    AUDIO["Audio I/O + M4B packager<br/>ffmpeg/ffprobe"]
  end

  subgraph TTS["TTS providers"]
    REG["registry + base contract"]
    EDGE["Edge / Azure / OpenAI / Gemini<br/>remote HTTP/websocket"]
    PIPER["Piper local / Docker / Wyoming"]
  end

  subgraph Server["Server subsystem"]
    APP["FastAPI app.py<br/>auth · CSRF · ~30 routes"]
    JM["JobManager<br/>SQLite queue + scheduler"]
    WK["Spawned worker processes<br/>JSON pipe IPC"]
    STR["Streaming<br/>durable SSE · files · ZIP"]
    PROV["providers bridge<br/>schema · SSRF-safe transport"]
    CRED["credentials.json<br/>write-only keys"]
  end

  subgraph Data["Persistence"]
    DB[("SQLite jobs.db<br/>jobs · events · artifacts")]
    OUT[("Output folders<br/>ETA manifest + audio")]
    PREF[("localStorage<br/>prefs · theme · lang")]
  end

  subgraph Ops["CI / release / platform"]
    CI["ci.yml<br/>lint · tests · packaging · container"]
    PREP["prepare.yml<br/>tag → multi-arch OCI"]
    PUB["publish.yml<br/>GHCR · GitHub release · PyPI OIDC"]
    DOCKER["Dockerfile + entrypoint.sh<br/>compose examples"]
  end

  subgraph Tests["Tests"]
    PYTEST["Python unittest + pytest<br/>629 unit + 156 server/quality"]
    FTEST["Vitest + Playwright<br/>component + E2E smoke"]
  end

  CLI --> GEN
  UI --> APP
  SRV --> APP
  SPA -->|"/api fetch + SSE"| APP
  SPA --> PREF
  GEN --> PARSE
  GEN --> CONV
  CONV --> MAN
  CONV --> AUDIO
  CONV --> REG
  REG --> TTS
  APP --> JM
  APP --> STR
  APP --> PROV
  APP --> CRED
  JM --> DB
  JM --> WK
  WK --> GEN
  WK --> MAN
  STR --> DB
  STR --> OUT
  JM --> OUT
  MAN --> OUT
  PROV --> REG
  PROV --> CRED
  CI --> PREP
  PREP --> PUB
  DOCKER --> CI
  Tests --> Core
  Tests --> Server
  Tests --> SPA
```

Legend: no only-local or unmerged files exist in this checkout; all files are tracked on `origin/main`.

### External services and auth

| Service | Endpoint(s) | Auth | Key methods |
|---|---|---|---|
| Edge TTS | `edge_tts.Communicate` websocket | none | `text_to_speech`, pause-aware chunk batching; free |
| Azure Speech | `https://{region}.tts.speech.microsoft.com/cognitiveservices/v1`; token `https://{region}.api.cognitive.microsoft.com/sts/v1.0/issuetoken` | `MS_TTS_KEY` + `MS_TTS_REGION`, cached bearer token ~9 min | `text_to_speech`, SSML builder, 6-attempt retry with `Retry-After` |
| OpenAI / compatible | `https://api.openai.com/v1` or preset/env/compatible base URL | `OPENAI_API_KEY` for official; `OPENAI_COMPATIBLE_API_KEY` otherwise | `text_to_speech`, `/audio/voices` discovery, `prepare_worker_config` |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` | `GOOGLE_API_KEY` or `GEMINI_API_KEY` via `x-goog-api-key` | WAV/PCM validation, `MAX_TOKENS` bisection, retry |
| Piper | local `piper` executable, Docker container, or Wyoming TCP | none | `text_to_speech`, model download/cache, WAV validation |
| Server HTTP API | `127.0.0.1:7860`, ~30 `/api/*` routes + SPA `/` | single shared `ETA_AUTH_TOKEN`; HttpOnly `eta_session` cookie + `X-ETA-CSRF`, or `Authorization: Bearer`; Origin/Host allowlists | `create_app`, `AuthManager`, `SecurityMiddleware` |
| Provider credentials | `<data_dir>/credentials.json` | write-only, env vars take precedence | masked GET status, PUT/DELETE values, worker env injection |
| Docker daemon | local socket via `docker.from_env()` | none | container lookup/wait/remove (`docker_helper.py`) |
| GitHub / GHCR / PyPI | Actions workflows | `GITHUB_TOKEN` / `GH_TOKEN`, OIDC `id-token` for PyPI, environment `release`/`pypi` | tag-triggered prepare, manual publish, digest-verified promotion |

### State management and refresh
- **Server**: SQLite `<data_dir>/jobs.db` (WAL, single writer thread, `synchronous=FULL`) is the source of truth; append-only `job_events` with `last_seq` powers SSE replay (`after_seq`/`Last-Event-ID`); `EventHub` is only a wake signal. Scheduler polls every ≤0.5 s; SSE keepalive 15 s; `VoiceCache` TTL 30 s; uploads/inspections pruned after 24 h.
- **Frontend**: component-local React state plus one i18n context; hand-rolled `history.pushState` router; localStorage keys `eta_lang`, `eta_theme`, `eta_studio_prefs_v1`; health poll every 10 s; SSE with `after_seq` reconnect and 4 s polling fallback after 3 failures; CSRF token is a module singleton.
- **CLI/core**: config object built once from argv, manifest and output folder locks are the durable state; logging is global root-handler based.

## 4. Flow traces

### CLI conversion
`main.py` → `audiobook_generator.cli.main` → `handle_args` (argparse, early `--version`/`--doctor`/`--list_*`, implicit output safety check) → `GeneralConfig` → `_main` → `_run` → `AudiobookGenerator.run` → `ConversionService` → EPUB parser chapters → provider registry → `text_to_speech` per chapter/chunk → ffmpeg/ffprobe validation and merge → optional M4B packaging + tags/cover → `.eta_manifest.json` atomic commit. Exit codes: 0 ok, 1 failure, 2 usage, 3/4 planning/input subcodes, 130 cancelled; JSON mode keeps stdout as one JSON object.

### WebUI job
SPA `Submission`/`Studio` → `api/client.ts` fetch with CSRF/idempotency → FastAPI `app.py` → storage upload + EPUB preflight → `JobManager.create_job` → `POST /api/jobs` (202 + Location) → scheduler claims queued row → spawned worker process runs conversion → JSON pipe events → DB rows + events → SSE `/api/jobs/{id}/events` to SPA → artifacts/files/archive download via `streaming.py` → `finalize` reconciles manifest via `publication.py`.

### Auth and credentials
`GET /api/auth/status` → login with shared token sets HttpOnly SameSite=Strict `eta_session` cookie and returns per-session CSRF; non-GET requests must carry `X-ETA-CSRF` and allowed Origin, or use Bearer token without cookie. Sessions are stored hashed in SQLite, cleared on restart/token change, throttled 8 attempts/60 s/IP. Provider keys: env vars win; otherwise write-only `credentials.json` (0600, atomic replace, symlink/hardlink checked), masked status API, injected into worker env for relevant providers.

## 5. Tests, CI, platform

### Tests
- Python: 30 unit modules / 629 test methods + 20 server/quality files / 156 methods = **785 `def test_` methods** across 44 Python test files (some methods use large `subTest` tables). Patterns: `unittest.TestCase`, `Mock(spec=...)`, real WAV generated with `wave`, real ffmpeg/ffprobe guarded by `skipUnless`, subprocess black-box CLI checks, seeded randomized split invariants, secret-redaction canaries; no stored golden files.
- Frontend: 6 component test files (2,660 lines: `Jobs.test.tsx` 899, `Studio.test.tsx` 819, `Submission.test.tsx` 314, `SchemaForm.test.tsx` 315, `CredentialsModal.test.tsx` 276, `JobDiagnostics.test.tsx` 37), plus `App.test.tsx` and `api/sse.test.ts` and `frontend/e2e/smoke.spec.ts` (325 lines, 5 Playwright tests); Testing Library + jsdom + fake `EventSource`.
- Blind spots: Windows-only native-storage tests skip on POSIX; 4 FFmpeg-gated quality tests; 5 socket-bound live server tests; optional `bash`/`jq`/`sha256sum` skip in packaging tests; CWD-relative fixture paths; no coverage threshold; `preferences.ts`, `shared.tsx`, and `client.ts` helpers lack direct tests.

### CI triggers and release
- `ci.yml`: `push` to `main`, `pull_request`, `workflow_call`; jobs `lint`, `offline-quality`, `frontend` (Node 26.15.0 / 22.22.2), `windows-webui` (Windows 2025, Python 3.13, Playwright E2E), `test` (Python 3.11–3.14), `packaging` (wheel/sdist isolation, `check_dist.py`, `twine check`), `container` (smoke build, UID 1000/99:100, offline preview), aggregate `ci-gate`. Actions pinned to commit SHAs.
- `prepare.yml`: triggered on `v*.*.*` tag pushes by owner `p0n1`; validates tag/version/main, runs reusable CI, builds multi-arch (`linux/amd64,linux/arm64`) OCI artifact.
- `publish.yml`: manual `workflow_dispatch` (`tag`, `run_id`, `target`), owner-gated, verifies prepared artifacts/tag/main, creates GitHub Release and GHCR image digest-verified, optional PyPI upload via OIDC trusted publishing (`pypi` environment). Secret names only: `GH_TOKEN`, implicit `GITHUB_TOKEN`, OIDC `id-token`.
- Platform: Docker build Node 26.15.0 SPA stage → Python 3.11-slim-trixie runtime, non-root UID 1000, entrypoint dispatch for WebUI/CLI commands; compose examples bind localhost only.

## 6. Risks & gaps

### High-impact findings
- **Server API** (`audiobook_generator/server/config.py:54-56`, `providers.py:296-302, 386`): remote OpenAI-compatible endpoints may use plaintext `http://`, sending bearer keys unencrypted; `allow_private` only affects reachability.
- **Server streaming** (`streaming.py:212-221`): synchronous 64 KiB file reads for downloads run on the event loop and can block all SSE/requests; archive downloads hash every artifact twice (`streaming.py:335-336, 289-293`).
- **Job manager** (`job_manager.py:504-507`): IPC frame limit `recv_bytes(4096)` raises unhandled `OSError` on larger frames; all worker `Problem`s collapse to `stale_plan` (`worker.py:592-595`), misreporting source/manifest conflicts.
- **Piper concurrency** (`piper_tts_provider.py:131-158`): fixed Docker container name and lock covers only env check, so parallel jobs can remove/recreate a container in use; Azure buffers whole chapter audio in RAM (`azure_tts_provider.py:181, 220, 245`).
- **Frontend session loop** (`frontend/src/App.tsx:218-221`): health missing `ready` dispatches `session-expired` on every 10 s poll while authenticated; preferences handoff is never cleared (`preferences.ts:11-14, 148-150`); SSE failure counter never resets after 3 errors (`api/sse.ts:49-51, 56-77`).
- **Release automation** (`publish.yml:56, 80, 197`): `verified-<run_attempt>` artifact name breaks partial job reruns because a successful prior `verify` is not re-uploaded under the new attempt; `.gitattributes:1` lacks LF pinning for `entrypoint.sh`, so CRLF checkouts break the container entrypoint; Docker/CI install build backend from PyPI outside `uv.lock` (`Dockerfile:34`, `ci.yml:194, 197`).

### Medium / medium-low gaps
- **Core pipeline** (`audiobook_generator/core/audiobook_generator.py:158, 179-180, 186-188`): if `get_tts_provider` raises in `process_chapter`, `provider` is unbound in `finally`, masking the real error with `UnboundLocalError`; standalone `process_chapter` reuses a book manifest and can overwrite its `selected_chapters`/`status`/`book_ready` (`166-178`). `job_manifest.py:348-356` writes and `os.replace`s the manifest without fsyncing file/directory; `record_file` has no preview guard (`job_manifest.py:382-391`); `finish()` can run twice on its own failure (`374-380`) and a failed retry downgrades `book_ready` (`438-441`); a source change blocks the folder even without `--skip_existing` (`273-274`). `conversion_service.py:261-276` can hang on Ctrl-C if a provider ignores cancellation; manifest write failure after audio publish forces paid redo (`591-593`); raw provider exception text is carried in `ConversionEvent.error` (`586-588, 611-612`); lazy client imports in `diagnostics.py:148-155` can mask failures as `publication_failed`. `audio_io.py:150-177` validates audio by decoding through ffmpeg; `audio_io.py:364-404` streams PCM into one AAC encoder with a 3600 s per-chapter timeout; `audio_packager.py:33-47, 156-157` derives chapter marks from input PCM frames rather than encoded AAC, and cover handling is inconsistent (`audio_packager.py:50-82`, `conversion_service.py:66-74`). `_CHANGED_FIELDS` omits `model_sha256`/`metadata_sha256` (`diagnostics.py:43-51`).
- **Frontend components** (`frontend/src/SchemaForm.tsx:21-25, 39-47`; `Studio.tsx:242, 251, 310-315, 333-338`): `submitted()` includes schema fields marked sensitive, and those values are sent to inspect/quote/create; preferences strip them only for localStorage. `Jobs.tsx` list polls every 5 s while active and filters only the current 50-job page (`Jobs.tsx:289-317, 326-329`); SSE `job_status` can overwrite server truth (`Jobs.tsx:512-520`); `JobDetail` leaves old detail visible while fetching a new job id (`Jobs.tsx:541-583`). `Studio.tsx:55-77` allows a fast double-upload race and matches book metadata without id checks; `Studio.tsx:197-204, 286-308` calls setters during render. `Submission.tsx:14-65` persists a 30-minute `sessionStorage` submission marker; `JobActions.tsx:127` writes reused config into the module-level handoff. `Settings.tsx`, `Chapters.tsx`, `JobFiles.tsx`, `JobActions.tsx` have no dedicated tests.
- **CLI JSON** (`cli.py:469-474`): `--json --list_providers` failure prints no JSON object; doctor JSON lacks `schema_version` (`cli.py:50-51`); `handle_args` returns three types and may raise `SystemExit` from `main`.
- **Parser** (`base_book_parser.py:70`): `get_book_parser` crashes on `None` input; empty chapters share `idx` (`epub_book_parser.py:582-586`); `footnote_mode` unvalidated (`542`); malformed XHTML not wrapped (`epub_book_parser.py:903`).
- **Config/utils** (`filename_sanitizer.py:100-101`): short names bypass collision check; `log_handler.py:111-112` writes logs under CWD; `utils.py`/`pauses.py` marker edge cases.
- **TTS details** (`openai_tts_provider.py:98-116`): explicit official OpenAI base URL drops `OPENAI_API_KEY`; Edge/Azure mishandle `language=None` outside CLI; Piper model download lacks checksum/lock (`piper_tts_provider.py:292-311`).
- **Server security** (`security.py:68-70, 81-87, 100`): both http/https added to Origin set; in-memory IP throttle weak behind proxies; cookie `Secure` depends on trusted-proxy config; sessions never pruned until restart; `verify_owner` swallows `ownership_conflict` (`storage.py:94, 108`); writer-thread exit can hang callers (`db.py:88-103`).
- **Job recovery** (`job_manager.py:271-379, 918-938`): coarse admission lock held across inspection subprocess/DB write and lock held across file unlinks; leftover killed-worker temp dirs block output deletion (`storage.py:100-103`, `job_manager.py:904-906`); Piper container cleanup skipped on SIGKILL.
- **Docs drift** (`docs/api.md:112`, `docs/cli.md:175`): planning subcode lists omit `invalid_model`; `max_chapter_chars` API cap 1,000,000 vs CLI minimum-only (`docs/api.md:61`, `server/models.py:69`); undocumented routes (auth, credentials, provider choices/voices, books list, cover, jobs list/delete); duplicated failed `v0.16.0` notes (`docs/releases/v0.16.0.md`, `v0.16.1.md:3`); built SPA `server/static/` absent in this checkout (`docs/development.md:25`).
- **Platform hygiene**: forbidden-distribution check skips `[zh]` extra and Docker runtime (`ci.yml:218-224`); release scratch files not ignored anywhere; `.dockerignore` misses Piper/ONNX model globs; Python image 3.11 lags tested 3.11–3.14; `.node-version` unmanaged; mutable `:latest` compose tags; CRLF entrypoint risk.
- **Tests**: `split_test.py:13` and `epub_book_parser_test.py:19` relative fixture paths; unskipped tests depend on example EPUB (`epub_book_parser_test.py:27-50`); timing sleeps (`docker_helper_test.py:47`, `edge_tts_provider_test.py:545-552`) can flake; module-global patching limits parallel safety.
- **Version skew**: `pyproject.toml` 0.17.1, `frontend/package.json` 0.17.1, `package-lock.json` 0.17.1, tag `v0.17.1` and docs note align; fork remote `origin` has no tags or GitHub releases (`git ls-remote` shows only `refs/heads/main`; `gh release list` empty).

## 7. Git: local vs remote (refreshed 2026-12-22 via `git fetch --all --prune`)

| Item | Value |
|---|---|
| Branch | `main` tracking `origin/main` at `a6a74062535870bb8387ac9dcd2fc3c649dbc9d6` |
| Ahead / behind `origin/main` | `0 / 0` (refreshed with `git fetch --all --prune`) |
| Working tree | clean (`git status -sb` → `## main...origin/main`; no modified/untracked files) |
| Remotes | `origin` https://github.com/wetw0rks-c0ding/Polly.git; `upstream` https://github.com/p0n1/epub_to_audiobook.git |
| Local tags | 34 tags incl. `v0.17.1` (latest); remote tag list empty on `origin` |
| GitHub releases | none returned by `gh release list -R wetw0rks-c0ding/Polly` (repo public, pushed_at `2026-12-22T06:25:19Z`) |
| Stashes / worktrees | none / single worktree at repo root |
| Untracked classification | 0 untracked files; 0 modified files |

```mermaid
gitGraph
  commit id: "bfa9102 docs unwrap"
  commit id: "c03a9d4 prepare v0.17.0"
  commit id: "af50d10 fix planning subcodes"
  commit id: "a6a7406 prepare v0.17.1" tag: "v0.17.1"
  branch origin/main
  checkout origin/main
  commit id: "a6a7406 (same commit)"
```

Local `main` and `origin/main` point at the same commit; there is no divergence or local-only work. `origin` has no published tags/releases despite local tags and release notes through `v0.17.1`.

## 8. Verification

- Counts derived from a Python walk over all files excluding `.git`, `node_modules`, `__pycache__` (207 files; partition sum 206 + `uv.lock` 1 = 207; line sum 50,085 + 1,974 = 52,059).
- Partition reports were produced by 12 parallel `opencode-go/subq-savant-1.4-free#max` readers, each instructed to read every file in its partition; all 12 reports returned (read-only agents reported they could not write `/tmp/opencode/map-*.md`; `map-tests-server-quality.md` was written to `/tmp/opencode/map-tests-server-quality.md`). The parent also directly read every file under `audiobook_generator/core/`. All 12 partitions are therefore covered.
- Note: `docs/codebase-map.md` itself was created after the file/LOC count; the repository now contains 208 files (207 inventoried + this new map).
- Remote state verified with `git fetch --all --prune`, `git ls-remote --heads --tags https://github.com/wetw0rks-c0ding/Polly.git`, `gh api repos/wetw0rks-c0ding/Polly`, and `gh release list`.
- Not read line-by-line: `uv.lock`; binary assets (`.png`, `.epub`, corpus EPUBs); `frontend/package-lock.json` was read by the frontend reader but not audited field-by-field by the parent.
- Test counts (785 Python methods / ~78 frontend cases) recomputed by regex over test files; counts include methods that run many `subTest` cases.
