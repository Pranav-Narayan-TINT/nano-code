"""Extensible AI integration layer for NanoCode."""

from .context import NANOCODE_LANGUAGE_SPEC, AIContextBuilder, ProgramContext
from .interfaces import (
    AIProvider,
    AIResponse,
    BaseRuntimeHook,
    NullAIProvider,
    PluginRegistry,
    RuntimeHook,
    TracingHook,
    diagnostics_to_list,
)

__all__ = [
    "AIContextBuilder",
    "AIProvider",
    "AIResponse",
    "BaseRuntimeHook",
    "NANOCODE_LANGUAGE_SPEC",
    "NullAIProvider",
    "PluginRegistry",
    "ProgramContext",
    "RuntimeHook",
    "TracingHook",
    "diagnostics_to_list",
]
