"""Summarizer-text step 0 (Q14): the local-model client and the endpoint check live in ``utils``.

The anonymizer's Pass 2 and the summarizer both send text to a ``llama-server``; both use this one
client, and the client refuses any endpoint that is not on this machine or the experiment's
network. No model and no network: the endpoint check only parses URLs.
"""
from __future__ import annotations

import time

import pytest

from utils import llama
from utils.llama import EndpointRefused, LlamaClient, LlamaError, ModelLoadError, check_endpoint
from utils.testing import StubLlama


@pytest.fixture
def server():
    servers = []

    def make(**kw):
        servers.append(StubLlama(**kw))
        return servers[-1]

    yield make
    for s in servers:
        s.close()


HI = [{"role": "user", "content": "hi"}]


# --- box 1: the client and the check are in utils ------------------------------------------

def test_the_client_and_its_errors_are_in_utils():
    for obj in (LlamaClient, LlamaError, check_endpoint, EndpointRefused, ModelLoadError):
        assert obj.__module__ == "utils.llama"
    assert llama.LOCAL_NAMES == {"localhost"} and len(llama.RFC1918) == 3


def test_the_client_checks_its_endpoint_at_construction():
    with pytest.raises(EndpointRefused):
        LlamaClient("https://api.anthropic.com/v1")
    assert LlamaClient("http://127.0.0.1:8080/").url == "http://127.0.0.1:8080"


def test_the_errors_are_the_kinds_callers_catch():
    assert issubclass(EndpointRefused, ValueError)
    assert issubclass(ModelLoadError, RuntimeError) and issubclass(LlamaError, RuntimeError)


# --- box 2: the endpoint check refuses anything not loopback, RFC 1918 or allowlisted ---
# (moved from anonymizer/tests/test_model.py, anonymizer dev-plan step 9 box 3)

HOSTED = [
    "https://api.anthropic.com/v1/messages",
    "https://api.openai.com/v1/chat/completions",
    "http://api.openai.com:80/v1",
    "https://generativelanguage.googleapis.com/v1beta",
    "https://8.8.8.8/v1",                       # a public address
    "http://localhost.example.com/v1",          # looks local, is not
    "http://127.0.0.1.example.com/v1",          # likewise
    "http://localhost@api.openai.com/v1",       # user info hiding the real host
    "http://169.254.169.254/latest",            # link-local: cloud metadata, not a private network
    "http://172.32.0.1/v1",                     # just outside 172.16.0.0/12
    "http://[2001:db8::1]/v1",                  # a global IPv6 address
    "http://0.0.0.0:8000/v1",                   # unspecified, not loopback
]
LOCAL = [
    "http://localhost:11434/v1",
    "http://127.0.0.1:8000/v1",
    "http://127.8.9.10/v1",
    "http://[::1]:8000/v1",
    "http://10.0.0.5:8000/v1",
    "https://172.16.4.2/v1",
    "http://172.31.255.254/v1",
    "http://192.168.1.20:8080/v1",
]


@pytest.mark.parametrize("url", HOSTED)
def test_hosted_endpoints_are_refused(url):
    with pytest.raises(EndpointRefused):
        check_endpoint(url)


@pytest.mark.parametrize("url", LOCAL)
def test_loopback_and_rfc1918_endpoints_are_accepted(url):
    assert check_endpoint(url) == url


@pytest.mark.parametrize("url", ["ftp://127.0.0.1/model", "file:///tmp/model.sock", "127.0.0.1:8000", "", "http:///v1"])
def test_anything_but_an_http_url_with_a_host_is_refused(url):
    with pytest.raises(EndpointRefused):
        check_endpoint(url)


def test_an_allowlisted_network_is_accepted():
    assert check_endpoint("http://100.64.3.7:8000/v1", allow=["100.64.0.0/10"])
    with pytest.raises(EndpointRefused):
        check_endpoint("http://100.128.0.1:8000/v1", allow=["100.64.0.0/10"])


def test_an_allowlisted_internal_domain_is_accepted_with_its_subdomains():
    allow = ["gpu.cms.example.org"]
    assert check_endpoint("https://gpu.cms.example.org/v1", allow=allow)
    assert check_endpoint("https://node3.gpu.cms.example.org/v1", allow=allow)
    for url in ("https://evilgpu.cms.example.org/v1", "https://gpu.cms.example.org.evil.example.com/v1"):
        with pytest.raises(EndpointRefused):
            check_endpoint(url, allow=allow)


def test_host_names_are_compared_without_case_or_trailing_dot():
    assert check_endpoint("http://LOCALHOST./v1")
    assert check_endpoint("https://GPU.cms.example.org./v1", allow=["gpu.CMS.example.org"])


def test_an_allowlist_cannot_admit_a_hosted_api():
    for entry in ("0.0.0.0/0", "::/0", "com", "openai.com"):
        with pytest.raises(ValueError):
            check_endpoint("http://127.0.0.1/v1", allow=[entry])


def test_the_refusal_names_the_host_but_not_the_path():
    with pytest.raises(EndpointRefused, match="api.anthropic.com") as e:
        check_endpoint("https://api.anthropic.com/v1/messages?key=secret")
    assert "secret" not in str(e.value)


# --- box 2: the client against a stub llama-server on 127.0.0.1 ---------------------------
# (test_the_client_retries_once_then_raises moved from anonymizer/tests/test_llama_span_model.py;
# the rest test directly what the anonymizer tests reached only through its referee and finder)

def test_the_stub_server_is_a_local_llama_server(server):
    s = server(answer="ok")
    assert s.url.startswith("http://127.0.0.1:")
    assert LlamaClient(s.url).chat(HI, max_tokens=4) == "ok"
    [(path, body)] = s.requests
    assert path == "/v1/chat/completions" and body["messages"] == HI


def test_the_client_retries_once_then_raises(server):
    s = server(fail_first=2, answer="x")
    c = LlamaClient(s.url)
    with pytest.raises(LlamaError):
        c.chat(HI, max_tokens=4)
    assert len(s.requests) == 2


def test_a_failed_call_is_retried_once(server):
    s = server(fail_first=1, answer="x")
    assert LlamaClient(s.url).chat(HI, max_tokens=4) == "x"
    assert len(s.requests) == 2


def test_no_retry_when_retries_is_zero(server):
    s = server(fail_first=1)
    with pytest.raises(LlamaError):
        LlamaClient(s.url, retries=0).chat(HI, max_tokens=4)
    assert len(s.requests) == 1


def test_a_slow_server_times_out_and_is_retried(server):
    s = server(delay=0.5)
    t0 = time.monotonic()
    with pytest.raises(LlamaError):
        LlamaClient(s.url, timeout=0.1).chat(HI, max_tokens=4)
    assert len(s.requests) == 2 and time.monotonic() - t0 < 2


def test_the_error_does_not_carry_the_text_sent(server):
    s = server(status=500)
    with pytest.raises(LlamaError) as e:
        LlamaClient(s.url).chat([{"role": "user", "content": "Smith checked HBP02"}], max_tokens=4)
    assert "Smith" not in str(e.value)


def test_answers_are_deterministic_with_thinking_off(server):
    s = server()
    LlamaClient(s.url, seed=7, model="qwen").chat(HI, max_tokens=16, grammar='root ::= "x"')
    [(_, body)] = s.requests
    assert (body["temperature"], body["seed"], body["model"], body["max_tokens"]) == (0, 7, "qwen", 16)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["grammar"] == 'root ::= "x"'


def test_no_grammar_is_sent_unless_given(server):
    s = server()
    LlamaClient(s.url).chat(HI, max_tokens=4)
    assert "grammar" not in s.requests[0][1]


def test_the_health_check_passes_when_the_server_says_ok(server):
    s = server()
    LlamaClient(s.url).server_up("the summarizer")
    assert s.health_checks == 1 and s.requests == []


@pytest.mark.parametrize("health", [503, 500])
def test_a_server_that_is_not_ready_fails_the_health_check(server, health):
    s = server(health=health)
    with pytest.raises(ModelLoadError, match="the summarizer"):
        LlamaClient(s.url).server_up("the summarizer")


def test_no_server_fails_the_health_check():
    with pytest.raises(ModelLoadError):
        LlamaClient("http://127.0.0.1:9", timeout=0.5).server_up("the summarizer")
