# Local TTS Support For LM Studio, Ollama, And Homelab Servers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add first-class local OpenAI-compatible TTS support for Ollama, LM Studio speech frontends, and homelab servers without cloud keys while preserving existing paid OpenAI, Piper, Edge, Azure, Gemini, and job-manifest behavior.

**Architecture:** Extend the existing `openai` provider and its preset table instead of creating duplicate providers. Local endpoint classification drives keyless auth, local/free pricing, CLI preset choices, and built-in server profiles; bounded discovery adds model and voice choices with manual fallbacks.

**Tech Stack:** Python 3.11+, `httpx`, `openai` SDK already in use, FastAPI/SQLite server, pytest/unittest, React SchemaForm server-driven options (no new frontend dependencies).

**Spec:** `docs/superpowers/specs/2026-12-22-local-tts-support-design.md`

## Global Constraints

- Keep existing provider id `openai`; do not rename CLI flags, manifest fields, or the `Endpoint` dataclass field order/names that server code and tests construct.
- Never send `OPENAI_API_KEY` to non-official endpoints; public compatible endpoints still require `OPENAI_COMPATIBLE_API_KEY`.
- Private LAN reachability stays behind server profile `allow_private: true` or loopback; do not widen SSRF transport rules.
- No new runtime dependencies; tests must never call real paid or external TTS services.
- All Markdown paragraphs and list items in docs are single unwrapped lines.
- Preserve existing Python exit codes and JSON-only `--json` stdout contract.

## Review Focus

- `OPENAI_BASE_URL` legacy users with an existing `OPENAI_API_KEY`: local classification must not accidentally leak the official key to a non-official URL.
- Empty/partial discovery responses and endpoints without `/audio/voices` or `/v1/models`: UI/CLI must still permit explicit model/voice entry and show a fallback warning.
- Ollama `phonon` returning WAV while callers expect the selected format: default preset output format and ffmpeg validation must prevent mislabeled or corrupt chapters.
- LAN URLs and server profiles: private IP reachability stays explicitly gated by `allow_private`, and preset overrides cannot create duplicate or invalid profile ids.
- Saved manifests and retries: adding preset fields must not alter existing Kokoro/LocalAI/Chatterbox or official OpenAI fingerprints unexpectedly.

---

### Task 1: Preset table and provider defaults

**Files:**
- Modify: `audiobook_generator/tts_providers/openai_tts_provider.py`
- Modify: `audiobook_generator/cli.py`
- Test: `tests/audiobook_generator/tts_providers/openai_tts_provider_test.py`
- Test: `tests/args_test.py`

**Interfaces:**
- Consumes: existing `Preset`, `PRESETS`, `OpenAITTSProvider.__init__`, `cli.handle_args` argparse surface.
- Produces: `Preset` fields `url, model, voice, output_format, label`; `PRESETS` keys `kokoro`, `localai`, `chatterbox`, `ollama`, `lmstudio`; `OpenAITTSProvider` uses preset `output_format` default when config has none; CLI `--openai_preset` accepts all `PRESETS` keys.

- [ ] **Step 1: Write failing provider preset tests** in `tests/audiobook_generator/tts_providers/openai_tts_provider_test.py`: `test_ollama_preset_defaults_to_phonon_wav` constructs a `GeneralConfig` with `tts="openai", openai_preset="ollama", voice_name="Zoey"` and asserts `config.model_name == "phonon"`, `config.output_format == "wav"`, provider `get_output_file_extension() == "wav"`; `test_lmstudio_preset_requires_explicit_model_and_voice` asserts missing model raises `ValueError`; `test_existing_presets_keep_defaults` asserts kokoro URL/model/voice/format and localai/chatterbox defaults.
- [ ] **Step 2: Run the provider tests and verify they fail** with `python -m pytest tests/audiobook_generator/tts_providers/openai_tts_provider_test.py -q` (or unittest selector) because `ollama`/`lmstudio` are unknown and `output_format` preset default is absent.
- [ ] **Step 3: Implement preset fields and defaults** in `openai_tts_provider.py`: extend `Preset` with `output_format: str | None = None` and `label: str = ""` after existing fields; set entries `ollama: Preset("http://localhost:11434/v1", "phonon", None, "wav", "Ollama Phonon (local)")` and `lmstudio: Preset("http://localhost:1234/v1", None, None, "mp3", "LM Studio local TTS")` (LMS_Speaks users override the URL to 8880); in `OpenAITTSProvider.__init__` default `config.model_name`/`config.voice_name` to `preset.model`/`preset.voice` where present, and `config.output_format` to `preset.output_format or "mp3"`. Keep `validate_config` requiring model and voice.
- [ ] **Step 4: Add CLI test** `test_list_providers_preset_choices_include_local` in `tests/args_test.py` that invokes `--help` or parses `--openai_preset ollama` and asserts `ollama`/`lmstudio` accepted; update `cli.py` to derive `--openai_preset` choices from `tuple(PRESETS)` via a lazy import after early `--doctor`/`--version` handling so diagnostics still do not import provider clients.
- [ ] **Step 5: Run focused tests and commit** with `python -m pytest tests/audiobook_generator/tts_providers/openai_tts_provider_test.py tests/args_test.py -q` then `git add audiobook_generator/tts_providers/openai_tts_provider.py audiobook_generator/cli.py tests/audiobook_generator/tts_providers/openai_tts_provider_test.py tests/args_test.py && git commit -m "feat(tts): add ollama and lmstudio openai presets"`.

### Task 2: Keyless local endpoints and local pricing

**Files:**
- Modify: `audiobook_generator/tts_providers/openai_tts_provider.py`
- Modify: `audiobook_generator/server/providers.py`
- Test: `tests/audiobook_generator/tts_providers/openai_tts_provider_test.py`

**Interfaces:**
- Consumes: `resolve_endpoint(config) -> Endpoint`, `Endpoint(url, official, local_preset, key, discovery_key)`, `is_free()`, `get_cost_estimate()`.
- Produces: `_local_host(host: str) -> bool`; `is_local_endpoint(url: httpx.URL, preset: str | None = None) -> bool`; `is_local_preset(url, preset)` remains as a compatibility wrapper; local endpoint resolution sets `key="not-needed"` when no compatible key is set; loopback/local-name presets report `CostEstimate("free", 0.0, "Local OpenAI-compatible endpoint")`, while keyless private-LAN endpoints keep `CostEstimate("unknown")`.

- [ ] **Step 1: Write failing tests** in `openai_tts_provider_test.py`: `test_private_lan_endpoint_is_keyless_with_unknown_cost` (`--openai_base_url http://192.168.1.20:8004/v1`, no keys -> `Endpoint.key == "not-needed"`, `is_free() is False`, `get_cost_estimate(...).kind == "unknown"`); `test_local_preset_never_sends_openai_key` (set `OPENAI_API_KEY=canary`, `OPENAI_COMPATIBLE_API_KEY` unset, preset `ollama` -> `Endpoint.key == "not-needed"` and `discovery_key is None`); `test_public_compatible_endpoint_requires_key` (`https://tts.example.com/v1` no compatible key -> provider client raises `ValueError` mentioning `OPENAI_COMPATIBLE_API_KEY`); `test_local_host_rules` covers `localhost`, `127.0.0.1`, `[::1]`, `.local`, `.lan`, single-label `ollama`, rejects `api.openai.com` and `8.8.8.8`.
- [ ] **Step 2: Run tests and verify failure** with focused pytest command.
- [ ] **Step 3: Implement classification and precedence** in `openai_tts_provider.py`: `_local_host` lowercases/strips trailing dot, accepts explicit local hostnames/suffixes and `ipaddress.ip_address(host).is_loopback or .is_private`; `is_local_endpoint` accepts a loopback host with a known preset, or a local host for any compatible URL; `resolve_endpoint` keeps official branch first, then `OPENAI_COMPATIBLE_API_KEY`, then local keyless `"not-needed"`, then legacy `OPENAI_BASE_URL` warning branch, else no key. Keep `local_preset=is_local_preset(url, config.openai_preset)` for the `local_preset` field and free pricing (loopback or matching preset name only), while the keyless branch uses `is_local_endpoint(url, config.openai_preset)` (which also covers private LAN IPs and local hostnames). Update imports in `server/providers.py` from `is_local_preset` to `is_local_endpoint` for key discovery only while retaining the wrapper for existing tests.
- [ ] **Step 4: Run provider and server provider tests** `python -m pytest tests/audiobook_generator/tts_providers/openai_tts_provider_test.py tests/audiobook_generator/server/test_policy.py -q`, confirm existing pricing/legacy tests still pass, and commit `feat(tts): allow keyless local openai-compatible endpoints`.

### Task 3: Server built-in local profiles and option defaults

**Files:**
- Modify: `audiobook_generator/server/config.py`
- Modify: `audiobook_generator/server/providers.py`
- Test: `tests/audiobook_generator/server/test_policy.py`
- Test: `tests/audiobook_generator/server/test_jobs.py`

**Interfaces:**
- Consumes: `ServerConfig.__post_init__` calls `profiles(extra)`, `fields(config, name)`, `build_general_config(...)`.
- Produces: built-in profiles `ollama` and `lmstudio` in `config.openai_endpoints`; `ETA_OPENAI_ENDPOINTS` may override those two ids but not `official`; server options defaults read model/voice/output_format from `PRESETS`.

- [ ] **Step 1: Write failing profile tests** in `test_policy.py`: `test_profiles_include_local_presets` asserts `ServerConfig().openai_endpoints` contains `ollama` with URL `http://localhost:11434/v1` and preset `ollama`, and `lmstudio`; `test_profiles_allow_known_local_preset_overrides` passes `ETA_OPENAI_ENDPOINTS` `{"ollama":{"url":"http://192.168.1.2:11434/v1","preset":"ollama","label":"LAN Ollama","allow_private":true}}` and asserts override accepted; `test_profiles_reject_unknown_preset_and_duplicate` asserts unknown preset and duplicate official raise `ValueError`.
- [ ] **Step 2: Run profile tests and verify failure.**
- [ ] **Step 3: Implement profiles** in `server/config.py`: inside `profiles(extra)` import `PRESETS` locally; seed `result` with `official` plus `ollama`/`lmstudio` entries built from `PRESETS` using keys `url`, `preset`, `label`; allow extra entries with ids `ollama`/`lmstudio` to replace seeded entries while rejecting `official` and duplicates inside extra; replace hardcoded preset tuple with membership in `PRESETS`. Keep `key_env` validation and wildcard checks.
- [ ] **Step 4: Add option-default tests** in `test_jobs.py`/`test_policy.py`: `test_openai_ollama_profile_defaults_phonon_wav` builds provider schema/options for endpoint `ollama` and asserts default model `phonon`, output format `wav`, no credential required; `test_openai_lmstudio_profile_requires_model_and_voice` asserts missing fields raise `invalid_model_options` or schema prompts. Update `server/providers.py` option defaults to use `PRESETS[preset].model`, `.voice`, `.output_format` instead of only `kokoro` special-casing.
- [ ] **Step 5: Run server policy, provider, jobs targeted tests, then commit** `feat(server): add built-in ollama and lmstudio endpoint profiles`.

### Task 4: Model and voice discovery with manual fallback

**Files:**
- Modify: `audiobook_generator/server/providers.py`
- Modify: `audiobook_generator/tts_providers/openai_tts_provider.py`
- Test: `tests/audiobook_generator/server/test_policy.py`
- Test: `tests/audiobook_generator/tts_providers/openai_tts_provider_test.py`

**Interfaces:**
- Consumes: `ProfileTransport`, `discover(config, identifier) -> tuple[list[str], str]`, `VoiceCache.get(identifier)`, `choices()` model/voice branches.
- Produces: `discover_models(config, identifier) -> tuple[list[str], str]` returns `({data:[{id}], models:[...]} ids, "live")` or preset fallback `("fallback")`; `choices()` for `source == "models"` uses live/fallback discovery for non-official endpoints; voice fallback for `ollama`/`lmstudio` returns empty list with `fallback` provenance instead of cloud voice names, while kokoro keeps `af_bella` and official keeps `get_openai_supported_voices()`.

- [ ] **Step 1: Write failing server discovery tests** using `unittest.mock.patch` on `server.providers.httpx.Client` returning fake `/models` and `/audio/voices` JSON: `test_model_discovery_parses_openai_data_list`, `test_model_discovery_falls_back_to_preset_default` (Ollama -> `["phonon"]`), `test_voice_discovery_falls_back_empty_for_local_preset` (Ollama/lmstudio -> `[]`, provenance `fallback`), `test_choices_model_uses_discovery_for_local_endpoint`. Add provider test `test_openai_compatible_voice_discovery_failure_is_empty_for_ollama` for `list_openai_compatible_voices`.
- [ ] **Step 2: Run tests and verify failure.**
- [ ] **Step 3: Implement bounded discovery** in `server/providers.py`: add `discover_models` using `ProfileTransport`, 5 s timeout, no redirects, header `discovery_key`, response cap <= 2 MiB and <= 512 identifiers matching existing regex; parse `data` or `models` list of strings/objects with `id`; reject malformed as fallback. Use `PRESETS` fallback model (`phonon` for ollama; `tts-1` for kokoro; known OpenAI models for official/other). In `choices()` replace hardcoded `source == "models"` branch with discovery; keep provenance/warning code. In `openai_tts_provider.py` add `VOICE_FALLBACKS` mapping so `ollama`/`lmstudio` return `[]` on discovery failure and `list_openai_compatible_voices` preserves `af_bella` for kokoro and cloud suggestions otherwise.
- [ ] **Step 4: Run focused tests, confirm manual `--voice_name`/`model_name` validation still accepts values when choices are empty**, and commit `feat(tts): discover local model and voice choices`.

### Task 5: Documentation and end-to-end proof

**Files:**
- Modify: `docs/providers.md`
- Modify: `docs/webui.md`
- Modify: `docs/troubleshooting.md`
- Modify: `README.md`
- Test: `tests/audiobook_generator/server/test_policy.py` (docs/example assertions if present) or add a small fake-server integration test in `tests/audiobook_generator/tts_providers/openai_tts_provider_test.py`.

**Interfaces:**
- Consumes: implemented presets, keyless rules, server profiles, discovery.
- Produces: user-facing recipes and a regression test proving a fake loopback OpenAI-compatible server works end to end without `OPENAI_API_KEY`.

- [ ] **Step 1: Write the fake-local integration test** `test_loopback_openai_compatible_tts_uses_no_cloud_key` in `openai_tts_provider_test.py`: use a local `http.server` in a thread on `127.0.0.1` or mocked `OpenAI` client; assert request Authorization is never `Bearer <OPENAI_API_KEY>` canary, `POST /v1/audio/speech` payload uses preset model/voice/format, output WAV validates with `validate_playable_audio` if ffmpeg present, and discovery failure falls back cleanly.
- [ ] **Step 2: Run the new test, then update docs** in single-unwrapped-line style: add a local/homelab section to `docs/providers.md` with preset table and exact commands `epub-to-audiobook book.epub output --tts openai --openai_preset ollama --voice_name Zoey`, LM Studio LMS_Speaks/Orpheus proxy explanation and no-native-TTS caveat, `ETA_OPENAI_ENDPOINTS` LAN example with `allow_private: true`, Ollama 0.40.11+/Apple Silicon and Phonon license notes; add WebUI profile snippet to `docs/webui.md`; add connection/discovery/version troubleshooting rows to `docs/troubleshooting.md`; add local preset mention to `README.md` provider summary.
- [ ] **Step 3: Verify docs snippets and tests** with `grep -n "ollama\|lmstudio\|allow_private" docs/providers.md docs/webui.md docs/troubleshooting.md README.md` and `python -m pytest tests/audiobook_generator/tts_providers/openai_tts_provider_test.py tests/audiobook_generator/server/test_policy.py tests/args_test.py -q`; run Ruff `ruff check audiobook_generator tests examples/submit_book.py main.py main_ui.py`.
- [ ] **Step 4: Commit** `git add docs/providers.md docs/webui.md docs/troubleshooting.md README.md tests/audiobook_generator/tts_providers/openai_tts_provider_test.py && git commit -m "docs: document local ollama lmstudio and homelab tts"`.

## Self-Review

- Spec coverage: FR1 Task 1; FR2 Task 2; FR3 Task 3; FR4 Task 4; FR5 covered by Tasks 1, 2, and 5 integration test; FR6 Task 5.
- Type consistency: `is_local_endpoint`, `discover_models`, `Preset` fields, `Endpoint` fields, and `PRESETS` keys are defined once and reused; compatibility wrapper keeps existing `is_local_preset` imports working.
- Review Focus tests are placed in Tasks 2, 4, and 5; docs/troubleshooting covers local failure modes; no new dependency or paid external call is introduced.
