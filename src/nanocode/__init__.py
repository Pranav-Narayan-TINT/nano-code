"""NanoCode: an original, AI-friendly programming language.

Powerful underneath. Simple on the surface.
"""

from .ai import (
    AIContextBuilder,
    AIProvider,
    AIResponse,
    BaseRuntimeHook,
    NullAIProvider,
    PluginRegistry,
    ProgramContext,
    RuntimeHook,
    TracingHook,
)
from .ast_nodes import Program, ast_to_dict
from .errors import (
    Diagnostic,
    NanoError,
    NanoExit,
    NanoImportError,
    NanoInteropError,
    NanoLexError,
    NanoParseError,
    NanoRuntimeError,
    NanoSemanticError,
    SourceSpan,
)
from .interop import InteropPolicy
from .lexer import Lexer, tokenize
from .parser import Parser, parse
from .pipeline import CompileResult, NanoEngine
from .semantic import AnalysisResult, SemanticAnalyzer

__version__ = "0.1.0"

__all__ = [
    "AIContextBuilder",
    "AIProvider",
    "AIResponse",
    "AnalysisResult",
    "BaseRuntimeHook",
    "CompileResult",
    "Diagnostic",
    "InteropPolicy",
    "Lexer",
    "NanoEngine",
    "NanoError",
    "NanoExit",
    "NanoImportError",
    "NanoInteropError",
    "NanoLexError",
    "NanoParseError",
    "NanoRuntimeError",
    "NanoSemanticError",
    "NullAIProvider",
    "Parser",
    "PluginRegistry",
    "Program",
    "ProgramContext",
    "RuntimeHook",
    "SemanticAnalyzer",
    "SourceSpan",
    "TracingHook",
    "__version__",
    "ast_to_dict",
    "parse",
    "tokenize",
]
