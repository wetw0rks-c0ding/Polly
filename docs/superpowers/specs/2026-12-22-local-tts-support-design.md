# Local TTS Support For LM Studio, Ollama, And Homelab Servers

Status: proposed (2026-12-22). Prior-art research: `docs/research/2026-12-23-tts-ecosystem-comparison.md`.

## Overview

Polly already has local and free paths, so this work is not about inventing local TTS from zero. `--tts piper` runs the Piper executable locally or through Docker/Wyoming, Edge is free online, and `--tts openai` accepts any OpenAI-compatible API root with loopback presets for Kokoro (`:8880`), LocalAI (`:8080`), and Chatterbox (`:8004`) in `audiobook_generator/tts_providers/openai_tts_provider.py:55-58`. The gap is that home users running Ollama, LM Studio with a local speech server, or another LAN OpenAI-compatible TTS server still hit enterprise-shaped defaults: no first-class Ollama or LM Studio entries, no keyless private-LAN path, no model discovery, and docs that lead with paid cloud providers.

As of 2026-12-22:

- Ollama 0.40.11 and newer ship the `phonon` speech model family on Apple Silicon macOS (Windows and Linux support is announced but not yet shipped) and expose synthesis through the OpenAI-compatible `POST /v1/audio/speech` endpoint on port `11434`. The default English `phonon` model is Apache 2.0; the 40M French, German, Spanish, Portuguese, and multilingual models are CC BY-NC 4.0 (non-commercial). Voices are selected with names such as `Zoey`.
- LM Studio has no native documented `/v1/audio/speech` TTS endpoint; its local server targets language and embedding models. Local TTS with LM Studio requires a separate OpenAI-compatible speech server such as the LMS_Speaks plugin (`/v1/audio/speech`, `/v1/audio/voices`, `/v1/models`), Orpheus-FastAPI, or another runner that fronts a loaded GGUF model. Polly must support that pattern without claiming LM Studio itself synthesizes speech.
- Any homelab server exposing OpenAI-compatible `/v1/audio/speech` (Kokoro-FastAPI, openedai-speech, LocalAI, Chatterbox, Orpheus, AllTalk bridges) can use the same path.

## Goals

- A home user can select an Ollama TTS endpoint from the CLI and WebUI with no cloud credentials, use `phonon` as the default model, and pick a voice from discovery or an explicit override.
- A home user can select an LM Studio-backed local speech server (plugin or proxy) from the CLI and WebUI with no cloud credentials and a clear explanation that a compatible speech server is required.
- Any loopback, `.local`, single-label Docker/hostname, or RFC1918/ULA private-address OpenAI-compatible TTS endpoint works without a key while public endpoints still require `OPENAI_COMPATIBLE_API_KEY`.
- Local endpoints are clearly marked local/free in previews, quotes, and WebUI; local synthesis never receives `OPENAI_API_KEY`, while official OpenAI keeps its existing key and pricing behavior.
- Existing Piper, Edge, Azure, Gemini, official OpenAI, Kokoro, LocalAI, and Chatterbox workflows keep working without changes to saved manifests or CLI flags.

## Non-Goals

- Bundling, installing, downloading, or managing Ollama, LM Studio, model weights, GPU drivers, or containers.
- Building a native LM Studio TTS engine or pretending LM Studio's own `/v1` server is a TTS server.
- Speech-to-text, voice cloning UI, training, fine-tuning, or non-OpenAI TTS protocols.
- Automatic LAN scanning, mDNS browsing, or silently widening SSRF reachability.
- Enforcing model licenses or commercial-use restrictions on the user's behalf; docs state the Ollama Phonon license facts and point to the model source.
- Redesigning the WebUI provider picker or renaming the existing provider id `openai` (saved jobs, manifests, and CLI flags depend on it).

## Approaches Considered

| Approach | What it changes | Trade-offs | Decision |
|---|---|---|---|
| A. Extend the existing OpenAI-compatible provider with `ollama` and `lmstudio` presets, keyless local-host rules, discovery fallbacks, and built-in server profiles | `openai_tts_provider.py`, `cli.py`, `server/config.py`, `server/providers.py`, docs | Smallest change; reuses chunking, retries, merge, validation, tagging, SSRF transport, and job manifests; one compatible path covers Ollama, LM Studio frontends, Kokoro, LocalAI, Chatterbox, Orpheus | Chosen |
| B. Add dedicated built-in `ollama` and `lmstudio` providers | New provider modules, registry entries, CLI/UI/provider models, tests | Duplicates OpenAI-compatible HTTP, retry, merge, and tagging code for protocols that are currently OpenAI-compatible; three places to update for every local server | Rejected |
| C. Add a new generic `local` provider with its own HTTP client | New provider and schema plus frontend labels | Duplicates existing machinery and creates a compatibility fork; does not fit the project's minimal-dependencies rule | Rejected |

## User Scenarios

1. Apple Silicon Mac user with Ollama: they run `ollama pull phonon`, start Ollama, then run `epub-to-audiobook book.epub output --tts openai --openai_preset ollama --voice_name Zoey --preview` and see a free local estimate, the `phonon` model, and selected chapters; removing `--preview` produces playable chapter audio.
2. WebUI user with a homelab TTS server: they open Studio, choose the OpenAI provider, pick endpoint `ollama` or `lmstudio`, see discovered model/voice choices with a manual fallback, and submit a job without ever entering an API key.
3. LM Studio user: they run LMS_Speaks or Orpheus-FastAPI pointed at LM Studio on a documented local port, configure the endpoint URL, and synthesize with no cloud key; if no speech server is running they get a clear connection diagnostic and docs explain the missing component.
4. LAN server user: they point at `http://192.168.1.20:8004/v1` from the CLI or an `ETA_OPENAI_ENDPOINTS` profile with `allow_private: true`; preview marks it local/free and no key is required. A profile without `allow_private` still refuses the private address.
5. Paid OpenAI user: they continue using the `official` profile with `OPENAI_API_KEY` and unchanged estimated pricing.

## Functional Requirements

### FR1: Local presets and defaults

- The OpenAI-compatible provider exposes presets `kokoro`, `localai`, `chatterbox`, `ollama`, and `lmstudio` from one `PRESETS` table in `audiobook_generator/tts_providers/openai_tts_provider.py`.
- `ollama` defaults to base URL `http://localhost:11434/v1`, model `phonon`, output format `wav`, and no fixed voice; the user supplies a voice from discovery or `--voice_name`.
- `lmstudio` defaults to base URL `http://localhost:1234/v1` (LM Studio's server port), no fixed model or voice, and output format `mp3`; discovery or explicit `--model_name`/`--voice_name` fills the rest. The LMS_Speaks speech plugin listens on 8880 by default, so its users override the URL; two presets must not share one default URL.
- CLI `--openai_preset` choices are derived from `PRESETS` so every listed preset is accepted and unknown presets still fail with a usage error.
- Existing preset URLs and defaults for Kokoro, LocalAI, and Chatterbox remain unchanged; output format now also has a preset default in the same table.

### FR2: Keyless local endpoints

- A recognized local preset on a loopback/local host is keyless (`not-needed`) unless `OPENAI_COMPATIBLE_API_KEY` is set.
- An explicit OpenAI-compatible base URL whose host is `localhost`, loopback IP, RFC1918/ULA private IP, `host.docker.internal`, `*.local`, `*.lan`, `*.home`, `*.home.arpa`, or a single-label Docker service name is keyless unless `OPENAI_COMPATIBLE_API_KEY` is set.
- Public hostnames and public IPs require `OPENAI_COMPATIBLE_API_KEY` exactly as today; official `api.openai.com` behavior and legacy `OPENAI_BASE_URL` warning behavior are unchanged.
- `OPENAI_API_KEY` is never sent to any non-official endpoint, including local presets and private LAN URLs. The pre-existing legacy `OPENAI_BASE_URL` + `OPENAI_API_KEY` pair remains for compatibility (it logs a warning) and is the documented exception.
- Loopback/local-name endpoints report `CostEstimate(kind="free", amount=0.0, note="Local OpenAI-compatible endpoint")`; private-LAN and public compatible endpoints remain `unknown` (keyless is separate from free, matching `docs/providers.md`).
- Server endpoint profiles keep per-profile URL validation and SSRF controls: loopback is allowed by default, private LAN addresses require `allow_private: true`, redirects/compression/response-size caps remain in force.

### FR3: Server profiles and WebUI parity

- `ServerConfig` endpoint profiles include built-in `ollama` and `lmstudio` profiles with preset, URL, and display label from `PRESETS`; `official`, `env-default`, and `ETA_OPENAI_ENDPOINTS` remain supported.
- `ETA_OPENAI_ENDPOINTS` may override the built-in `ollama` or `lmstudio` profile (URL, label, `allow_private`, optional `key_env`) while still rejecting duplicate entries and invalid presets; `official` remains non-overridable.
- The OpenAI provider remains available in the catalog when a keyless local profile exists, so WebUI shows endpoint choices `ollama` and `lmstudio` without saved credentials.
- The server's option schema still accepts model and voice values discovered or typed manually for local profiles; a local profile without `key_env` never prompts for credentials or injects `OPENAI_API_KEY` into worker environments.

### FR4: Discovery with manual fallback

- Voice discovery calls `GET {base}/audio/voices` for OpenAI-compatible endpoints and accepts both `{"voices": [{"id": ...}]}` and `{"voices": [string]}` shapes with existing identifier validation and size caps.
- Model discovery calls `GET {base}/models` for local/non-official endpoints, accepts the OpenAI list shape `{"data": [{"id": ...}]}` and `{"models": [...]}` shapes, filters to bounded identifier strings, and falls back to preset defaults when discovery fails.
- When voice discovery fails, the UI/CLI returns a warning (`discovery_failed` provenance where the API exposes it) and still permits a manually entered voice; for Ollama the fallback is the explicit `--voice_name` requirement instead of inventing cloud voice names.
- Discovery uses the same pinned-IP transport, no-redirect policy, response-size limit, timeout, and optional discovery key as existing voice discovery.

### FR5: Synthesis correctness and diagnostics

- Synthesis uses the resolved preset's output format when the user did not choose one; Ollama defaults to `wav`, other presets keep `mp3`.
- Each response chunk must be non-empty and the merged/validated chapter must decode with the existing ffmpeg validation; a server returning unplayable or empty audio fails with the existing safe diagnostic (`no_audio` or `invalid_audio`) and never publishes a corrupt chapter.
- Connection failures, timeouts, and authentication failures map to the existing diagnostic vocabulary; docs/troubleshooting explain the common local causes (Ollama below 0.40.11, wrong port, missing LM Studio speech plugin, `allow_private` not set for a LAN URL).
- Local audio continues to use existing pause markers, chunking, retry/merge, tagging, manifest fingerprinting (`synthesis_options` includes endpoint SHA, model, voice and output format; `openai_preset` itself is deliberately not added, because that would invalidate every existing preset manifest - switching presets with identical model/voice/format is a documented reuse edge), and `--skip_existing` behavior.

### FR6: Documentation and copy

- `docs/providers.md` has a local/homelab section with a preset table (`ollama`, `lmstudio`, `kokoro`, `localai`, `chatterbox`), exact CLI examples, an `ETA_OPENAI_ENDPOINTS` profile example, Ollama platform/version/license caveats, and the LM Studio no-native-TTS caveat.
- `docs/webui.md` shows how to enable/override local endpoint profiles and how WebUI picks them without credentials; `docs/troubleshooting.md` covers local connection/discovery failures; `README.md` provider summary mentions local presets alongside Piper.
- Existing docs statements about paid OpenAI pricing and `OPENAI_COMPATIBLE_API_KEY` are updated only where local-keyless behavior changes; official OpenAI docs remain accurate.

## Success Criteria

- With only `ollama` running locally and no `OPENAI_API_KEY`/`OPENAI_COMPATIBLE_API_KEY` set, a user can run `epub-to-audiobook book.epub out --tts openai --openai_preset ollama --voice_name Zoey --preview` and get a JSON preview marked free/local with model `phonon`; a non-preview conversion produces decodable audio validated by `validate_playable_audio`.
- With a local OpenAI-compatible speech server (Kokoro, LMS_Speaks, Orpheus proxy, or test fake) on a loopback or private LAN address, CLI and WebUI each can inspect, quote, and convert a book without saving a provider key, and no request ever carries `OPENAI_API_KEY`.
- A public non-OpenAI compatible URL without `OPENAI_COMPATIBLE_API_KEY` still fails as an authentication/configuration error, and a private LAN URL in a server profile without `allow_private: true` is still refused by the SSRF transport.
- `--list_voices --tts openai --openai_preset ollama --json` returns either discovered voices or a documented fallback with a non-zero warning path, never a crash, and manual `--voice_name` still works when discovery is unsupported.
- All existing Python tests for `openai_tts_provider`, CLI args, server policy/jobs, packaging, and frontend tests remain green; new tests cover presets, keyless resolution, pricing, model/voice discovery fallbacks, built-in server profiles, and docs commands.
- WebUI shows `ollama` and `lmstudio` endpoint choices with no credential entry required; a job submitted with either against a fake local server reaches `succeeded` with playable artifacts.

## Assumptions

- Ollama's `/v1/audio/speech` compatibility is the supported integration path; Polly does not call Ollama's native `/api/*` endpoints.
- LM Studio users provide an OpenAI-compatible speech frontend; the default `lmstudio` preset points at LM Studio's server port `http://localhost:1234/v1`, and LMS_Speaks users (which listens on 8880 by default) override the URL for that frontend.
- Existing provider id `openai` remains the public id for all OpenAI-compatible endpoints in this iteration; a future rename to a dedicated local provider id would be a separate compatibility project.
- Local network classification uses Python `ipaddress` plus explicit local hostname suffixes; unusual virtual networks can still be reached through server `allow_private: true` and an explicit URL.

## Open Questions For The Builder

- Confirm the exact Ollama `phonon` voice-name discovery endpoint response shape before finalizing the display-only fallback; the spec deliberately requires manual `--voice_name` fallback so a wrong catalog never blocks synthesis.
- Confirm whether LMS_Speaks exposes `/v1/audio/voices` with `{"voices": [...]}` in all versions; the tolerant parser and manual override cover older plugin versions.
