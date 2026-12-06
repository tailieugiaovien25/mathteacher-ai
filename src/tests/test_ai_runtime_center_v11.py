from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from ai_kernel import AIOwnership, AIRuntimeManager, JSONAIRuntimeConfigStore
from ai_kernel.governance import AdminPolicyError
from ai_kernel.runtime_registry import RuntimeConfigError
from ai_platform.config import AIPlatformConfig
from ai_kernel.profiles import default_model_profiles

ROOT = Path(__file__).resolve().parents[1]


def _manager(tmp_path: Path) -> AIRuntimeManager:
    return AIRuntimeManager(
        profiles=default_model_profiles(),
        store=JSONAIRuntimeConfigStore(tmp_path / "runtime.json"),
        provider="ollama",
        base_url="http://127.0.0.1:11434",
    )


def test_runtime_bootstrap_has_active_and_allowlist(tmp_path: Path):
    manager = _manager(tmp_path)
    config = manager.config()
    assert config.active_profile_id
    assert config.active_profile_id in config.enabled_profile_ids
    assert manager.active_profile().provider == "ollama"


def test_only_admin_can_change_runtime(tmp_path: Path):
    manager = _manager(tmp_path)
    with pytest.raises(AdminPolicyError):
        manager.set_active_profile(manager.config().active_profile_id, owner=AIOwnership.USER, admin_actor="teacher")


def test_admin_can_change_active_and_persist(tmp_path: Path):
    manager = _manager(tmp_path)
    manager.set_active_profile("deepseek-r1-reasoning", owner=AIOwnership.ADMIN, admin_actor="admin-1")
    assert manager.config().active_profile_id == "deepseek-r1-reasoning"
    restored = AIRuntimeManager(
        profiles=default_model_profiles(),
        store=JSONAIRuntimeConfigStore(tmp_path / "runtime.json"),
    )
    assert restored.config().active_profile_id == "deepseek-r1-reasoning"


def test_cannot_disable_active_profile(tmp_path: Path):
    manager = _manager(tmp_path)
    active = manager.config().active_profile_id
    remaining = [pid for pid in manager.config().enabled_profile_ids if pid != active]
    with pytest.raises(AdminPolicyError):
        manager.set_enabled_profiles(remaining, owner=AIOwnership.ADMIN, admin_actor="admin-1")


def test_runtime_center_is_registered_for_admin_only():
    nav = ROOT / "portal_v2" / "ui" / "admin_navigation.py"
    text = nav.read_text(encoding="utf-8")
    assert 'ADMIN_PAGE_AI_RUNTIME_CENTER = "ai_runtime_center"' in text
    assert '"AI Runtime & Model Center"' in text
    routes = ROOT / "portal_v2" / "ui" / "workspace_navigation.py"
    assert '"ai_runtime_center": "Vận hành"' in routes.read_text(encoding="utf-8")
    shell = ROOT / "portal_v2" / "ui" / "admin_shell.py"
    shell_text = shell.read_text(encoding="utf-8")
    assert "render_admin_ai_runtime_center" in shell_text


def test_runtime_center_distinguishes_endpoint_response_from_inference_readiness():
    ui = ROOT / "portal_v2" / "ui" / "admin_ai_runtime_center_streamlit.py"
    text = ui.read_text(encoding="utf-8")
    assert 'metric("Kết nối endpoint", "CÓ PHẢN HỒI"' in text
    assert "không xác nhận quyền inference hoặc số dư quota/credit" in text


def test_provider_and_model_environment_defaults_do_not_lock_saved_config(monkeypatch):
    monkeypatch.setenv("MATH_TEACHER_AI_PROVIDER", "ollama")
    monkeypatch.setenv("MATH_TEACHER_AI_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.delenv("MATH_TEACHER_AI_RUNTIME_CONFIG_AUTHORITATIVE", raising=False)
    assert AIPlatformConfig.from_environment().runtime_config_authoritative is False


def test_explicit_runtime_authoritative_flag_is_respected(monkeypatch):
    monkeypatch.setenv("MATH_TEACHER_AI_RUNTIME_CONFIG_AUTHORITATIVE", "true")
    assert AIPlatformConfig.from_environment().runtime_config_authoritative is True


def test_default_store_path_is_independent_of_working_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("MATH_TEACHER_AI_RUNTIME_CONFIG", raising=False)
    first = JSONAIRuntimeConfigStore().path
    monkeypatch.chdir(tmp_path)
    second = JSONAIRuntimeConfigStore().path
    assert first == second
    assert first.is_absolute()


def test_v1_config_loads_as_legacy_without_rewriting_original(tmp_path):
    path = tmp_path / "runtime.json"
    legacy = {
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "active_profile_id": "qwen3-local-8b",
        "enabled_profile_ids": ["qwen3-local-8b"],
        "fallback_profile_ids": [],
        "updated_at": "legacy",
    }
    original = json.dumps(legacy)
    path.write_text(original, encoding="utf-8")
    loaded = JSONAIRuntimeConfigStore(path).load()
    assert loaded is not None
    assert loaded.schema_version == 1
    assert loaded.provider_configs["qwen_api"]["enabled"] is False
    assert path.read_text(encoding="utf-8") == original


def test_invalid_json_is_not_treated_as_missing_or_overwritten(tmp_path):
    path = tmp_path / "runtime.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(RuntimeConfigError):
        JSONAIRuntimeConfigStore(path).load()
    assert path.read_text(encoding="utf-8") == "{broken"


def test_empty_saved_allowlist_fails_closed(tmp_path):
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps({
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "active_profile_id": "qwen3-local-8b",
        "enabled_profile_ids": [],
        "fallback_profile_ids": [],
    }), encoding="utf-8")
    with pytest.raises(RuntimeConfigError):
        AIRuntimeManager(profiles=default_model_profiles(), store=JSONAIRuntimeConfigStore(path))


def test_v2_save_keeps_qwen_registered_but_disabled_and_secret_free(tmp_path):
    manager = _manager(tmp_path)
    manager.set_active_profile(manager.config().active_profile_id, owner=AIOwnership.ADMIN, admin_actor="admin-1")
    raw = json.loads((tmp_path / "runtime.json").read_text(encoding="utf-8"))
    assert raw["schema_version"] == 2
    assert raw["provider_configs"]["qwen_api"]["registered"] is True
    assert raw["provider_configs"]["qwen_api"]["configured"] is False
    assert raw["provider_configs"]["qwen_api"]["enabled"] is False
    assert "api_key" not in json.dumps(raw).casefold()
