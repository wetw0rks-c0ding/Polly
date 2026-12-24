"""Editable local endpoint store, address policy and HTTP boundary."""

import json
import os
import socket
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from audiobook_generator.server.config import ServerConfig
from audiobook_generator.server.endpoints import validate_url
from audiobook_generator.server.models import Problem
from audiobook_generator.server.providers import discover, endpoint

from .helpers import Base

URL = "/api/settings/endpoints"
CANARY = "sk-endpoint-CANARY"


class ProbeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append((self.path, dict(self.headers)))
        if self.path == "/v1/models":
            self.reply(200, {"data": [{"id": "probe-model"}, {"id": "probe/model"}]})
        elif self.path == "/v1/audio/voices" and not self.server.missing_voices:
            self.reply(200, {"voices": ["probe_voice", "other-voice"]})
        else:
            self.reply(404, {"error": "not found"})

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class ProbeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, missing_voices=False):
        super().__init__(("127.0.0.1", 0), ProbeHandler)
        self.missing_voices = missing_voices
        self.requests = []


class EndpointTests(Base):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        for key in (
            "OPENAI_API_KEY",
            "OPENAI_COMPATIBLE_API_KEY",
            "OPENAI_BASE_URL",
            "ETA_OPENAI_ENDPOINTS",
            "ETA_DATA_DIR",
            "ETA_AUTH_TOKEN",
            "ETA_UI_CREDENTIALS",
        ):
            os.environ.pop(key, None)
        super().setUp()
        self.path = self.root / "endpoints.json"

    def check(self, response, status=200, error=None):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("CANARY", response.text)
        data = response.json()
        if error:
            self.assertEqual(data["error"]["code"], error)
        return data

    def save(self, **body):
        return self.client.put(URL, json=body)

    def items(self, response):
        return {item["id"]: item for item in self.check(response)["endpoints"]}

    def test_list_configured_profiles(self):
        items = self.items(self.client.get(URL))
        self.assertTrue({"official", "ollama", "lmstudio"} <= set(items))
        self.assertEqual(items["ollama"]["url"], "http://localhost:11434/v1")
        self.assertEqual(items["ollama"]["source"], "env")
        self.assertFalse(items["ollama"]["has_key"])
        self.assertNotIn("key", items["ollama"])

    def test_save_is_write_only_live_and_deletable(self):
        saved = self.items(
            self.save(id="custom", url="http://127.0.0.1:8880/v1", key=CANARY)
        )["custom"]
        self.assertEqual(saved["source"], "stored")
        self.assertTrue(saved["has_key"])
        self.assertEqual(saved["url"], "http://127.0.0.1:8880/v1")
        self.assertNotIn("key", saved)
        self.assertEqual(
            json.loads(self.path.read_text())["endpoints"]["custom"]["key"], CANARY
        )
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        catalog = self.check(self.client.get("/api/providers"))
        openai = next(p for p in catalog["providers"] if p["id"] == "openai")
        field = next(
            f for f in openai["options_schema"]["fields"] if f["key"] == "endpoint_id"
        )
        self.assertIn("custom", field["enum"])
        self.assertIn("custom", self.config.openai_endpoints)
        remaining = self.items(self.client.delete(URL + "/custom"))
        self.assertNotIn("custom", remaining)
        self.assertNotIn("custom", self.config.openai_endpoints)

    def test_address_policy(self):
        for url, allow in (
            ("http://169.254.169.254/v1", False),
            ("http://169.254.169.254/v1", True),
            ("http://[::ffff:169.254.169.254]/v1", True),
            ("http://192.168.1.20:8880/v1", False),
            ("http://10.0.0.5/v1", False),
            ("http://0.0.0.0/v1", False),
            ("http://224.0.0.1/v1", False),
        ):
            with self.subTest(url=url, allow=allow):
                self.check(
                    self.save(id="blocked", url=url, allow_private=allow),
                    422,
                    "forbidden_address",
                )
        self.assertFalse(self.path.exists())
        for url in (
            "http://127.0.0.1:8880/v1",
            "http://192.168.1.20:8880/v1",
            "http://10.0.0.5/v1",
        ):
            with self.subTest(url=url):
                saved = self.items(
                    self.save(id="allowed", url=url, allow_private=True)
                )["allowed"]
                self.assertEqual(saved["url"], url)
        self.items(self.save(id="loop", url="http://127.0.0.1:8880/v1"))

    def test_hostname_resolving_to_metadata_is_rejected(self):
        with patch(
            "socket.getaddrinfo",
            return_value=[(0, 0, 0, 0, ("169.254.169.254", 80))],
        ):
            with self.assertRaises(Problem) as caught:
                validate_url("http://metadata.example/v1", True)
        self.assertEqual(caught.exception.code, "forbidden_address")

    def test_env_managed_ids_are_read_only(self):
        for identifier in ("official", "ollama", "lmstudio"):
            with self.subTest(identifier=identifier):
                self.check(
                    self.save(id=identifier, url="http://127.0.0.1:8880/v1"),
                    409,
                    "env_managed",
                )
                self.check(
                    self.client.delete(URL + "/" + identifier), 409, "env_managed"
                )
        self.config.openai_endpoints["fromenv"] = {"url": "http://127.0.0.1:9999/v1"}
        self.check(
            self.save(id="fromenv", url="http://127.0.0.1:8880/v1"), 409, "env_managed"
        )
        self.assertFalse(self.path.exists())

    def test_invalid_ids_urls_and_keys(self):
        for identifier in ("", "bad id", "../x", "x" * 65):
            with self.subTest(identifier=identifier):
                self.check(
                    self.save(id=identifier, url="http://127.0.0.1:8880/v1"),
                    422,
                    "invalid_request",
                )
        for url in (
            "file:///tmp/model",
            "http://user:pass@127.0.0.1/v1",
            "http://127.0.0.1/v1?token=x",
            "http://127.0.0.1/v1#frag",
            "not-a-url",
        ):
            with self.subTest(url=url):
                self.check(self.save(id="bad", url=url), 422, "invalid_url")
        for key in ("a\nb", "a\x00", "x" * 4097):
            with self.subTest(key=key):
                self.check(
                    self.save(id="bad", url="http://127.0.0.1:8880/v1", key=key),
                    422,
                    "invalid_request",
                )
        self.assertFalse(self.path.exists())

    def test_symlinked_store_is_never_written(self):
        target = self.root / "other.json"
        target.write_text('{"version":1,"endpoints":{}}')
        self.path.symlink_to(target)
        for response in (
            self.client.get(URL),
            self.save(id="custom", url="http://127.0.0.1:8880/v1"),
            self.client.delete(URL + "/custom"),
        ):
            self.check(response, 503, "storage_unavailable")
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_text(), '{"version":1,"endpoints":{}}')

    def test_stored_entries_load_on_start_and_env_wins(self):
        self.items(self.save(id="custom", url="http://127.0.0.1:8880/v1", key=CANARY))
        fresh = ServerConfig(output_root=self.config.output_root)
        self.assertEqual(
            fresh.openai_endpoints["custom"]["url"], "http://127.0.0.1:8880/v1"
        )
        self.assertIn("custom", fresh.stored_endpoints)
        os.environ["ETA_OPENAI_ENDPOINTS"] = json.dumps(
            {"custom": {"url": "http://127.0.0.1:9999/v1"}}
        )
        overridden = ServerConfig(output_root=self.config.output_root)
        self.assertEqual(
            overridden.openai_endpoints["custom"]["url"], "http://127.0.0.1:9999/v1"
        )
        self.assertNotIn("custom", overridden.stored_endpoints)

    def probe_server(self, missing_voices=False):
        server = ProbeServer(missing_voices)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def probe(self, url, **body):
        return self.check(
            self.client.post(URL + "/test", json={"url": url, **body})
        )

    def test_round_trip_probe_save_catalog_delete(self):
        url = f"http://127.0.0.1:{self.probe_server().server_address[1]}/v1"
        probed = self.probe(url)
        self.assertTrue(probed["ok"])
        self.assertEqual(probed["voices"], ["probe_voice", "other-voice"])
        saved = self.items(self.save(id="roundtrip", url=url, key=CANARY))[
            "roundtrip"
        ]
        self.assertEqual(saved["source"], "stored")
        self.assertTrue(saved["has_key"])
        catalog = self.check(self.client.get("/api/providers"))
        openai = next(p for p in catalog["providers"] if p["id"] == "openai")
        field = next(
            f for f in openai["options_schema"]["fields"] if f["key"] == "endpoint_id"
        )
        self.assertIn("roundtrip", field["enum"])
        remaining = self.items(self.client.delete(URL + "/roundtrip"))
        self.assertNotIn("roundtrip", remaining)
        self.assertNotIn("roundtrip", self.config.openai_endpoints)

    def test_probe_reports_models_and_voices(self):
        port = self.probe_server().server_address[1]
        result = self.probe(f"http://127.0.0.1:{port}/v1/")
        self.assertTrue(result["ok"])
        self.assertEqual(result["models"], ["probe-model", "probe/model"])
        self.assertEqual(result["voices"], ["probe_voice", "other-voice"])
        self.assertIsNone(result["error"])

    def test_probe_tolerates_missing_voices(self):
        port = self.probe_server(missing_voices=True).server_address[1]
        result = self.probe(f"http://127.0.0.1:{port}/v1")
        self.assertTrue(result["ok"])
        self.assertEqual(result["models"], ["probe-model", "probe/model"])
        self.assertEqual(result["voices"], [])
        self.assertIsNone(result["error"])

    def test_probe_rejects_metadata_address(self):
        for url in (
            "http://169.254.169.254/v1",
            "http://[::ffff:169.254.169.254]/v1",
        ):
            with self.subTest(url=url):
                result = self.probe(url, allow_private=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], "forbidden_address")
                self.assertEqual((result["models"], result["voices"]), ([], []))

    def test_probe_connection_refused(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        result = self.probe(f"http://127.0.0.1:{port}/v1")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "connection_failed")
        self.assertEqual((result["models"], result["voices"]), ([], []))

    def test_probe_never_sends_the_official_key(self):
        os.environ["OPENAI_API_KEY"] = CANARY
        server = self.probe_server()
        port = server.server_address[1]
        self.assertTrue(self.probe(f"http://127.0.0.1:{port}/v1")["ok"])
        self.assertTrue(server.requests)
        for _, headers in server.requests:
            self.assertNotIn("authorization", {k.lower() for k in headers})
            self.assertNotIn(CANARY, json.dumps(headers))
        server.requests.clear()
        self.assertTrue(
            self.probe(f"http://127.0.0.1:{port}/v1", key="sk-supplied")["ok"]
        )
        sent = {
            value
            for _, headers in server.requests
            for name, value in headers.items()
            if name.lower() == "authorization"
        }
        self.assertEqual(sent, {"Bearer sk-supplied"})
        self.assertNotIn(CANARY, json.dumps(server.requests))

    def test_saved_key_reaches_endpoint_and_discovery(self):
        server = self.probe_server()
        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
        self.items(self.save(id="custom", url=url, key=CANARY))
        self.assertEqual(endpoint(self.config, "custom").key, CANARY)
        os.environ["OPENAI_API_KEY"] = "sk-official-CANARY"
        self.assertEqual(endpoint(self.config, "custom").key, CANARY)
        self.assertEqual(
            discover(self.config, "custom"), (["probe_voice", "other-voice"], "live")
        )
        sent = [
            value
            for _, headers in server.requests
            for name, value in headers.items()
            if name.lower() == "authorization"
        ]
        self.assertEqual(sent, ["Bearer " + CANARY])

    def test_clear_key_removes_secret_without_deleting_endpoint(self):
        server = self.probe_server()
        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
        saved = self.items(
            self.save(
                id="lan-box",
                url=url,
                key=CANARY,
                allow_private=True,
            )
        )["lan-box"]
        self.assertTrue(saved["has_key"])
        cleared = self.items(
            self.client.put(URL, json={"id": "lan-box", "clear_key": True})
        )
        self.assertEqual(
            cleared["lan-box"],
            {
                "id": "lan-box",
                "url": url,
                "label": "lan-box",
                "local": True,
                "has_key": False,
                "allow_private": True,
                "source": "stored",
            },
        )
        self.assertNotIn("key", json.loads(self.path.read_text())["endpoints"]["lan-box"])
        self.assertNotIn("key", self.config.openai_endpoints["lan-box"])
        self.assertNotIn(CANARY, self.path.read_text())
        self.assertEqual(endpoint(self.config, "lan-box").key, "not-needed")
        self.assertTrue(self.probe(url, id="lan-box")["ok"])
        for _, headers in server.requests:
            self.assertNotIn("authorization", {k.lower() for k in headers})
        catalog = self.check(self.client.get("/api/providers"))
        openai = next(p for p in catalog["providers"] if p["id"] == "openai")
        field = next(
            f for f in openai["options_schema"]["fields"] if f["key"] == "endpoint_id"
        )
        self.assertIn("lan-box", field["enum"])
        self.assertEqual(
            self.check(self.client.put(URL, json={"id": "lan-box", "clear_key": True}))
            ["endpoints"][0]["has_key"],
            False,
        )
        self.check(
            self.client.put(URL, json={"id": "missing", "clear_key": True}),
            404,
            "not_found",
        )

    def test_probe_uses_saved_key_by_id_and_never_uses_official_key(self):
        server = self.probe_server()
        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
        self.items(self.save(id="custom", url=url, key=CANARY))
        self.items(self.save(id="keyless", url=url))
        os.environ["OPENAI_API_KEY"] = "sk-official-CANARY"
        result = self.probe(url, id="custom")
        self.assertTrue(result["ok"])
        sent = {
            value
            for _, headers in server.requests
            for name, value in headers.items()
            if name.lower() == "authorization"
        }
        self.assertEqual(sent, {"Bearer " + CANARY})
        self.assertNotIn("sk-official-CANARY", json.dumps(server.requests))
        server.requests.clear()
        self.assertTrue(self.probe(url, id="custom", key="sk-explicit")["ok"])
        sent = {
            value
            for _, headers in server.requests
            for name, value in headers.items()
            if name.lower() == "authorization"
        }
        self.assertEqual(sent, {"Bearer sk-explicit"})
        for body in ({"id": "keyless"}, {"id": "unknown"}):
            with self.subTest(body=body):
                server.requests.clear()
                self.assertTrue(self.probe(url, **body)["ok"])
                for _, headers in server.requests:
                    self.assertNotIn("authorization", {k.lower() for k in headers})
                    self.assertNotIn("CANARY", json.dumps(headers))

    def test_concurrent_save_delete_keeps_reads_working(self):
        from concurrent.futures import ThreadPoolExecutor

        url = f"http://127.0.0.1:{self.probe_server().server_address[1]}/v1"
        failures = []
        stop = threading.Event()

        def writer():
            try:
                for _ in range(40):
                    for call in (
                        lambda: self.save(id="churn", url=url, key=CANARY),
                        lambda: self.client.delete(URL + "/churn"),
                    ):
                        try:
                            response = call()
                            if response.status_code >= 500:
                                failures.append(("write", response.status_code))
                        except Exception as exc:  # noqa: BLE001 - recorded as failure
                            failures.append(("write", repr(exc)))
            finally:
                stop.set()

        def reader(path):
            while not stop.is_set():
                try:
                    response = self.client.get(path)
                    if response.status_code >= 500:
                        failures.append((path, response.status_code))
                except Exception as exc:  # noqa: BLE001 - recorded as failure
                    failures.append((path, repr(exc)))
                    return

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(writer),
                pool.submit(reader, "/api/providers"),
                pool.submit(reader, "/api/providers/openai/voices?endpoint_id=churn"),
                pool.submit(reader, "/api/providers/openai/voices?endpoint_id=official"),
            ]
            for future in futures:
                future.result()
        self.assertEqual(failures, [])
