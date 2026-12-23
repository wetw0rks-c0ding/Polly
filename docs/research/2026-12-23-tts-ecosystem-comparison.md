# TTS Ecosystem Comparison: How Other Projects Handle Text-To-Speech

Research date: 2026-12-23. Method: Firecrawl web search plus direct README reads of the named projects. Sources are linked at each claim.

## Summary

Two dominant patterns exist in the EPUB-to-audiobook and local-TTS ecosystem:

1. **In-process engine embedding** - the audiobook tool installs the TTS model itself (Kokoro, XTTS, Piper, Bark, VITS, and more) and synthesizes inside its own Python process. Examples: `ebook2audiobook`, `abogen`, `audiblez`, `epub2tts`.
2. **OpenAI-compatible HTTP servers** - a separate local server speaks `POST /v1/audio/speech` (plus `/v1/models` and often a non-standard `/v1/audio/voices`), and any client can use it. Examples: `Kokoro-FastAPI`, `openedai-speech`, `Orpheus-FastAPI`, `Chatterbox`, `LocalAI`, and LM Studio's `LMS_Speaks` plugin.

Polly sits deliberately in the second camp (plus in-process Piper and cloud Edge/Azure/Gemini/OpenAI), so the proposed local-TTS design matches the ecosystem's server pattern rather than the in-process pattern. The one thing most projects do that Polly does not is bundle the neural model itself; that is a conscious trade-off in Polly's favor for dependency weight and in the others' favor for voice cloning and offline simplicity.

Ollama and LM Studio are secondary in this landscape: Ollama's built-in speech exists only on Apple Silicon macOS as of late October 2026, and LM Studio has no native `/v1/audio/speech` endpoint - it needs an external speech frontend. They are convenience presets, not the core local story.

## Project Comparison

| Project | TTS engines / backends | Integration style | Voice discovery | Cost model | Notes |
|---|---|---|---|---|---|
| ebook2audiobook | XTTSv2, Bark, Fairseq, VITS, Tacotron2, Tortoise, GlowTTS, YourTTS, Piper, Zonos2, Zonos3, GPT-SoVITS, OmniVoice, Breeze TTS, Chatterbox, Confucius4 TTS, CosyVoice3, Dots TTS, DramaBox, and more | In-process Python, CPU/GPU, optionally Docker; voice cloning and SML tags | Built-in engine/voice pickers | Free (local compute) | README: "TTS Engines supported" list and "Supports voice cloning and 1696 languages" (https://github.com/DrewThomasson/ebook2audiobook) |
| abogen | Kokoro-82M | In-process, CLI + Flask web UI, subtitle export | Built-in voice list and voice mixer | Free (local compute) | Supports EPUB/PDF/TXT/MD/SRT, M4B with chapters, Audiobookshelf integration (https://github.com/denizsafak/abogen) |
| audiblez | Kokoro-82M | In-process CLI, outputs `.m4b` | `-v` voice option from Kokoro voice list | Free (local compute) | No Apple Silicon support because Kokoro has no MLX implementation (https://github.com/santinic/audiblez) |
| epub2tts | `--engine tts\|xtts\|openai\|edge\|kokoro`; sibling repos for Chatterbox, VibeVoice, Edge, Kokoro | In-process or cloud per engine, `--threads N` chapter parallelism | Engine-specific `--speaker` | Free local or cloud per provider | The closest analogue to Polly's provider breadth (https://github.com/aedocw/epub2tts) |
| Kokoro-FastAPI | Kokoro-82M behind an OpenAI-compatible FastAPI server | HTTP server, Docker, CPU/GPU/ROCm | `GET /v1/audio/voices` returns `{"voices": [{"id", "name", ...}], "default_voice"}`; `GET /v1/models` returns `tts-1`, `tts-1-hd`, `kokoro` | Free (local compute) | Also exposes OpenAI Realtime (TTS only), ElevenLabs/Cartesia websockets, SSML, voice mixing (https://github.com/remsky/Kokoro-FastAPI) |
| openedai-speech | `tts-1` via Piper (CPU), `tts-1-hd` via Coqui XTTS v2 (GPU) | HTTP server, Docker | OpenAI-style voice names (`alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`) mapped to local speakers via YAML | Free (local compute) | "Not affiliated with OpenAI in any way, does not require an OpenAI API Key" (https://github.com/matatonic/openedai-speech) |
| Orpheus-FastAPI | Orpheus 3B GGUF through llama.cpp | HTTP server with OpenAI-compatible endpoint | 8 voices plus emotion tags | Free (local compute) | Commonly paired with LM Studio or llama.cpp as the model backend (https://github.com/pinokiofactory/Orpheus-TTS-FastAPI) |
| LM Studio `LMS_Speaks` | Any compatible local TTS model behind the plugin | LM Studio plugin exposing `/v1/audio/speech`, `/v1/audio/voices`, `/v1/models`, `/health` on port 8880 | `/v1/audio/voices` | Free (local compute) | LM Studio's own server has no documented general TTS endpoint; a plugin or proxy is required (https://github.com/ObtuseAglet/LMS_Speaks) |
| Ollama (`phonon`) | Gradium Phonon family | Built into Ollama 0.40.11+ on Apple Silicon macOS; OpenAI-compatible `/v1/audio/speech` on port 11434 | `--voice` names such as `Zoey` | Free (local compute) | Default English model Apache 2.0; 40M other-language models CC BY-NC 4.0; Windows/Linux "coming soon" (https://registry.ollama.com/blog/speech-models) |
| Polly | Edge, Azure, OpenAI-compatible (Kokoro/LocalAI/Chatterbox presets), Gemini, Piper (local/Docker/Wyoming) | Provider registry; OpenAI-compatible HTTP client; FastAPI server + SQLite jobs; M4B packaging; manifest resume | `/audio/voices` for compatible endpoints, catalogs for cloud providers | Free/estimated/unknown per provider | `audiobook_generator/tts_providers/registry.py:69-77`, `openai_tts_provider.py:38-58` |

## Where Polly Matches The Ecosystem

- **OpenAI-compatible client shape.** Polly's OpenAI provider sends `model`, `voice`, `speed`, `input`, `response_format` and optional `instructions` to `POST /audio/speech` (`audiobook_generator/tts_providers/openai_tts_provider.py:224-237`), exactly what Kokoro-FastAPI, openedai-speech, Orpheus-FastAPI, and LMS_Speaks serve.
- **Provider abstraction.** `--tts <name>` with a lazy registry (`registry.py:44-77`) mirrors `epub2tts --engine` and is broader than the Kokoro-only `abogen`/`audiblez`.
- **Piper as a real local engine.** Polly runs Piper locally, in Docker, or over Wyoming (`piper_tts_provider.py`), and openedai-speech uses Piper as its `tts-1` backend for the same reason: it is fast on CPU.
- **Voice discovery contract.** Kokoro-FastAPI's `/v1/audio/voices` returns objects plus an extra `default_voice` key. Polly's current discovery does `json.loads(body)["voices"]` and validates each item (`openai_tts_provider.py:124-154`), which already tolerates the extra key; the `default_voice` field is a useful future hint.
- **Keyless local servers.** openedai-speech explicitly advertises no OpenAI key requirement, which is precisely the behavior the local-TTS spec's keyless rule formalizes for Polly (`docs/superpowers/specs/2026-12-22-local-tts-support-design.md`, FR2).

## Where Polly Differs, And What To Learn

- **In-process model bundling is the mainstream local pattern.** ebook2audiobook, abogen, audiblez, and epub2tts install the model themselves. Polly stays a thin HTTP client (except Piper). Trade-off: Polly cannot offer voice cloning, emotion tags, or one-click offline models the way ebook2audiobook can, but it stays lightweight and can offload synthesis to a GPU box on the LAN. The spec's non-goals already exclude voice cloning; this is a deliberate positioning, and docs should say so plainly instead of implying parity.
- **Dedicated TTS servers, not LLM runtimes, are the real local backends.** No surveyed audiobook project treats LM Studio or Ollama as its primary TTS engine; the dedicated servers (Kokoro-FastAPI, openedai-speech, Orpheus) dominate. The Ollama/LM Studio presets should therefore be labeled convenience, while docs lead with Kokoro-FastAPI, openedai-speech, Chatterbox, LocalAI, and Piper.
- **`/v1/models` is the standard discovery endpoint; `/v1/audio/voices` is a de-facto extension.** Kokoro-FastAPI documents both; openedai-speech documents neither and relies on fixed OpenAI voice names. Manual model/voice entry must always remain possible, which the spec's FR4 requires.
- **Output format varies by server.** openedai-speech supports mp3/opus/aac/flac/wav/pcm; Kokoro-FastAPI defaults to mp3; Ollama Phonon returns 24 kHz WAV. Preset-specific output-format defaults (spec FR1) are necessary, and Polly's ffmpeg validation remains the safety net.
- **Port collisions matter.** Kokoro-FastAPI and the LMS_Speaks plugin both default to port 8880. The spec currently points the `lmstudio` preset at `http://localhost:8880/v1`; LM Studio's own server port is 1234, so the preset should use 1234 by default (with docs explaining that LMS_Speaks users override to 8880) to avoid two presets resolving to the same address.
- **Optional preset worth adding: openedai-speech.** It is a common, Piper-backed, keyless local server on port 8000; a preset is cheap and increases out-of-box usefulness. This is a scope decision for the user, not a requirement.
- **Supply-chain caution.** Kokoro-FastM's model download uses pinned HuggingFace commits and hardcoded SHA-256 validation. Polly's Piper model download currently has no checksum (`piper_tts_provider.py:292-311`); that is a separate hardening item, noted here for context.

## Recommendations For The Polly Spec

1. Keep approach A (extend the `openai` provider) - it matches the server ecosystem and avoids duplicating HTTP/merge/tagging code.
2. Change the `lmstudio` preset default to `http://localhost:1234/v1` and document the LMS_Speaks 8880 override, or rename the preset to `lms-speaks`. Two presets must not share one default URL.
3. Consider adding an `openedai` preset at `http://localhost:8000/v1` (optional, user decision).
4. Position the local story in docs as: Piper (fully offline, in-process) > OpenAI-compatible servers (Kokoro-FastAPI, openedai-speech, Chatterbox, LocalAI, Orpheus, LMS_Speaks) > Ollama Phonon and LM Studio presets as convenience. State that Polly is a narration client, not a voice-cloning studio, unlike ebook2audiobook.
5. In the fake-server tests, emulate the Kokoro-FastAPI shapes: `/v1/models` returning `tts-1`, `tts-1-hd`, `kokoro`, and `/v1/audio/voices` returning `{"voices": [{"id": ..., "name": ...}], "default_voice": ...}`; also test a server that returns 404 for `/audio/voices` to prove the manual fallback.
6. Update the spec's Ollama note to say macOS-only today, so users on Linux/Windows are not promised working built-in Ollama speech.

## Sources

- https://github.com/DrewThomasson/ebook2audiobook
- https://github.com/denizsafak/abogen
- https://github.com/santinic/audiblez
- https://github.com/aedocw/epub2tts
- https://github.com/remsky/Kokoro-FastAPI
- https://github.com/matatonic/openedai-speech
- https://github.com/pinokiofactory/Orpheus-TTS-FastAPI
- https://github.com/ObtuseAglet/LMS_Speaks
- https://registry.ollama.com/blog/speech-models
- https://platform.openai.com/docs/api-reference/audio/createSpeech
- https://github.com/rhasspy/piper
- https://github.com/hexgrad/kokoro
