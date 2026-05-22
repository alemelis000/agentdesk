from app.features.guardrails import GuardrailsEngine


def test_blocks_destructive_command(tmp_path):
    result = GuardrailsEngine(tmp_path).check("rm -rf /")

    assert result.blocked is True
    assert result.policy_source == "builtin"


def test_allows_safe_command(tmp_path):
    result = GuardrailsEngine(tmp_path).check("npm test")

    assert result.blocked is False


def test_blocks_protected_file_access(tmp_path):
    reason = GuardrailsEngine(tmp_path).check_file_access("/workspace/.env", write=True)

    assert reason is not None
    assert "protected file" in reason
