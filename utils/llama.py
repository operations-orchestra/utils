"""One client for a local ``llama-server``, and the check that keeps text on this machine or network.

Moved from the anonymizer (summarizer-text dev-plan step 0, Q14): the anonymizer's Pass 2 and the
summarizer both send not-yet-public text to a model, and both use this client.

``check_endpoint`` accepts only ``localhost``, a loopback or RFC 1918 address, or a host on an
allowlist that cannot admit the public internet (operations-orchestra/CLAUDE.md, "Raw text never
reaches a hosted model"). ``LlamaClient`` runs it at construction, so no client can point at a
hosted API.

``llama-server`` speaks the OpenAI-compatible ``/v1/chat/completions``. The client holds what every
caller needs alike: the checked endpoint; a short request ``timeout``; ``retries`` more attempts after
a failed request; deterministic answers (temperature 0, ``seed``, Qwen3's thinking off); and the
server half of the start-up health check (``/health`` says ``ok``). Each caller adds its own question
and answer check on top.
"""
from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.request
from typing import Any, Iterable, Optional, Sequence, Union
from urllib.parse import urlsplit

Network = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]

# Private networks accepted without an allowlist: RFC 1918. Loopback is checked separately.
RFC1918: tuple[Network, ...] = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
LOCAL_NAMES = frozenset({"localhost"})

_FAILURES = (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError)


class EndpointRefused(ValueError):
    """The model endpoint is not on this machine or a private network: raw text must not go there."""


class ModelLoadError(RuntimeError):
    """A model did not load or its server is not ready. Start-up stops: no text may be processed without it."""


class LlamaError(RuntimeError):
    """A request failed after every attempt. The message never holds the text sent."""


def _allowlist(allow: Iterable[str]) -> tuple[tuple[Network, ...], tuple[str, ...]]:
    """Split the allowlist into networks and internal domain names, refusing over-broad entries."""
    nets: list[Network] = []
    domains: list[str] = []
    for entry in allow:
        try:
            net = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            domain = entry.strip().rstrip(".").lower()
            if domain.count(".") < 2:
                raise ValueError(f"allowlisted domain {entry!r} is too broad: give an internal host or subdomain "
                                 "(at least three labels, e.g. gpu.cms.example.org)") from None
            domains.append(domain)
        else:
            if net.is_global or net.prefixlen == 0:
                raise ValueError(f"allowlisted network {entry!r} reaches the public internet")
            nets.append(net)
    return tuple(nets), tuple(domains)


def _is_local_ip(ip: Union[ipaddress.IPv4Address, ipaddress.IPv6Address], nets: Sequence[Network]) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return True
    return any(ip.version == n.version and ip in n for n in (*RFC1918, *nets))


def check_endpoint(url: str, allow: Iterable[str] = ()) -> str:
    """Return ``url`` if raw text may be sent there; raise ``EndpointRefused`` otherwise.

    Accepted: ``localhost``, a loopback address, an RFC 1918 address, or a host on the
    ``allow`` list. Each ``allow`` entry is a non-public network (``100.64.0.0/10``) or an
    internal domain name, which admits itself and its subdomains. Host names are compared
    as written: nothing is resolved, so the check needs no network and cannot be redirected
    by DNS. The scheme must be ``http`` or ``https``.
    """
    nets, domains = _allowlist(allow)
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # raises on a malformed port
    except ValueError:
        host = None
        parts = None
    if parts is None or parts.scheme not in ("http", "https") or not host:
        raise EndpointRefused("model endpoint must be an http(s) URL with a host")
    host = host.rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ok = host in LOCAL_NAMES or any(host == d or host.endswith("." + d) for d in domains)
    else:
        ok = _is_local_ip(ip, nets)
    if not ok:
        raise EndpointRefused(f"model endpoint host {host!r} is not loopback, RFC 1918 or allowlisted: "
                              "raw text may go only to a model on this machine or the experiment's network")
    return url


class LlamaClient:
    def __init__(self, url: str, allow: Iterable[str] = (), *, timeout: float = 10.0, retries: int = 1,
                 seed: int = 0, model: str = "local"):
        self.url = check_endpoint(url, allow).rstrip("/")
        self.timeout, self.retries, self.seed, self.model = timeout, max(0, retries), seed, model

    def server_up(self, part: str) -> None:
        """Raise ``ModelLoadError`` unless ``/health`` answers ``ok``; ``part`` names the caller."""
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=self.timeout) as resp:
                status = json.load(resp).get("status")
        except (*_FAILURES, AttributeError) as e:
            raise ModelLoadError(f"{part} at {self.url} failed its health check ({type(e).__name__}): "
                                 f"{part} cannot start") from e
        if status != "ok":
            raise ModelLoadError(f"{part} at {self.url} is not ready: {part} cannot start")

    def body(self, messages: list[dict], *, max_tokens: int, grammar: Optional[str] = None) -> dict:
        out = {"model": self.model, "messages": messages, "temperature": 0, "seed": self.seed,
               "max_tokens": max_tokens, "chat_template_kwargs": {"enable_thinking": False}}
        if grammar is not None:
            out["grammar"] = grammar
        return out

    def post(self, body: dict) -> Any:
        """The assistant message's content for ``body``, retried; ``LlamaError`` after the last attempt."""
        data = json.dumps(body).encode()
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(f"{self.url}/v1/chat/completions", data=data,
                                             headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.load(resp)["choices"][0]["message"]["content"]
            except _FAILURES as e:
                if attempt == self.retries:
                    raise LlamaError(f"llama-server at {self.url} failed ({type(e).__name__}) "
                                     f"after {attempt + 1} attempt(s)") from e

    def chat(self, messages: list[dict], *, max_tokens: int, grammar: Optional[str] = None) -> Any:
        return self.post(self.body(messages, max_tokens=max_tokens, grammar=grammar))
