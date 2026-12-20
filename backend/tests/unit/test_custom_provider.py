"""Custom AI provider safety checks (app/providers/custom.py) and the provider catalogue facts."""

import pytest

from app.providers import custom, registry
from app.providers.custom import EndpointRefused

ALLOW = ("openrouter.ai", "api.sarvam.ai", "llm.example.org")


def public(_host):
    return ["104.18.2.3"]


def resolves_to(*addrs):
    return lambda _host: list(addrs)


# Covers: REQ-AIP-007
def test_allowlisted_public_https_host_is_accepted_and_cleaned():
    assert custom.check_base_url("https://LLM.example.org/v1/", ALLOW, public) == "https://llm.example.org/v1"
    assert custom.check_base_url("https://eu.llm.example.org:443/v1", ALLOW, public) == "https://eu.llm.example.org/v1"


# Covers: REQ-AIP-007
@pytest.mark.parametrize("url,why", [
    ("http://llm.example.org/v1", "https"),
    ("https://key:secret@llm.example.org/v1", "key field"),
    ("https://llm.example.org:8443/v1", "443"),
    ("https://llm.example.org/v1?x=1", "query"),
    ("https://10.0.0.5/v1", "IP address"),
    ("https://[::1]/v1", "IP address"),
    ("https://evil.example.com/v1", "approved AI hosts"),
    ("https://example.org.evil.com/v1", "approved AI hosts"),
    ("https://notllm.example.org/v1", "approved AI hosts"),
    ("ftp://llm.example.org", "https"),
    ("", "https"),
])
def test_unsafe_or_unlisted_addresses_are_refused(url, why):
    with pytest.raises(EndpointRefused, match=why):
        custom.check_base_url(url, ALLOW, public)


# Covers: REQ-AIP-007
@pytest.mark.parametrize("addr", ["127.0.0.1", "10.1.2.3", "192.168.1.10", "172.16.0.1", "169.254.169.254",
                                  "100.64.0.1", "::1", "fd00::1", "::ffff:10.0.0.1", "0.0.0.0", "224.0.0.1"])
def test_hosts_that_resolve_to_private_or_metadata_addresses_are_refused(addr):
    # an allowlisted name whose DNS points inside our network (or at cloud metadata) is still refused
    with pytest.raises(EndpointRefused, match="private or reserved"):
        custom.check_base_url("https://llm.example.org/v1", ALLOW, resolves_to("104.18.2.3", addr))


# Covers: REQ-AIP-007
def test_spec_checks_header_models_and_capabilities():
    spec = custom.check_spec(" My Lab ", "https://llm.example.org/v1", "x-api-key", ["m-1", "m-1", "org/m-2"],
                             ["chat", "translation"], ALLOW, public)
    assert spec.name == "My Lab" and spec.models == ("m-1", "org/m-2") and spec.capabilities == ("chat", "translation")
    bad = [
        dict(name="X"),
        dict(auth_header="Host"),
        dict(auth_header="Cookie"),
        dict(auth_header="x api key"),
        dict(models=[]),
        dict(models=["ok", "bad model"]),
        dict(models=[f"m{i}" for i in range(custom.MAX_MODELS + 1)]),
        dict(capabilities=["chat", "mind-reading"]),
        dict(capabilities=[]),
    ]
    base = dict(name="My Lab", base_url="https://llm.example.org/v1", auth_header="Authorization",
                models=["m-1"], capabilities=["chat"])
    for change in bad:
        with pytest.raises(EndpointRefused):
            custom.check_spec(**{**base, **change}, allowlist=ALLOW, resolve=public)


# Covers: REQ-AIP-005
def test_catalogue_lists_openrouter_indian_and_custom_providers_honestly():
    entries = {e.id: (e, implemented) for e, implemented in registry.catalogue()}
    for pid in ("openrouter", "sarvam", "sarvam-translate", "krutrim", "ai4bharat-indictrans2", "custom"):
        assert pid in entries
        assert entries[pid][1] is False, f"{pid} has no adapter, so it must not look usable"
    india = {pid for pid, (e, _) in entries.items() if e.origin == "india"}
    assert india == {"sarvam", "sarvam-translate", "krutrim"}
    translation = {pid for pid, (e, _) in entries.items() if "translation" in e.capabilities}
    assert translation == {"sarvam-translate", "ai4bharat-indictrans2"}
    for pid in ("openrouter", "sarvam", "sarvam-translate", "krutrim", "ai4bharat-indictrans2"):
        e = entries[pid][0]
        assert e.docs_url.startswith("https://") and e.kannada
    assert entries["ai4bharat-indictrans2"][0].requires_setup and entries["custom"][0].requires_setup


# Covers: REQ-AIP-007
def test_default_allowlist_covers_catalogue_hosts():
    from app.config import Settings
    allow = Settings().ai_allowlist
    for host in ("openrouter.ai", "api.sarvam.ai", "cloud.olakrutrim.com"):
        assert custom.host_allowed(host, allow)
    assert not custom.host_allowed("localhost", allow)
