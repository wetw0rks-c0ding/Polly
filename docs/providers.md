# Speech providers

For the CLI, set credentials in the environment that runs the command. For the [WebUI](webui.md), configure them on the server. Keep secrets out of command arguments, source files and issue reports. Each synthesis example sends the selected text to the configured provider. Add `--preview` to inspect the selection first.

## Edge

Edge uses an online read-aloud service without an API key. It produces MP3. Use `--proxy` if needed. See [Edge TTS restrictions](https://github.com/rany2/edge-tts#custom-ssml).

With `--break_duration 0`, Edge uses one synthesis stream per chunk and adds no silence. By default, Edge batches runs of three or more short lines in poetry, plays and dialogue to reduce requests and long silences. Pauses between batches within a run are capped at 500 ms. Long prose paragraphs keep the full configured pause (1250 ms by default).

```sh
epub-to-audiobook --tts edge --list_voices
epub-to-audiobook book.epub output --tts edge --language zh-CN --voice_name zh-CN-YunxiNeural --chapter_end 1
```

## Azure

[Create a Speech resource](https://portal.azure.com/#create/Microsoft.CognitiveServicesSpeechServices) and set `MS_TTS_KEY` and `MS_TTS_REGION` from its keys and region page. Choose a matching voice and locale from the [voice gallery](https://aka.ms/speechstudio/voicegallery) or the [supported languages](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts#text-to-speech).

```sh
epub-to-audiobook book.epub output --tts azure --language en-GB --voice_name en-GB-LibbyNeural --break_duration 1500
```

For Azure and Edge, `--language` selects a voice when you omit `--voice_name`. Both default to `en-US-GuyNeural` for `en-US`. For `zh-CN`, Azure defaults to `zh-CN-YunyeNeural` and Edge to `zh-CN-YunxiNeural`. For other supported locales, both use the first matching voice in their catalog. An explicit `--voice_name` takes precedence.

Use `--voice_rate=-10%`, `--voice_volume=+10%` and `--voice_pitch=-5Hz` to adjust delivery. Paragraph pauses default to 1,250 milliseconds. Both providers accept 0 to 5,000 milliseconds.

## Official OpenAI

Set [`OPENAI_API_KEY`](https://platform.openai.com/api-keys) and clear `OPENAI_BASE_URL` for the official service. Check [pricing](https://openai.com/pricing) before converting a full book. Use `--speed` (0.25 to 4.0) to adjust pace and `--instructions` with models that support speaking styles.

```sh
epub-to-audiobook book.epub output --tts openai --model_name tts-1-hd --voice_name fable --output_format mp3
```

## OpenAI-compatible servers

Use `--tts openai` for each deployment. The API root comes from `--openai_base_url`, then `OPENAI_BASE_URL`, then the preset, then the official OpenAI API. Include any path prefix such as `/v1`. In the WebUI, add the destination in Settings or select a server-defined endpoint; profiles set in the server environment are read-only there and take precedence over saved endpoints with the same ID.

| Preset | Default API root on the host | Model and voice |
| --- | --- | --- |
| `kokoro` | `http://localhost:8880/v1` | `tts-1` and `af_bella` |
| `localai` | `http://localhost:8080/v1` | Supply both deployment names |
| `chatterbox` | `http://localhost:8004/v1` | Supply both deployment names |
| `ollama` | `http://localhost:11434/v1` | `phonon` and a voice such as `Zoey` |
| `lmstudio` | `http://localhost:1234/v1` | Supply the speech frontend's model and voice |

```sh
epub-to-audiobook --tts openai --openai_preset kokoro --list_voices
epub-to-audiobook book.epub output --tts openai --openai_preset localai --model_name my-model --voice_name my-voice
epub-to-audiobook book.epub output --tts openai --openai_preset ollama --voice_name Zoey
epub-to-audiobook book.epub output --tts openai --openai_base_url https://speech.example.org/api/v1 --model_name my-model --voice_name my-voice
```

Voice discovery queries `/audio/voices` under the API root. If the server lacks this route, the CLI warns and prints suggestions. You can always supply `--voice_name`. Local presets reject `--instructions` unless the model supports it (`gpt-4o-mini-tts`). Inside the example Compose network, use `http://kokoro:8880/v1` to reach the Kokoro service.

Set `OPENAI_COMPATIBLE_API_KEY` to a key intended for the selected compatible server. Local presets on loopback or the matching Compose service name use `not-needed` when this variable is unset. For another keyless deployment, explicitly set the compatible key to a dummy value. Credentials in URLs are rejected and redirects are disabled.

**Migration warning** — Existing setups with only `OPENAI_BASE_URL` and `OPENAI_API_KEY` still send that key to the configured server for synthesis. Move the server key to `OPENAI_COMPATIBLE_API_KEY` before using a real OpenAI key in the same environment. Any CLI URL override, a compatible preset, and voice discovery never inherit the official key. Omit the override and preset to use `OPENAI_API_KEY` with the official API.

A compatible preset counts as free only on loopback, `localhost` or its matching service name. Other private IPs have unknown cost even with `allow_private` enabled. Other compatible endpoints and unpriced models show unknown cost. The CLI requests confirmation for estimated and unknown costs unless you use `--preview` or `--no_prompt`.

### Local and homelab speech servers

The same `--tts openai` path covers local and homelab speech servers such as Ollama, an LM Studio speech frontend, Kokoro-FastAPI, openedai-speech, LocalAI, Chatterbox and Orpheus. A loopback, `.local`, Docker service name or private LAN endpoint needs no cloud key, and `OPENAI_API_KEY` is never sent to it. Set `OPENAI_COMPATIBLE_API_KEY` only if the local server requires authentication. Polly is a narration client: it does not install or manage these servers or their models.

**Ollama** ships the `phonon` speech family in version 0.40.11 and newer, currently only on Apple Silicon macOS; Windows and Linux support is announced but not shipped. Run `ollama pull phonon`, start Ollama, then choose a voice such as `Zoey`. The default English `phonon` model is Apache 2.0, while the 40M French, German, Spanish, Portuguese and multilingual models are CC BY-NC 4.0 and not licensed for commercial use; check the model source before publishing paid work. Ollama returns 24 kHz WAV, so the preset defaults to `--output_format wav`.

**LM Studio** has no native documented `/v1/audio/speech` endpoint; its own server targets language and embedding models. Run a separate OpenAI-compatible speech frontend in front of a loaded model, such as the LMS_Speaks plugin, Orpheus-FastAPI or another runner, and point Polly at that frontend. The `lmstudio` preset points at LM Studio's server port 1234, while LMS_Speaks listens on 8880 by default, so override the URL for it:

```sh
epub-to-audiobook book.epub output --tts openai --openai_preset lmstudio --openai_base_url http://localhost:8880/v1 --model_name my-model --voice_name my-voice
```

For a LAN server, add a server profile with `allow_private: true`. This example moves the built-in `ollama` profile to another machine:

```sh
export ETA_OPENAI_ENDPOINTS='{"ollama":{"url":"http://192.168.1.20:11434/v1","preset":"ollama","label":"LAN Ollama","allow_private":true}}'
```

A private LAN endpoint is keyless but has unknown cost because Polly cannot see the server's rates; review the quote. A profile without `allow_private` still refuses a private address. In the WebUI, the same policy applies to endpoints saved in Settings: loopback is always allowed, a private address needs the **Allow private network addresses** checkbox, and link-local or metadata addresses are refused even with it; saved keys are write-only in `endpoints.json` (mode `0600`). Voice discovery is optional: if the server has no `/audio/voices` route, the CLI warns and you can still enter `--voice_name`, and for `ollama` and `lmstudio` it does not invent cloud voice names.

Resume records do not store the preset name: they fingerprint the endpoint, model, voice and output format. If you switch presets on the same output folder while forcing identical model, voice and format, `--skip_existing` can reuse audio from the previous preset. Use a fresh output folder when you change presets.

## Gemini TTS

Set `GOOGLE_API_KEY` (preferred) or `GEMINI_API_KEY`. The default model is `gemini-3.8-flash-tts` and the default voice is `Kore`.

```sh
epub-to-audiobook --tts gemini --list_voices
epub-to-audiobook book.epub output --tts gemini --voice_name Kore --instructions "Read slowly and calmly."
```

Use `--model_name` to select a compatible model and `--language` to guide text splitting. Style instructions are sent separately and reduce the space available for book text in each request. Keep instructions below 300 characters for Chinese, Japanese and Korean or below 1,000 for other languages. Preview checks this limit without calling Gemini.

FFmpeg encodes each chapter once to MP3 by default. Other formats are WAV, FLAC, Opus, Ogg, AAC and M4A. Audio token usage determines cost. Retrying a timed-out request may incur another charge.

## Trusted CLI plugins

Third-party providers are disabled by default. Installed packages can expose a `ProviderSpec` or a zero-argument function returning one in the `epub_to_audiobook.tts_providers` entry point group. Import `ProviderSpec` and `ProviderCapabilities` from `audiobook_generator.tts_providers.registry`. The spec ID must match the entry point name, and its factory receives a `GeneralConfig`.

Allow only trusted packages because selection executes their code in the CLI process. For example, set `ETA_ALLOWED_PLUGINS=my-distribution:myvoice` and select `--tts myvoice`. Comma-separated entries and unqualified entry point names are accepted. Duplicate matches fail on selection. Built-in IDs are reserved. The WebUI cannot select plugins.

## Piper

Use `--model_name` for Piper. Supplying only `--voice_name` is an error. Local Piper checks for a full `lang-voice-quality` ID or an existing `.onnx` file during planning, including `--preview`. Managed Docker passes the model name to the container as `PIPER_VOICE`. Remote Wyoming uses the voice configured on the server. Both accept custom names without checking local files or ID syntax.

Install [Piper](https://github.com/OHF-Voice/piper1-gpl). The CLI looks for `piper` on PATH. Supply `--piper_path` for another location. For offline use, put the matching `.onnx` and `.onnx.json` files in `PIPER_MODEL_DIR` first. When given a voice ID, the CLI downloads missing files there or to `~/.cache/epub_to_audiobook/piper`. With no override it also recognizes existing pairs in `espeak-ng-data/voices` next to the executable.

```sh
epub-to-audiobook --tts piper --language en-US --list_voices
epub-to-audiobook book.epub output --tts piper --model_name en_US-libritts_r-medium --piper_path /path/to/piper --piper_speaker 256 --piper_length_scale 1.5 --piper_sentence_silence 0.5 --output_format opus
```

Use a valid speaker ID for multi-speaker models. Larger length scales slow speech. Sentence silence is in seconds. MP3 is the default.

Set `PIPER_HOST` to use an existing Wyoming server (port `PIPER_PORT`, default 10200). This takes precedence over the executable. For managed Docker, unset `PIPER_HOST` and run on a host with Docker daemon access.

```sh
epub-to-audiobook book.epub output --tts piper --model_name en_US-libritts_r-medium --piper_path ""
```

The default LinuxServer image accepts `--piper_speaker`, `--piper_length_scale`, `--piper_noise_scale` and `--piper_noise_w_scale`. For `--piper_sentence_silence`, use a local Piper executable. If a previous conversion used speed or noise overrides that the image ignored, regenerate the book in a fresh directory to keep the voice consistent.

See [Docker](docker.md) for Kokoro and [WebUI configuration](webui.md) for server-managed Piper deployments.
