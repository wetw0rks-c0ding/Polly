"""Editable local speech endpoints persisted in the private server data directory."""

import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
from pathlib import Path

import httpx

from ._files import check_credentials_fd, is_link, private_directory, regular_file
from .models import Problem

_FILE = "endpoints.json"
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
_FIELDS = frozenset({"url", "key", "allow_private", "label"})
_LOCK = threading.RLock()


def _host_ip(host):
    try:
        return ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return None


def _check_address(raw, allow_private):
    ip = ipaddress.ip_address(raw.split("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    # Unwrap IPv4-compatible IPv6 (::a.b.c.d) and NAT64 (64:ff9b::/96).
    unwrapped = False
    if ip.version == 6 and ip != ipaddress.ip_address("::1") and ip != ipaddress.ip_address("::"):
        if ip.packed[:12] == b"\x00" * 12:
            ip = ipaddress.ip_address(ip.packed[12:])
            unwrapped = True
        nat64_prefix = bytes.fromhex("0064ff9b0000000000000000")
        if (not unwrapped) and ip.version == 6 and ip.packed[:12] == nat64_prefix:
            ip = ipaddress.ip_address(ip.packed[12:])
            unwrapped = True
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        raise Problem(422, "forbidden_address")
    privileged_loopback = (
        not unwrapped
        and ip in (ipaddress.ip_address("127.0.0.1"), ipaddress.ip_address("::1"))
    )
    if ip.is_global:
        return
    if allow_private and ip.is_private:
        return
    if privileged_loopback:
        return
    raise Problem(422, "forbidden_address")


def validate_url(raw, allow_private):
    """Return a normalized base URL after enforcing the SSRF address policy."""
    if (
        not isinstance(raw, str)
        or not 0 < len(raw.strip()) <= 2048
        or _CONTROL.search(raw)
        or any(c in raw for c in "@?#\\")
    ):
        raise Problem(422, "invalid_url")
    try:
        url = httpx.URL(raw.strip())
    except (httpx.InvalidURL, ValueError):
        raise Problem(422, "invalid_url") from None
    if (
        url.scheme not in ("http", "https")
        or not url.host
        or url.userinfo
        or url.query
        or url.fragment
    ):
        raise Problem(422, "invalid_url")
    try:
        addresses = socket.getaddrinfo(
            url.host,
            url.port or (443 if url.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except (OSError, UnicodeError):
        raise Problem(422, "invalid_url") from None
    if not addresses:
        raise Problem(422, "invalid_url")
    for address in addresses:
        _check_address(address[4][0], allow_private)
    return httpx.URL(str(url).rstrip("/"))


def _normalize_key(value):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 4096 or _CONTROL.search(value):
        raise Problem(422, "invalid_request", "key")
    return value.strip() or None


def _local(host):
    host = host.lower().rstrip(".")
    if ip := _host_ip(host):
        return ip.is_loopback or ip.is_private
    return (
        host == "localhost"
        or host.endswith((".local", ".lan", ".home", ".home.arpa"))
        or "." not in host
    )


def _document(raw):
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise ValueError
    values = raw.get("endpoints")
    if not isinstance(values, dict):
        raise ValueError
    result = {}
    for identifier, item in values.items():
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
            raise ValueError
        if not isinstance(item, dict) or set(item) - _FIELDS:
            raise ValueError
        url = item.get("url")
        if not isinstance(url, str):
            raise ValueError
        parsed = httpx.URL(url)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.host
            or parsed.userinfo
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError
        key = item.get("key")
        if key is not None and (
            not isinstance(key, str)
            or not key
            or len(key) > 4096
            or _CONTROL.search(key)
        ):
            raise ValueError
        allow_private = item.get("allow_private", False)
        if not isinstance(allow_private, bool):
            raise ValueError
        label = item.get("label")
        if label is not None and (not isinstance(label, str) or len(label) > 100):
            raise ValueError
        entry = {"url": str(parsed).rstrip("/"), "allow_private": allow_private}
        if key:
            entry["key"] = key
        if label:
            entry["label"] = label
        result[identifier] = entry
    return result


class EndpointStore:
    """Merge editable endpoints with the environment profiles in one locked map."""

    def __init__(self, data_dir, config):
        self.data_dir = Path(data_dir)
        self.config = config

    @property
    def path(self):
        return self.data_dir / _FILE

    def _load(self):
        with _LOCK:
            try:
                with regular_file(self.data_dir, _FILE) as stream:
                    check_credentials_fd(stream.fileno())
                    if os.fstat(stream.fileno()).st_size > 256 * 1024:
                        raise ValueError
                    document = json.load(stream)
            except FileNotFoundError:
                return {}
            except (OSError, ValueError, RecursionError):
                raise Problem(503, "storage_unavailable") from None
        try:
            return _document(document)
        except (ValueError, httpx.InvalidURL):
            raise Problem(503, "storage_unavailable") from None

    def _write(self, values):
        path = self.path
        try:
            with private_directory(self.data_dir):
                tmp = tempfile.NamedTemporaryFile(
                    dir=self.data_dir, mode="w", delete=False
                )
                try:
                    with tmp:
                        check_credentials_fd(tmp.fileno())
                        json.dump({"version": 1, "endpoints": values}, tmp)
                        tmp.flush()
                        os.fsync(tmp.fileno())
                    if is_link(path):
                        raise Problem(503, "storage_unavailable")
                    os.replace(tmp.name, path)
                except BaseException:
                    Path(tmp.name).unlink(missing_ok=True)
                    raise
        except (OSError, ValueError, RuntimeError):
            raise Problem(503, "storage_unavailable") from None

    def _managed(self):
        return getattr(self.config, "stored_endpoints", set())

    def _info(self, identifier, item, stored):
        url = httpx.URL(item["url"])
        key = stored.get("key") or item.get("key")
        if not key and (key_env := item.get("key_env")):
            key = os.getenv(key_env)
        return dict(
            id=identifier,
            url=item["url"],
            label=stored.get("label") or item.get("label") or identifier,
            local=_local(url.host),
            has_key=bool(key),
            allow_private=bool(item.get("allow_private")),
            source="stored" if identifier in self._managed() else "env",
        )

    def list(self):
        with _LOCK:
            stored = self._load()
            return [
                self._info(identifier, item, stored.get(identifier, {}))
                for identifier, item in self.config.openai_endpoints.items()
            ]

    def save(self, identifier, url, key=None, allow_private=False, clear_key=False):
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
            raise Problem(422, "invalid_endpoint", "id")
        with _LOCK:
            stored = self._load()
            managed = self._managed()
            if identifier in self.config.openai_endpoints and identifier not in managed:
                raise Problem(409, "env_managed", "id")
            previous = stored.get(identifier)
            if clear_key:
                if previous is None:
                    raise Problem(404, "not_found", "id")
                private = (
                    previous.get("allow_private", False)
                    if allow_private is None
                    else allow_private is True
                )
                normalized = (
                    previous["url"]
                    if url is None
                    else str(validate_url(url, private)).rstrip("/")
                )
                entry = {**previous, "url": normalized, "allow_private": private}
                entry.pop("key", None)
                stored[identifier] = entry
                self._write(stored)
                profile = {
                    "url": normalized,
                    "allow_private": private,
                    "label": self.config.openai_endpoints.get(identifier, {}).get(
                        "label"
                    )
                    or entry.get("label")
                    or identifier,
                }
                self.config.openai_endpoints[identifier] = profile
                return self._info(identifier, profile, entry)
            if url is None:
                raise Problem(422, "invalid_url")
            allow_private = allow_private is True
            normalized = str(validate_url(url, allow_private)).rstrip("/")
            secret = _normalize_key(key)
            entry = {"url": normalized, "allow_private": allow_private}
            if secret:
                entry["key"] = secret
            elif previous and previous.get("key"):
                entry["key"] = previous["key"]
            stored[identifier] = entry
            self._write(stored)
            profile = {
                "url": normalized,
                "allow_private": allow_private,
                "label": identifier,
            }
            if entry.get("key"):
                profile["key"] = entry["key"]
            self.config.openai_endpoints[identifier] = profile
            managed.add(identifier)
            return self._info(identifier, profile, entry)

    def test(self, url, key=None, allow_private=False, identifier=None):
        """Probe one endpoint without persisting or logging anything."""
        allow_private = allow_private is True
        try:
            normalized = str(validate_url(url, allow_private))
        except Problem as exc:
            return {
                "ok": False,
                "models": [],
                "voices": [],
                "error": "forbidden_address"
                if exc.code == "forbidden_address"
                else "invalid_endpoint",
            }
        secret = _normalize_key(key)
        if identifier and secret is None:
            with _LOCK:
                try:
                    stored = self._load()
                except Problem:
                    stored = {}
                if identifier in self._managed():
                    secret = _normalize_key(stored.get(identifier, {}).get("key"))
        from .providers import fetch_ids

        item = {"url": normalized, "allow_private": allow_private}
        found = {}
        for name, path, keys, model in (
            ("models", "/models", ("data", "models"), True),
            ("voices", "/audio/voices", ("voices",), False),
        ):
            try:
                found[name] = (
                    fetch_ids(
                        item=item,
                        url=normalized,
                        key=secret,
                        path=path,
                        keys=keys,
                        model=model,
                    ),
                    None,
                )
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                found[name] = (
                    [],
                    None
                    if code == 404
                    else "authentication_failed"
                    if code in (401, 403)
                    else "invalid_endpoint",
                )
            except httpx.TimeoutException:
                found[name] = ([], "timeout")
            except (httpx.HTTPError, OSError):
                found[name] = ([], "connection_failed")
            except (TypeError, ValueError, KeyError, RecursionError):
                found[name] = ([], "invalid_endpoint")
        ok = any(ids for ids, error in found.values() if error is None)
        errors = {error for _, error in found.values() if error}
        return {
            "ok": ok,
            "models": found["models"][0],
            "voices": found["voices"][0],
            "error": None
            if ok
            else next(
                (
                    code
                    for code in (
                        "forbidden_address",
                        "authentication_failed",
                        "timeout",
                        "connection_failed",
                        "invalid_endpoint",
                    )
                    if code in errors
                ),
                "invalid_endpoint",
            ),
        }

    def delete(self, identifier):
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
            raise Problem(422, "invalid_endpoint", "id")
        with _LOCK:
            stored = self._load()
            managed = self._managed()
            if identifier in self.config.openai_endpoints and identifier not in managed:
                raise Problem(409, "env_managed", "id")
            if identifier not in stored:
                raise Problem(404, "not_found", "id")
            del stored[identifier]
            self._write(stored)
            self.config.openai_endpoints.pop(identifier, None)
            managed.discard(identifier)

    def apply(self):
        """Merge stored endpoints into the live map; environment profiles win."""
        with _LOCK:
            try:
                stored = self._load()
            except Problem:
                raise ValueError(f"Corrupt endpoint store: {self.path}") from None
            managed = set()
            for identifier, entry in stored.items():
                if identifier in self.config.openai_endpoints:
                    continue
                profile = {
                    "url": entry["url"],
                    "allow_private": entry.get("allow_private", False),
                    "label": entry.get("label") or identifier,
                }
                if entry.get("key"):
                    profile["key"] = entry["key"]
                self.config.openai_endpoints[identifier] = profile
                managed.add(identifier)
            self.config.stored_endpoints = managed
