"""check_credentials: camelCase keys, more key words, and known credential values
(audit 2026-12-02, P1). Secret-looking values are built at run time and are not real."""
from __future__ import annotations

import json

import pytest

from rb_node.harness import HarnessError, check_credentials

BAD_KEYS = ["authToken", "accessToken", "clientSecret", "dbPassword", "passwd", "bearer",
            "GITHUB_PAT", "ANTHROPIC_AUTH_TOKEN", "apiKey", "api_key", "secret_key_base",
            "authorization", "Authorization"]
GOOD_KEYS = ["path", "pattern", "patch", "max_tokens", "model", "pwd", "description"]

BAD_VALUES = [
    "sk-ant-" + "a" * 20,
    "ghp_" + "A" * 36,
    "AKIA" + "A" * 16,
    "AIza" + "A" * 35,
    "xoxb-" + "1" * 12,
    "Bearer " + "a" * 24,
    "-----BEGIN RSA " + "PRIVATE KEY-----",
]


def _json(key, value="x"):
    return json.dumps({"outer": {key: value}}).encode()


@pytest.mark.parametrize("key", BAD_KEYS)
def test_populated_credential_key_refused(key):
    with pytest.raises(HarnessError) as e:
        check_credentials("settings.json", _json(key))
    assert e.value.code == "credential_key"


@pytest.mark.parametrize("key", GOOD_KEYS)
def test_ordinary_key_passes(key):
    check_credentials("settings.json", _json(key))


@pytest.mark.parametrize("value", ["", None, [], {}])
def test_empty_credential_value_passes(value):
    check_credentials("settings.json", _json("authToken", value))


@pytest.mark.parametrize("value", BAD_VALUES)
def test_known_value_refused_in_any_file(value):
    cases = [("hooks/run.sh", ("curl -H 'x: " + value + "'\n").encode()),
             ("commands/x.md", ("note " + value + "\n").encode()),
             ("settings.json", _json("note", value))]  # innocent key name, secret value
    for name, data in cases:
        with pytest.raises(HarnessError) as e:
            check_credentials(name, data)
        assert e.value.code == "credential_value"
        assert value not in str(e.value)  # the value is never echoed


def test_ordinary_prose_passes():
    check_credentials("commands/x.md", b"Use the bearer of the message; a token is a word here.\n")
