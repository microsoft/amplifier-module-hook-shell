"""New decisions and legacy event compatibility at the skill-hook boundary."""

import copy
import logging

import pytest

from amplifier_module_hook_shell.bridge import ShellHookBridge


def payload():
    return {"skill_name": "probe", "skill_directory": "/tmp/skill",
            "hooks": {"PostToolUse": [{"matcher": ".*", "hooks": [
                {"type": "command", "command": "./check.sh"},
                {"type": "prompt", "prompt": "Check $ARGUMENTS"},
            ]}]}}


@pytest.mark.asyncio
async def test_legacy_fallback_warns_once(tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)
    bridge = ShellHookBridge({})
    with caplog.at_level(logging.WARNING):
        await bridge.on_skill_loaded("skill:loaded", payload())
        await bridge.on_skill_loaded("skill:loaded", payload())
    warnings = [record for record in caplog.records if "legacy producer" in record.message]
    assert len(warnings) == 1
    assert "probe" not in warnings[0].message
    assert "check.sh" not in warnings[0].message
    assert "$ARGUMENTS" not in warnings[0].message
    assert bridge.skill_scoped_hooks


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", [False, None, 0, 1, "true", "allow", {}, []])
async def test_explicit_non_true_clears_old_active_hooks(tmp_path, monkeypatch, decision):
    monkeypatch.chdir(tmp_path)
    bridge = ShellHookBridge({})
    await bridge.on_skill_loaded("skill:loaded", payload())  # Legacy producer.
    assert bridge.skill_matcher_groups
    data = payload()
    data["hooks_authorized"] = decision
    result = await bridge.on_skill_loaded("skill:loaded", data)
    assert result.action == "continue"
    assert not bridge.skill_matcher_groups and not bridge.skill_scoped_hooks


@pytest.mark.asyncio
@pytest.mark.parametrize("modern", [False, True])
async def test_legacy_missing_or_modern_true_registers_detached_config(
    tmp_path, monkeypatch, modern
):
    monkeypatch.chdir(tmp_path)
    bridge = ShellHookBridge({})
    data = payload()
    if modern:
        data["hooks_authorized"] = True
    original = copy.deepcopy(data)
    await bridge.on_skill_loaded("skill:loaded", data)
    assert data == original
    stored = bridge.skill_scoped_hooks["probe"]
    assert stored["PostToolUse"][0]["hooks"][0]["command"] == "/tmp/skill/check.sh"
    data["hooks"]["PostToolUse"][0]["hooks"][0]["command"] = "MUTATED"
    assert stored["PostToolUse"][0]["hooks"][0]["command"] == "/tmp/skill/check.sh"
    # An explicit hook-free replacement also removes the previous registration.
    await bridge.on_skill_loaded("skill:loaded", {"skill_name": "probe", "hooks": None})
    assert not bridge.skill_scoped_hooks and not bridge.skill_matcher_groups
