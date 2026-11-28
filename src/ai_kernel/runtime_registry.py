from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from ai_platform.providers.ollama import OllamaProvider

from .contracts import AIOwnership
from .governance import AdminPolicyError, AIKernelGovernance
from .profiles import ModelProfile, default_model_profiles


class RuntimeConfigError(RuntimeError):
    """Raised when persisted ADMIN runtime configuration is invalid or unsafe."""


@dataclass(frozen=True)
class AIRuntimeConfig:
    """ADMIN-owned runtime configuration; secrets are held outside this object."""

    provider: str
    base_url: str
    active_profile_id: str
    enabled_profile_ids: tuple[str, ...]
    fallback_profile_ids: tuple[str, ...] = ()
    updated_at: str = ""
    provider_configs: dict[str, dict[str, object]] = field(default_factory=dict)
    schema_version: int = 2


@dataclass(frozen=True)
class AIRuntimeStatus:
    provider: str
    base_url: str
    reachable: bool
    active_profile_id: str
    active_model: str
    active_model_installed: bool
    local_models: tuple[str, ...] = ()
    message: str = ""


class JSONAIRuntimeConfigStore:
    """Stable-path, fail-closed persistence for ADMIN runtime configuration."""

    SCHEMA_VERSION = 2
    _SAFE_PROVIDER_FIELDS = {"registered", "configured", "enabled", "base_url", "model", "timeout_seconds"}
    _SECRET_FIELD_PARTS = ("api_key", "token", "secret", "password", "credential", "private_key")

    @staticmethod
    def _repository_root() -> Path:
        # runtime_registry.py -> src/ai_kernel -> src -> repository root
        return Path(__file__).resolve().parents[2]

    @classmethod
    def resolve_path(cls, path: str | os.PathLike[str] | None = None) -> Path:
        configured = path if path is not None else os.getenv("MATH_TEACHER_AI_RUNTIME_CONFIG", "")
        if configured:
            candidate = Path(configured).expanduser()
            if not candidate.is_absolute():
                candidate = cls._repository_root() / candidate
        else:
            candidate = cls._repository_root() / ".mathteacher_ai" / "runtime_config.json"
        return candidate.resolve()

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = self.resolve_path(path)

    @classmethod
    def _assert_no_secrets(cls, value: object, path: str = "provider_configs") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                normalized = str(key).casefold().replace("-", "_")
                if any(part in normalized for part in cls._SECRET_FIELD_PARTS):
                    raise RuntimeConfigError(f"Secret-like field is not allowed in runtime JSON: {path}.{key}")
                cls._assert_no_secrets(child, f"{path}.{key}")
        elif isinstance(value, (list, tuple)):
            for index, child in enumerate(value):
                cls._assert_no_secrets(child, f"{path}[{index}]")

    @classmethod
    def _normalize_provider_configs(cls, raw_configs: object, *, provider: str, base_url: str) -> dict[str, dict[str, object]]:
        if raw_configs is None:
            configs: dict[str, dict[str, object]] = {}
        elif isinstance(raw_configs, dict):
            configs = {}
            for provider_id, raw_config in raw_configs.items():
                if not isinstance(raw_config, dict):
                    raise RuntimeConfigError(f"Provider config must be an object: {provider_id}")
                unknown = set(raw_config) - cls._SAFE_PROVIDER_FIELDS
                if unknown:
                    raise RuntimeConfigError(f"Unsupported provider config fields for {provider_id}: {', '.join(sorted(map(str, unknown)))}")
                configs[str(provider_id)] = dict(raw_config)
        else:
            raise RuntimeConfigError("provider_configs must be a JSON object")

        if not configs:
            configs[str(provider or "ollama")] = {
                "registered": True,
                "configured": bool(base_url),
                "enabled": True,
                "base_url": str(base_url or ""),
            }
        configs.setdefault("qwen_api", {
            "registered": True,
            "configured": False,
            "enabled": False,
            "base_url": "",
            "model": "",
        })
        cls._assert_no_secrets(configs)
        return configs

    def load(self) -> AIRuntimeConfig | None:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeConfigError(f"Cannot safely read runtime config at {self.path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise RuntimeConfigError("Runtime config root must be a JSON object")

        try:
            version = int(raw.get("schema_version", 1))
            if version not in (1, self.SCHEMA_VERSION):
                raise RuntimeConfigError(f"Unsupported runtime config schema_version: {version}")
            provider = str(raw.get("provider") or "ollama")
            base_url = str(raw.get("base_url") or "http://127.0.0.1:11434")
            enabled_raw = raw.get("enabled_profile_ids")
            fallback_raw = raw.get("fallback_profile_ids", ())
            if not isinstance(enabled_raw, (list, tuple)) or not all(isinstance(item, str) for item in enabled_raw):
                raise RuntimeConfigError("enabled_profile_ids must be an array of strings")
            if not isinstance(fallback_raw, (list, tuple)) or not all(isinstance(item, str) for item in fallback_raw):
                raise RuntimeConfigError("fallback_profile_ids must be an array of strings")
            provider_configs = self._normalize_provider_configs(
                raw.get("provider_configs"), provider=provider, base_url=base_url
            )
            return AIRuntimeConfig(
                provider=provider,
                base_url=base_url,
                active_profile_id=str(raw.get("active_profile_id") or ""),
                enabled_profile_ids=tuple(enabled_raw),
                fallback_profile_ids=tuple(fallback_raw),
                updated_at=str(raw.get("updated_at") or ""),
                provider_configs=provider_configs,
                schema_version=version,
            )
        except (AttributeError, TypeError, ValueError) as exc:
            if isinstance(exc, RuntimeConfigError):
                raise
            raise RuntimeConfigError(f"Invalid runtime config structure: {exc}") from exc

    def save(self, config: AIRuntimeConfig) -> None:
        if self.path.exists():
            try:
                existing_raw = json.loads(self.path.read_text(encoding="utf-8"))
                existing_version = int(existing_raw.get("schema_version", 1)) if isinstance(existing_raw, dict) else 1
            except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
                raise RuntimeConfigError("Existing runtime config cannot be safely replaced; preserve it and investigate first.") from exc
            if existing_version < self.SCHEMA_VERSION:
                raise RuntimeConfigError("Legacy V1 config is read-only. Explicit migration approval and a separate data backup are required before replacement.")
        payload = asdict(config)
        payload["schema_version"] = self.SCHEMA_VERSION
        payload["provider_configs"] = self._normalize_provider_configs(
            payload.get("provider_configs"),
            provider=config.provider,
            base_url=config.base_url,
        )
        self._assert_no_secrets(payload)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="runtime-config-", suffix=".json", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)


class AIRuntimeManager:
    """ADMIN gate for local AI runtime selection and allow-listing.

    It can inspect a runtime and change only the ADMIN-owned configuration layer.
    It never pulls/deletes models and never mutates the AI Kernel or governance.
    """

    def __init__(
        self,
        *,
        profiles: Iterable[ModelProfile] | None = None,
        governance: AIKernelGovernance | None = None,
        store: JSONAIRuntimeConfigStore | None = None,
        provider: str = "ollama",
        base_url: str = "http://127.0.0.1:11434",
        api_key: str = "",
        selected_profile_id: str = "",
        runtime_config_authoritative: bool = False,
    ) -> None:
        self.profiles = tuple(profiles or default_model_profiles())
        self._by_id = {item.profile_id: item for item in self.profiles}
        self.governance = governance or AIKernelGovernance()
        self.store = store or JSONAIRuntimeConfigStore()
        self._api_key = str(api_key or "")
        self._bootstrap(
            provider=provider,
            base_url=base_url,
            selected_profile_id=selected_profile_id,
            runtime_config_authoritative=runtime_config_authoritative,
        )

    def _bootstrap(
        self,
        *,
        provider: str,
        base_url: str,
        selected_profile_id: str,
        runtime_config_authoritative: bool,
    ) -> None:
        current = None if runtime_config_authoritative else self.store.load()
        if current is not None:
            self._config = self._sanitize(current)
            return
        enabled = tuple(item.profile_id for item in self.profiles if item.admin_enabled)
        candidate = self._profile_for_provider_model(provider=provider, model="")
        active = selected_profile_id if selected_profile_id in enabled else (candidate.profile_id if candidate else (enabled[0] if enabled else ""))
        self._config = AIRuntimeConfig(
            provider=str(provider or "ollama"),
            base_url=str(base_url or "http://127.0.0.1:11434").rstrip("/"),
            active_profile_id=active,
            enabled_profile_ids=enabled,
            fallback_profile_ids=tuple(item for item in enabled if item != active),
            updated_at=datetime.now(timezone.utc).isoformat(),
            provider_configs=JSONAIRuntimeConfigStore._normalize_provider_configs(
                None, provider=str(provider or "ollama"), base_url=str(base_url or "http://127.0.0.1:11434").rstrip("/")
            ),
            schema_version=2,
        )

    def _sanitize(self, config: AIRuntimeConfig) -> AIRuntimeConfig:
        enabled = tuple(dict.fromkeys(config.enabled_profile_ids))
        if not enabled:
            raise RuntimeConfigError("Saved allow-list is empty; refusing to expand it automatically.")
        invalid_enabled = [pid for pid in enabled if pid not in self._by_id or not self._by_id[pid].admin_enabled]
        if invalid_enabled:
            raise RuntimeConfigError(f"Saved allow-list contains unknown or disabled profiles: {', '.join(invalid_enabled)}")
        active = config.active_profile_id
        if active not in enabled:
            raise RuntimeConfigError("Saved active profile is not present in the saved allow-list.")
        fallback = tuple(dict.fromkeys(config.fallback_profile_ids))
        invalid_fallback = [pid for pid in fallback if pid not in enabled or pid == active]
        if invalid_fallback:
            raise RuntimeConfigError(f"Saved fallback list is invalid: {', '.join(invalid_fallback)}")
        active_profile = self._by_id[active]
        if str(config.provider).casefold() != active_profile.provider.casefold():
            raise RuntimeConfigError("Saved provider does not match the saved active profile provider.")
        provider_configs = JSONAIRuntimeConfigStore._normalize_provider_configs(
            config.provider_configs, provider=config.provider, base_url=config.base_url
        )
        provider_entry = provider_configs.get(config.provider, {})
        provider_base_url = str(provider_entry.get("base_url") or config.base_url or "").rstrip("/")
        return AIRuntimeConfig(
            provider=config.provider,
            base_url=provider_base_url,
            active_profile_id=active,
            enabled_profile_ids=enabled,
            fallback_profile_ids=fallback,
            updated_at=config.updated_at,
            provider_configs=provider_configs,
            schema_version=config.schema_version,
        )

    def _profile_for_provider_model(self, *, provider: str, model: str) -> ModelProfile | None:
        provider_norm = str(provider or "").strip().casefold()
        model_norm = str(model or "").strip()
        for profile in self.profiles:
            if not profile.admin_enabled or profile.provider.casefold() != provider_norm:
                continue
            if model_norm and profile.model != model_norm:
                continue
            return profile
        return None

    def _require_admin(self, owner: AIOwnership) -> None:
        self.governance.authorize_configuration(owner)

    def config(self) -> AIRuntimeConfig:
        return self._config

    def resolve_profile(self, profile_id: str) -> ModelProfile:
        normalized = str(profile_id or "").strip()
        try:
            profile = self._by_id[normalized]
        except KeyError as exc:
            raise AdminPolicyError(f"Không tìm thấy model profile: {normalized}") from exc
        if not profile.admin_enabled:
            raise AdminPolicyError(f"Model profile chưa được ADMIN bật: {normalized}")
        return profile

    def active_profile(self) -> ModelProfile:
        return self.resolve_profile(self._config.active_profile_id)

    def enabled_profiles(self) -> tuple[ModelProfile, ...]:
        return tuple(self._by_id[pid] for pid in self._config.enabled_profile_ids if pid in self._by_id and self._by_id[pid].admin_enabled)

    def fallback_profiles(self) -> tuple[ModelProfile, ...]:
        return tuple(self._by_id[pid] for pid in self._config.fallback_profile_ids if pid in self._by_id)

    def set_active_profile(self, profile_id: str, *, owner: AIOwnership, admin_actor: str) -> AIRuntimeConfig:
        self._require_admin(owner)
        if not str(admin_actor).strip():
            raise AdminPolicyError("ADMIN actor là bắt buộc.")
        profile_id = str(profile_id).strip()
        profile = self._by_id.get(profile_id)
        if profile is None or not profile.admin_enabled:
            raise AdminPolicyError(f"Model profile chưa được ADMIN bật: {profile_id}")
        enabled = list(self._config.enabled_profile_ids)
        if profile_id not in enabled:
            enabled.append(profile_id)
        fallback = tuple(pid for pid in self._config.fallback_profile_ids if pid != profile_id and pid in enabled)
        provider_config = self._config.provider_configs.get(profile.provider, {})
        next_base_url = str(provider_config.get("base_url") or (self._config.base_url if profile.provider == self._config.provider else "")).rstrip("/")
        self._config = AIRuntimeConfig(
            provider=profile.provider,
            base_url=next_base_url,
            active_profile_id=profile_id,
            enabled_profile_ids=tuple(enabled),
            fallback_profile_ids=fallback,
            updated_at=datetime.now(timezone.utc).isoformat(),
            provider_configs=self._config.provider_configs,
            schema_version=2,
        )
        self.store.save(self._config)
        return self._config

    def set_enabled_profiles(self, profile_ids: Iterable[str], *, owner: AIOwnership, admin_actor: str) -> AIRuntimeConfig:
        self._require_admin(owner)
        if not str(admin_actor).strip():
            raise AdminPolicyError("ADMIN actor là bắt buộc.")
        normalized = tuple(dict.fromkeys(str(pid).strip() for pid in profile_ids if str(pid).strip()))
        if not normalized:
            raise AdminPolicyError("Phải còn ít nhất một model profile được bật.")
        unknown = [pid for pid in normalized if pid not in self._by_id or not self._by_id[pid].admin_enabled]
        if unknown:
            raise AdminPolicyError(f"Profile không hợp lệ: {', '.join(unknown)}")
        if self._config.active_profile_id not in normalized:
            raise AdminPolicyError("Không thể tắt profile đang hoạt động; hãy chọn active profile trước.")
        fallback = tuple(pid for pid in self._config.fallback_profile_ids if pid in normalized and pid != self._config.active_profile_id)
        self._config = AIRuntimeConfig(
            provider=self._config.provider,
            base_url=self._config.base_url,
            active_profile_id=self._config.active_profile_id,
            enabled_profile_ids=normalized,
            fallback_profile_ids=fallback,
            updated_at=datetime.now(timezone.utc).isoformat(),
            provider_configs=self._config.provider_configs,
            schema_version=2,
        )
        self.store.save(self._config)
        return self._config

    def set_fallback_profiles(self, profile_ids: Iterable[str], *, owner: AIOwnership, admin_actor: str) -> AIRuntimeConfig:
        self._require_admin(owner)
        if not str(admin_actor).strip():
            raise AdminPolicyError("ADMIN actor là bắt buộc.")
        normalized = tuple(dict.fromkeys(str(pid).strip() for pid in profile_ids if str(pid).strip()))
        invalid = [pid for pid in normalized if pid not in self._config.enabled_profile_ids or pid == self._config.active_profile_id]
        if invalid:
            raise AdminPolicyError("Fallback phải là profile đang bật và khác active profile.")
        self._config = AIRuntimeConfig(
            provider=self._config.provider,
            base_url=self._config.base_url,
            active_profile_id=self._config.active_profile_id,
            enabled_profile_ids=self._config.enabled_profile_ids,
            fallback_profile_ids=normalized,
            updated_at=datetime.now(timezone.utc).isoformat(),
            provider_configs=self._config.provider_configs,
            schema_version=2,
        )
        self.store.save(self._config)
        return self._config

    def inspect_runtime(self) -> AIRuntimeStatus:
        active = self.active_profile()
        if active.provider != "ollama":
            return AIRuntimeStatus(
                provider=active.provider,
                base_url=self._config.base_url,
                reachable=False,
                active_profile_id=active.profile_id,
                active_model=active.model,
                active_model_installed=False,
                message="Provider hiện tại chưa có runtime inspector local.",
            )
        provider = OllamaProvider(
            base_url=self._config.base_url,
            model=active.model,
            api_key=self._api_key,
        )
        reachable = provider.health()
        if not reachable:
            return AIRuntimeStatus(
                provider="ollama",
                base_url=self._config.base_url,
                reachable=False,
                active_profile_id=active.profile_id,
                active_model=active.model,
                active_model_installed=False,
                message="Không kết nối được Ollama endpoint.",
            )
        try:
            local_models = provider.list_models()
        except Exception as exc:
            return AIRuntimeStatus(
                provider="ollama",
                base_url=self._config.base_url,
                reachable=True,
                active_profile_id=active.profile_id,
                active_model=active.model,
                active_model_installed=False,
                message=f"Ollama có phản hồi nhưng không đọc được danh sách model: {exc}",
            )
        installed = active.model in local_models
        return AIRuntimeStatus(
            provider="ollama",
            base_url=self._config.base_url,
            reachable=True,
            active_profile_id=active.profile_id,
            active_model=active.model,
            active_model_installed=installed,
            local_models=local_models,
            message="Model active có trong danh sách endpoint." if installed else "Model active không có trong danh sách endpoint.",
        )
