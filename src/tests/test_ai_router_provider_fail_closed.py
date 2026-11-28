from __future__ import annotations

import pytest

from ai_kernel.profiles import ModelCapability, ModelProfile
from ai_kernel.contracts import AIKernelRequest
from ai_kernel.router import AIRouter


class _StubProvider:
    def __init__(self, provider_id: str, model: str) -> None:
        self.provider_id = provider_id
        self.model = model


def _profile(provider: str, model: str = "sample-model") -> ModelProfile:
    return ModelProfile(
        profile_id=f"{provider}-test-profile",
        provider=provider,
        model=model,
        capabilities=frozenset({ModelCapability.GENERAL}),
    )


def test_mismatched_provider_fails_closed_instead_of_reusing_current_provider():
    current = _StubProvider("ollama", "qwen3:8b")
    router = AIRouter(provider=current)

    with pytest.raises(RuntimeError, match="refusing to reuse current provider 'ollama'"):
        router._provider_for(_profile("qwen_api"))


def test_explicit_provider_factory_is_used_for_requested_provider():
    current = _StubProvider("ollama", "qwen3:8b")
    expected = object()
    seen = []

    def factory(profile: ModelProfile):
        seen.append(profile)
        return expected

    router = AIRouter(provider=current, provider_factory=factory)
    requested = _profile("qwen_api")

    assert router._provider_for(requested) is expected
    assert seen == [requested]


def test_matching_ollama_provider_and_model_are_reused():
    current = _StubProvider("ollama", "qwen3:8b")
    router = AIRouter(provider=current)

    assert router._provider_for(_profile("ollama", "qwen3:8b")) is current


def test_capability_routing_selects_an_enabled_profile_that_satisfies_request():
    general = ModelProfile(
        profile_id="general",
        provider="ollama",
        model="qwen3:0.6b",
        capabilities=frozenset({ModelCapability.GENERAL}),
    )
    coding = ModelProfile(
        profile_id="coding",
        provider="ollama",
        model="qwen3:8b",
        capabilities=frozenset({ModelCapability.GENERAL, ModelCapability.CODING}),
    )
    router = AIRouter(provider=None, profiles=(general, coding))

    decision = router.choose(AIKernelRequest(
        task_id="agent-coding",
        prompt="Review the agent runtime",
        requested_capabilities=(ModelCapability.CODING.value,),
    ))

    assert decision.profile.profile_id == "coding"


def test_capability_routing_fails_when_no_enabled_profile_fully_matches():
    partial = ModelProfile(
        profile_id="partial",
        provider="ollama",
        model="qwen3:0.6b",
        capabilities=frozenset({ModelCapability.GENERAL, ModelCapability.CODING}),
    )
    router = AIRouter(provider=None, profiles=(partial,))

    with pytest.raises(RuntimeError, match="profile AI"):
        router.choose(AIKernelRequest(
            task_id="agent-coding-reasoning",
            prompt="Reason about the agent runtime",
            requested_capabilities=(ModelCapability.CODING.value, ModelCapability.REASONING.value),
        ))
