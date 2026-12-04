"""Summarizer-text step 0 (Q14): the local-model client and the endpoint check live in ``utils``.

The anonymizer's Pass 2 and the summarizer both send text to a ``llama-server``; both use this one
client, and the client refuses any endpoint that is not on this machine or the experiment's
network. No model and no network: the endpoint check only parses URLs.
"""
from __future__ import annotations

import pytest

from utils import llama
from utils.llama import EndpointRefused, LlamaClient, LlamaError, ModelLoadError, check_endpoint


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
