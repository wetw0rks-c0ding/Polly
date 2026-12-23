import contextlib
import json
import os
import shutil
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from unittest.mock import Mock, patch

import httpx
from openai import APIStatusError, OpenAIError

from audiobook_generator.config.general_config import GeneralConfig
from audiobook_generator.core.audio_io import validate_playable_audio
from audiobook_generator.core.audio_tags import AudioTags
from audiobook_generator.tts_providers import openai_tts_provider as openai_tts
from audiobook_generator.tts_providers.base_tts_provider import get_tts_provider
from audiobook_generator.tts_providers.openai_tts_provider import OpenAITTSProvider
from tests.test_utils import get_openai_config, wav_tone


@patch.dict(os.environ, {"OPENAI_API_KEY": "official", "PATH": os.environ["PATH"]}, clear=True)
class TestOpenAiTtsProvider(unittest.TestCase):

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_env_var_keys(self):
        config = get_openai_config()
        with self.assertRaises(OpenAIError):
            get_tts_provider(config)

    @patch.dict('os.environ', {'OPENAI_API_KEY': 'fake_key'}, clear=True)
    def test_estimate_cost(self):
        config = get_openai_config()
        tts_provider = get_tts_provider(config)
        self.assertIsInstance(tts_provider, OpenAITTSProvider)
        self.assertEqual(tts_provider.estimate_cost(1000000), 15)
        config.model_name = "tts-1-hd"
        self.assertEqual(get_tts_provider(config).get_cost_estimate(1000000).amount, 30)

    @patch.dict('os.environ', {'OPENAI_API_KEY': 'fake_key'}, clear=True)
    def test_default_args(self):
        config = get_openai_config()
        config.model_name = None
        config.voice_name = None
        config.output_format = None
        tts_provider = get_tts_provider(config)
        self.assertIsInstance(tts_provider, OpenAITTSProvider)
        self.assertEqual(tts_provider.config.model_name, "gpt-4o-mini-tts")
        self.assertEqual(tts_provider.config.voice_name, "alloy")
        self.assertEqual(tts_provider.config.output_format, "mp3")

    def test_progress_counts_literal_break_marker(self):
        text = "Read @BRK# aloud."
        with (
            patch.object(openai_tts, "OpenAI") as client,
            patch.object(openai_tts, "merge_audio_segments"),
            patch.object(openai_tts, "set_audio_tags"),
            patch.object(openai_tts, "report_chapter_progress") as report,
        ):
            client.return_value.audio.speech.create.return_value.content = b"audio"
            OpenAITTSProvider(get_openai_config()).text_to_speech(text, "chapter.mp3", None)
            report.assert_called_once_with(len(text))

    def test_plain_text_pauses_before_chunking(self):
        with (
            self.assertLogs("audiobook_generator.synthesis", "DEBUG") as logs,
            patch.object(openai_tts, "OpenAI") as client,
            patch.object(openai_tts, "merge_audio_segments"),
            patch.object(openai_tts, "set_audio_tags"),
        ):
            create = client.return_value.audio.speech.create
            create.return_value.content = b"audio"
            provider = OpenAITTSProvider(get_openai_config())
            provider.text_to_speech("Heading\n\n“Done!”\n\nLast", "chapter.mp3",
                                    AudioTags("Chapter", "Author", "Book", 1))
            self.assertEqual(create.call_args.kwargs["input"], "Heading.\n\n“Done!”\n\nLast")
            self.assertNotIn("Heading", str(logs.output))
            self.assertNotIn("b'audio'", str(logs.output))
            self.assertNotIn("Chapter", str(logs.output))
            self.assertIn("OpenAI chunk=1/1 chars=23", str(logs.output))
            self.assertIn("OpenAI response bytes=5", str(logs.output))

    def test_speech_request_only_includes_nonempty_instructions(self):
        for model, instructions in (
            ("tts-1", None),
            ("tts-1-hd", ""),
            ("gpt-4o-mini-tts", None),
            ("gpt-4o-mini-tts", ""),
            ("gpt-4o-mini-tts", "Speak softly."),
        ):
            with (
                self.subTest(model=model, instructions=instructions),
                patch.object(openai_tts, "OpenAI") as client,
                patch.object(openai_tts, "merge_audio_segments"),
                patch.object(openai_tts, "set_audio_tags"),
            ):
                config = get_openai_config()
                config.model_name = model
                config.instructions = instructions
                create_speech = client.return_value.audio.speech.create
                create_speech.return_value.content = b"audio"

                OpenAITTSProvider(config).text_to_speech(
                    "Hello world.", "chapter.mp3", AudioTags("Chapter", "Author", "Book", 1)
                )

                kwargs = dict(
                    model=model, voice="echo", speed=1.0, input="Hello world.", response_format="mp3"
                )
                if instructions:
                    kwargs["instructions"] = instructions
                create_speech.assert_called_once_with(**kwargs)

    def test_speech_uses_config_from_server(self):
        from audiobook_generator.server.config import ServerConfig
        from audiobook_generator.server.models import TTS, CreateJobRequest
        from audiobook_generator.server.providers import build_general_config

        request = CreateJobRequest(
            book_id="book",
            tts=TTS(id="openai", options=dict(
                model_name="tts-1", voice_name="alloy", speed=1.0, output_format="mp3",
            )),
        )
        config = build_general_config(ServerConfig(), request, "book.epub", "output")
        self.assertEqual(config.language, "en-US")
        with (
            patch.object(openai_tts, "OpenAI") as client,
            patch.object(openai_tts, "merge_audio_segments") as merge,
            patch.object(openai_tts, "set_audio_tags"),
        ):
            create_speech = client.return_value.audio.speech.create
            create_speech.return_value.content = b"audio"
            OpenAITTSProvider(config).text_to_speech(
                "Hello world. Second sentence.", "chapter.mp3",
                AudioTags("Chapter", "Author", "Book", 1),
            )

        create_speech.assert_called_once_with(
            model="tts-1", voice="alloy", speed=1.0,
            input="Hello world. Second sentence.", response_format="mp3",
        )
        merge.assert_called_once()

    def test_rejects_instructions_for_unsupported_model(self):
        for model in ("tts-1", "tts-1-hd"):
            with (
                self.subTest(model=model),
                patch.dict("os.environ", {"OPENAI_BASE_URL": "https://api.openai.com/v1"}, clear=True),
                self.assertRaisesRegex(ValueError, "Instructions are only supported"),
            ):
                config = get_openai_config()
                config.model_name = model
                config.instructions = "Speak softly."
                OpenAITTSProvider(config)

    def test_custom_and_dated_models_accept_instructions_with_appropriate_pricing(self):
        for base_url, model, is_free, cost in (
            ("https://api.openai.com/v1/", "gpt-4o-mini-tts-2025-12-15", False, None),
            ("https://API。OPENAI。COM.:443/v1", "gpt-4o-mini-tts", False, None),
            ("http://kokoro.invalid/v1", "kokoro", False, None),
            ("https://api.openai.com.example/v1", "tts-1", False, None),
        ):
            with (
                self.subTest(base_url=base_url, model=model),
                patch.dict("os.environ", {"OPENAI_BASE_URL": base_url, "OPENAI_API_KEY": "legacy"}, clear=True),
                patch.object(openai_tts, "OpenAI") as client,
                patch.object(openai_tts, "merge_audio_segments"),
                patch.object(openai_tts, "set_audio_tags"),
            ):
                config = get_openai_config()
                config.model_name = model
                config.instructions = "Speak softly."
                provider = OpenAITTSProvider(config)
                self.assertEqual(provider.get_cost_estimate(100).kind, "unknown" if cost is None else "estimated")
                if model.startswith("gpt-4o-mini-tts"):
                    note = provider.get_cost_estimate(100).note
                    self.assertIn("input text tokens", note)
                    self.assertIn("output audio tokens", note)
                self.assertIs(provider.is_free(), is_free)
                self.assertEqual(provider.estimate_cost(1000000), cost)
                create = client.return_value.audio.speech.create
                create.return_value.content = b"audio"
                provider.text_to_speech(
                    "Hello.", "chapter.mp3", AudioTags("Chapter", "Author", "Book", 1)
                )
                create.assert_called_once()
                self.assertEqual(create.call_args.kwargs["model"], model)
                self.assertEqual(create.call_args.kwargs["instructions"], config.instructions)

    def test_cancellation_prevents_further_requests_and_output(self):
        for chunks, initially_cancelled in ((["First", "Second"], False), (["Only"], False), (["Only"], True)):
            with (
                self.subTest(chunks=chunks, initially_cancelled=initially_cancelled),
                patch.object(openai_tts, "OpenAI") as client,
                patch.object(openai_tts, "split_text", return_value=chunks),
                patch.object(openai_tts, "merge_audio_segments") as merge,
                patch.object(openai_tts, "set_audio_tags") as tags,
            ):
                config = get_openai_config()
                cancel = config._cancel_event = Event()
                if initially_cancelled:
                    cancel.set()

                def cancel_during_request(cancel=cancel, **kwargs):
                    cancel.set()
                    return Mock(content=b"audio")

                create = client.return_value.audio.speech.create
                create.side_effect = cancel_during_request
                with self.assertRaisesRegex(InterruptedError, "Conversion cancelled"):
                    OpenAITTSProvider(config).text_to_speech(
                        "Hello.", "chapter.mp3", AudioTags("Chapter", "Author", "Book", 1)
                    )
                self.assertEqual(create.call_count, 0 if initially_cancelled else 1)
                merge.assert_not_called()
                tags.assert_not_called()


    def test_legacy_key_warning_omits_url_and_key(self):
        os.environ.update(OPENAI_BASE_URL="https://secret-canary.example.org/v1",
                          OPENAI_API_KEY="secret-canary")
        with self.assertLogs(openai_tts.logger, "WARNING") as logs:
            openai_tts.resolve_endpoint(GeneralConfig())
        message = " ".join(logs.output)
        self.assertNotIn("example.org", message)
        self.assertIn("OPENAI_COMPATIBLE_API_KEY", message)
        self.assertNotIn("secret-canary", message)
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "other-canary"
        with self.assertNoLogs(openai_tts.logger, "WARNING"):
            openai_tts.resolve_endpoint(GeneralConfig())

    def test_preset_defaults_and_overrides(self):
        for preset, port in (("kokoro", 8880), ("localai", 8080), ("chatterbox", 8004)):
            config = GeneralConfig(None)
            config.openai_preset = preset
            if preset != "kokoro":
                with self.assertRaisesRegex(ValueError, "--model_name"):
                    OpenAITTSProvider(config)
                config.model_name = "deployment"
                config.voice_name = "voice"
            provider = OpenAITTSProvider(config)
            self.assertEqual(provider.endpoint.url, f"http://localhost:{port}/v1")
            self.assertEqual(provider.endpoint.key, "not-needed")
            self.assertTrue(provider.is_free())
            self.assertEqual(provider.get_cost_estimate(100).amount, 0)
            if preset == "kokoro":
                self.assertEqual((config.model_name, config.voice_name), ("tts-1", "af_bella"))
        os.environ["OPENAI_BASE_URL"] = "http://kokoro:8880/v1"
        config = get_openai_config()
        config.openai_preset = "kokoro"
        self.assertEqual(OpenAITTSProvider(config).endpoint.url, os.environ["OPENAI_BASE_URL"])
        self.assertEqual(config.voice_name, "echo")
        config.openai_base_url = "https://other.invalid/prefix/v1/"
        env = os.environ.copy()
        provider = OpenAITTSProvider(config)
        self.assertEqual(provider.endpoint.url, "https://other.invalid/prefix/v1")
        self.assertFalse(provider.is_free())
        self.assertEqual(provider.get_cost_estimate(12).kind, "unknown")
        self.assertEqual(os.environ, env)

    def test_ollama_preset_defaults_to_phonon_wav(self):
        config = GeneralConfig(None)
        config.tts = "openai"
        config.openai_preset = "ollama"
        config.voice_name = "Zoey"
        provider = OpenAITTSProvider(config)
        self.assertEqual(config.model_name, "phonon")
        self.assertEqual(config.output_format, "wav")
        self.assertEqual(provider.get_output_file_extension(), "wav")

    def test_lmstudio_preset_requires_explicit_model_and_voice(self):
        config = GeneralConfig(None)
        config.openai_preset = "lmstudio"
        with self.assertRaisesRegex(ValueError, "--model_name"):
            OpenAITTSProvider(config)
        config.model_name = "local-model"
        with self.assertRaisesRegex(ValueError, "--voice_name"):
            OpenAITTSProvider(config)
        config.voice_name = "local-voice"
        provider = OpenAITTSProvider(config)
        self.assertEqual(config.output_format, "mp3")
        self.assertEqual(provider.get_output_file_extension(), "mp3")

    def test_existing_presets_keep_defaults(self):
        for preset, url, model, voice in (
            ("kokoro", "http://localhost:8880/v1", "tts-1", "af_bella"),
            ("localai", "http://localhost:8080/v1", "deployment", "voice"),
            ("chatterbox", "http://localhost:8004/v1", "deployment", "voice"),
        ):
            with self.subTest(preset=preset):
                config = GeneralConfig(None)
                config.openai_preset = preset
                if preset != "kokoro":
                    config.model_name = "deployment"
                    config.voice_name = "voice"
                provider = OpenAITTSProvider(config)
                self.assertEqual(provider.endpoint.url, url)
                self.assertEqual(config.model_name, model)
                self.assertEqual(config.voice_name, voice)
                self.assertEqual(config.output_format, "mp3")
                self.assertEqual(provider.get_output_file_extension(), "mp3")

    def test_private_lan_endpoint_is_keyless_with_unknown_cost(self):
        config = get_openai_config()
        config.openai_base_url = "http://192.168.1.20:8004/v1"
        provider = OpenAITTSProvider(config)
        self.assertEqual(provider.endpoint.key, "not-needed")
        self.assertIsNone(provider.endpoint.discovery_key)
        self.assertFalse(provider.is_free())
        self.assertEqual(provider.get_cost_estimate(100).kind, "unknown")

    def test_local_preset_never_sends_openai_key(self):
        os.environ["OPENAI_API_KEY"] = "canary"
        os.environ.pop("OPENAI_COMPATIBLE_API_KEY", None)
        config = GeneralConfig(None)
        config.openai_preset = "ollama"
        config.voice_name = "Zoey"
        provider = OpenAITTSProvider(config)
        self.assertEqual(provider.endpoint.key, "not-needed")
        self.assertIsNone(provider.endpoint.discovery_key)
        self.assertNotIn("canary", (provider.endpoint.key, provider.endpoint.discovery_key))

    def test_public_compatible_endpoint_requires_key(self):
        config = get_openai_config()
        config.openai_base_url = "https://tts.example.com/v1"
        provider = OpenAITTSProvider(config)
        self.assertIsNone(provider.endpoint.key)
        with self.assertRaisesRegex(ValueError, "OPENAI_COMPATIBLE_API_KEY"):
            _ = provider.client

    def test_local_host_rules(self):
        for host in (
            "localhost", "LOCALHOST.", "127.0.0.1", "::1", "10.2.3.4",
            "172.16.0.1", "192.168.1.20", "fd00::1", "host.docker.internal",
            "tts.local", "tts.lan", "box.home", "tts.home.arpa", "ollama",
        ):
            with self.subTest(host=host):
                self.assertTrue(openai_tts._local_host(host))
        for host in ("api.openai.com", "8.8.8.8", "tts.example.org", "2001:4860:4860::8888"):
            with self.subTest(host=host):
                self.assertFalse(openai_tts._local_host(host))
        self.assertTrue(openai_tts.is_local_endpoint(httpx.URL("http://[::1]:8000/v1")))
        self.assertTrue(openai_tts.is_local_endpoint(httpx.URL("http://tts.lan:8000/v1")))
        self.assertFalse(openai_tts.is_local_endpoint(httpx.URL("https://tts.example.com/v1")))

    def test_transport_uses_inspected_credentials_and_refuses_redirects(self):
        config = get_openai_config()
        config.openai_base_url = "https://compatible.invalid/prefix/v1"
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "compatible"
        inspected = OpenAITTSProvider(config)
        inspected.prepare_worker_config(config)
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "changed"
        self.assertNotIn("key=", str(config))
        worker = OpenAITTSProvider(config)
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(307, headers={"Location": "https://other.invalid"})

        with patch.object(httpx.HTTPTransport, "handle_request", side_effect=respond):
            try:
                with self.assertRaises(APIStatusError):
                    worker.client.audio.speech.create(input="Hello", model="tts-1", voice="echo")
            finally:
                worker.close()
        self.assertEqual(len(requests), 1)
        self.assertEqual(str(requests[0].url), "https://compatible.invalid/prefix/v1/audio/speech")
        self.assertEqual(requests[0].headers["Authorization"], "Bearer compatible")
        self.assertNotIn("official", str(requests[0].headers))

    def test_explicit_official_url_does_not_inherit_official_key(self):
        config = get_openai_config()
        config.openai_base_url = "https://api.openai.com/alternate"
        provider = OpenAITTSProvider(config)
        self.assertTrue(provider.endpoint.official)
        with self.assertRaisesRegex(ValueError, "OPENAI_COMPATIBLE_API_KEY"):
            _ = provider.client
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "dedicated"
        self.assertEqual(OpenAITTSProvider(config).endpoint.key, "dedicated")

    def test_credentials_and_client_lifetime(self):
        config = get_openai_config()
        os.environ["OPENAI_BASE_URL"] = "https://legacy.invalid/v1"
        with patch.object(openai_tts, "OpenAI") as factory, patch.object(openai_tts.httpx, "Client") as transport:
            legacy = OpenAITTSProvider(config)
            factory.assert_not_called()
            self.assertIs(legacy.client, factory.return_value)
            self.assertEqual(factory.call_args.kwargs["api_key"], "official")
            legacy.close()
            factory.return_value.close.assert_called_once()
            factory.reset_mock()
            config.openai_base_url = "https://third.invalid/prefix"
            with self.assertRaisesRegex(ValueError, "OPENAI_COMPATIBLE_API_KEY"):
                _ = OpenAITTSProvider(config).client
            factory.assert_not_called()
            os.environ["OPENAI_COMPATIBLE_API_KEY"] = "dedicated"
            provider = OpenAITTSProvider(config)
            self.assertIs(provider.client, factory.return_value)
            self.assertEqual(factory.call_args.kwargs["api_key"], "dedicated")
            self.assertEqual(factory.call_args.kwargs["base_url"], config.openai_base_url)
            self.assertFalse(transport.call_args.kwargs["follow_redirects"])

    def test_rejects_url_credentials_and_unknown_official_price(self):
        config = get_openai_config()
        config.model_name = "future"
        self.assertEqual(OpenAITTSProvider(config).get_cost_estimate(10).kind, "unknown")
        for url in ("https://user:password@example.org", "https://api.openai.com@other.invalid"):
            config.openai_base_url = url
            with self.assertRaisesRegex(ValueError, "Credentials"):
                OpenAITTSProvider(config)

    @patch.object(openai_tts.httpx, "stream")
    def test_voice_discovery_redacts_padded_key(self, stream):
        config = get_openai_config()
        config.openai_base_url = "http://localhost:8880/v1"
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "compatible-secret "
        stream.side_effect = httpx.LocalProtocolError("Illegal header value b'Bearer compatible-secret '")
        with self.assertLogs(openai_tts.logger, "WARNING") as logs:
            self.assertTrue(openai_tts.list_openai_compatible_voices(config))
        self.assertIn("Voice discovery failed", logs.output[0])
        self.assertNotIn("compatible-secret", str(logs.output))

    @patch.object(openai_tts.httpx, "stream")
    def test_discovery_isolation_shapes_and_fallback(self, stream):
        config = get_openai_config()
        config.openai_base_url = "http://localhost:8880/prefix/v1/"
        config.openai_preset = "kokoro"
        response = stream.return_value.__enter__.return_value
        response.iter_bytes.return_value = [b'{"voices":["a",{"id":"b","name":"Bee"}]}']
        discover = openai_tts.list_openai_compatible_voices
        self.assertEqual(discover(config), [{"id": "a", "name": "a"}, {"id": "b", "name": "Bee"}])
        stream.assert_called_once_with("GET", "http://localhost:8880/prefix/v1/audio/voices",
                                       headers={}, timeout=10, follow_redirects=False)
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = "compatible"
        discover(config)
        self.assertEqual(stream.call_args.kwargs["headers"], {"Authorization": "Bearer compatible"})
        response.iter_bytes.return_value = [b"x" * (2 * 1024 * 1024 + 1)]
        with self.assertLogs(openai_tts.logger, "WARNING"):
            self.assertEqual(discover(config)[0]["id"], "af_bella")
        stream.side_effect = httpx.ConnectError("offline")
        with self.assertLogs(openai_tts.logger, "WARNING"):
            self.assertEqual(discover(config)[0]["id"], "af_bella")

    @patch.object(openai_tts.httpx, "stream")
    @patch.dict(os.environ, {}, clear=True)
    def test_openai_compatible_voice_discovery_failure_is_empty_for_ollama(
        self, stream
    ):
        stream.side_effect = httpx.ConnectError("offline")
        for preset in ("ollama", "lmstudio"):
            with self.subTest(preset=preset):
                config = GeneralConfig(None)
                config.openai_preset = preset
                with self.assertLogs(openai_tts.logger, "WARNING"):
                    self.assertEqual(
                        openai_tts.list_openai_compatible_voices(config), []
                    )

    def test_loopback_openai_compatible_tts_uses_no_cloud_key(self):
        canary = "sk-openai-canary-never-send"
        requests = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _record(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length)) if length else None
                requests.append((method, self.path, self.headers.get("Authorization"), payload))

            def do_GET(self):
                self._record("GET")
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self):
                self._record("POST")
                audio = wav_tone(800, 440).getvalue()
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(audio)))
                self.end_headers()
                self.wfile.write(audio)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": canary, "PATH": os.environ["PATH"]}, clear=True),
            tempfile.TemporaryDirectory() as directory,
        ):
            config = GeneralConfig(None)
            config.openai_preset = "ollama"
            config.openai_base_url = f"http://127.0.0.1:{server.server_address[1]}/v1"
            config.voice_name = "Zoey"
            provider = OpenAITTSProvider(config)
            self.addCleanup(provider.close)
            self.assertEqual(provider.endpoint.key, "not-needed")
            output = os.path.join(directory, "chapter.wav")
            with contextlib.ExitStack() as stack:
                if not shutil.which("ffmpeg"):
                    stack.enter_context(patch.object(openai_tts, "merge_audio_segments"))
                provider.text_to_speech(
                    "Hello from a local server.", output, AudioTags("Chapter", "Author", "Book", 1)
                )
            with self.assertLogs(openai_tts.logger, "WARNING") as logs:
                self.assertEqual(openai_tts.list_openai_compatible_voices(config), [])
            self.assertIn("Voice discovery failed", logs.output[0])
            if shutil.which("ffmpeg"):
                validate_playable_audio(output)

        self.assertFalse([item for item in requests if canary in (item[2] or "")])
        posts = [item for item in requests if item[0] == "POST"]
        self.assertEqual(len(posts), 1)
        _, path, authorization, payload = posts[0]
        self.assertEqual(path, "/v1/audio/speech")
        self.assertEqual(authorization, "Bearer not-needed")
        self.assertEqual(payload["model"], "phonon")
        self.assertEqual(payload["voice"], "Zoey")
        self.assertEqual(payload["response_format"], "wav")
        self.assertEqual([item[1] for item in requests if item[0] == "GET"], ["/v1/audio/voices"])


if __name__ == '__main__':
    unittest.main()
