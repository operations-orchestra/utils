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
