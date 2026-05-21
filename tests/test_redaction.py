import pytest

from e2e_agent.exceptions import RedactionError
from e2e_agent.policies import RedactionPolicy, Redactor


def test_default_policy_redacts_default_headers() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {
        "headers": {
            "Authorization": "Bearer abc",
            "Cookie": "session=xyz",
            "x-api-key": "k1",
            "Accept": "application/json",
        }
    }
    out = r.redact(payload)
    assert out["headers"]["Authorization"] == "[REDACTED]"
    assert out["headers"]["Cookie"] == "[REDACTED]"
    assert out["headers"]["x-api-key"] == "[REDACTED]"
    assert out["headers"]["Accept"] == "application/json"


def test_form_fill_redaction() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"kind": "browser.fill", "field": "password", "value": "hunter2"}
    out = r.redact(payload)
    assert out["value"] == "[REDACTED]"


def test_form_fill_redaction_off_when_disabled() -> None:
    policy = RedactionPolicy(redact_form_fills=False)
    r = Redactor(policy)
    payload = {"kind": "browser.fill", "field": "search", "value": "hello"}
    out = r.redact(payload)
    assert out["value"] == "hello"


def test_env_var_redaction() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"env": {"E2E_USER_PASSWORD": "secret", "PATH": "/usr/bin"}}
    out = r.redact(payload)
    assert out["env"]["E2E_USER_PASSWORD"] == "[REDACTED]"
    assert out["env"]["PATH"] == "/usr/bin"


def test_extra_pattern_applied_to_strings() -> None:
    policy = RedactionPolicy(extra_patterns=[r"sk-[A-Za-z0-9]{8,}"])
    r = Redactor(policy)
    out = r.redact({"note": "api key is sk-abcdef12345"})
    assert out["note"] == "api key is [REDACTED]"


def test_malformed_pattern_rejected_at_init() -> None:
    with pytest.raises(RedactionError):
        Redactor(RedactionPolicy(extra_patterns=["(unclosed"]))


def test_input_dict_not_mutated() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"headers": {"Authorization": "Bearer abc"}}
    _ = r.redact(payload)
    assert payload["headers"]["Authorization"] == "Bearer abc"
