"""Safe, policy-controlled Python interoperability layer for NanoCode."""

from __future__ import annotations

import importlib
import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

from .errors import NanoInteropError, SourceSpan
from .values import NanoBuiltin, NanoFunction, NanoRange

DEFAULT_SAFE_MODULES: frozenset[str] = frozenset({
    "math",
    "random",
    "json",
    "statistics",
    "datetime",
    "re",
    "string",
    "collections",
    "itertools",
})

BLOCKED_MODULES: frozenset[str] = frozenset({
    "os",
    "sys",
    "subprocess",
    "socket",
    "shutil",
    "ctypes",
    "importlib",
    "builtins",
    "signal",
    "pathlib",
    "pickle",
    "marshal",
    "io",
    "tempfile",
    "urllib",
    "http",
    "ssl",
})


@dataclass(slots=True)
class InteropPolicy:
    """Security policy governing what Python modules and attributes NanoCode may access."""

    allowed_modules: set[str] = field(default_factory=lambda: set(DEFAULT_SAFE_MODULES))
    allow_unsafe: bool = False
    max_call_depth_conversion: int = 64

    def is_module_allowed(self, module_name: str) -> bool:
        """Return True if *module_name* is permitted by this policy."""
        root = module_name.split(".")[0]
        if self.allow_unsafe:
            return True
        if root in BLOCKED_MODULES:
            return False
        return module_name in self.allowed_modules or root in self.allowed_modules

    def allow_module(self, module_name: str) -> None:
        """Explicitly allow an additional Python module."""
        self.allowed_modules.add(module_name)

    def disallow_module(self, module_name: str) -> None:
        """Remove a Python module from the allowlist."""
        self.allowed_modules.discard(module_name)


def _check_safe_attr(attr: str, span: SourceSpan | None) -> None:
    if attr.startswith("_"):
        raise NanoInteropError(
            f"Access to private/dunder Python attribute '{attr}' is blocked for safety",
            span,
            code="E502",
            hint="Only public attributes (not starting with '_') are accessible from NanoCode.",
        )


class PyObjectProxy:
    """Safe wrapper around a Python object exposed inside NanoCode."""

    def __init__(self, obj: Any, bridge: PythonBridge, name: str | None = None) -> None:
        self._obj = obj
        self._bridge = bridge
        self._name = name or type(obj).__name__

    @property
    def raw(self) -> Any:
        return self._obj

    def get_attr(self, attr: str, span: SourceSpan | None = None) -> Any:
        _check_safe_attr(attr, span)
        if not hasattr(self._obj, attr):
            raise NanoInteropError(
                f"Python object '{self._name}' has no attribute '{attr}'",
                span,
                code="E503",
            )
        value = getattr(self._obj, attr)
        if callable(value):
            return PyCallableProxy(value, self._bridge, name=f"{self._name}.{attr}")
        return self._bridge.to_nano(value)

    def __repr__(self) -> str:
        return f"<py.object {self._name}>"


class PyModuleProxy(PyObjectProxy):
    """Safe wrapper around an allowlisted Python module."""

    def __init__(self, module: Any, module_name: str, bridge: PythonBridge) -> None:
        super().__init__(module, bridge, name=module_name)
        self.module_name = module_name

    def __repr__(self) -> str:
        return f"<py.module {self.module_name}>"


class PyCallableProxy:
    """Safe wrapper around a Python callable invoked from NanoCode."""

    def __init__(self, func: Callable[..., Any], bridge: PythonBridge, name: str | None = None) -> None:
        self._func = func
        self._bridge = bridge
        self.name = name or getattr(func, "__name__", "<py.fn>")

    def call(self, args: list[Any], *, span: SourceSpan | None = None) -> Any:
        py_args = [self._bridge.to_python(arg) for arg in args]
        try:
            result = self._func(*py_args)
        except NanoInteropError:
            raise
        except Exception as exc:  # noqa: BLE001 — surface clean NanoInteropError
            raise NanoInteropError(
                f"Python call '{self.name}' raised {type(exc).__name__}: {exc}",
                span,
                code="E504",
            ) from exc
        return self._bridge.to_nano(result)

    def __repr__(self) -> str:
        return f"<py.fn {self.name}>"


class PythonBridge:
    """Converts values and mediates sandboxed Python imports/calls."""

    def __init__(
        self,
        policy: InteropPolicy | None = None,
        *,
        nano_caller: Callable[[Any, list[Any], SourceSpan | None], Any] | None = None,
    ) -> None:
        self.policy = policy or InteropPolicy()
        self._nano_caller = nano_caller
        self._module_cache: dict[str, PyModuleProxy] = {}

    def set_nano_caller(self, caller: Callable[[Any, list[Any], SourceSpan | None], Any]) -> None:
        """Attach the interpreter callback runner so NanoCode functions can be Python callbacks."""
        self._nano_caller = caller

    def import_module(self, module_name: str, *, span: SourceSpan | None = None) -> PyModuleProxy:
        """Safely import a Python module according to :class:`InteropPolicy`."""
        if not self.policy.is_module_allowed(module_name):
            allowed = ", ".join(sorted(self.policy.allowed_modules))
            raise NanoInteropError(
                f"Python module '{module_name}' is not allowed by the current interop policy",
                span,
                code="E501",
                hint=f"Allowed modules: {allowed}. Use '--allow-py {module_name}' or engine.allow_module('{module_name}') to permit it explicitly.",
            )
        if module_name in self._module_cache:
            return self._module_cache[module_name]
        try:
            mod = importlib.import_module(module_name)
        except ImportError as exc:
            raise NanoInteropError(
                f"Could not import Python module '{module_name}': {exc}",
                span,
                code="E505",
            ) from exc
        proxy = PyModuleProxy(mod, module_name, self)
        self._module_cache[module_name] = proxy
        return proxy

    def wrap_host_function(self, name: str, func: Callable[..., Any], *, doc: str = "") -> NanoBuiltin:
        """Wrap a host Python function as a safe NanoCode built-in callable."""
        summary = doc or (inspect.getdoc(func) or "").splitlines()[0] if (doc or inspect.getdoc(func)) else ""

        def _wrapper(*args: Any) -> Any:
            py_args = [self.to_python(a) for a in args]
            try:
                return self.to_nano(func(*py_args))
            except Exception as exc:  # noqa: BLE001
                raise NanoInteropError(
                    f"Host function '{name}' raised {type(exc).__name__}: {exc}",
                    code="E504",
                ) from exc

        return NanoBuiltin(name=name, func=_wrapper, doc=summary)

    def to_nano(self, value: Any, *, _depth: int = 0) -> Any:
        """Convert a Python value into a NanoCode runtime value."""
        if _depth > self.policy.max_call_depth_conversion:
            raise NanoInteropError("Maximum value conversion depth exceeded", code="E506")
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, (NanoFunction, NanoBuiltin, NanoRange, PyObjectProxy, PyCallableProxy)):
            return value
        if isinstance(value, (list, tuple)):
            return [self.to_nano(v, _depth=_depth + 1) for v in value]
        if isinstance(value, set):
            return [self.to_nano(v, _depth=_depth + 1) for v in sorted(value, key=str)]
        if isinstance(value, dict):
            return {
                self.to_nano(k, _depth=_depth + 1): self.to_nano(v, _depth=_depth + 1)
                for k, v in value.items()
            }
        if isinstance(value, range):
            return NanoRange(value.start, value.stop, value.step)
        if inspect.ismodule(value):
            return PyModuleProxy(value, value.__name__, self)
        if callable(value):
            return PyCallableProxy(value, self)
        return PyObjectProxy(value, self)

    def to_python(self, value: Any, *, _depth: int = 0) -> Any:
        """Convert a NanoCode runtime value into a native Python value."""
        if _depth > self.policy.max_call_depth_conversion:
            raise NanoInteropError("Maximum value conversion depth exceeded", code="E506")
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, PyObjectProxy):
            return value.raw
        if isinstance(value, PyCallableProxy):
            return value._func
        if isinstance(value, list):
            return [self.to_python(v, _depth=_depth + 1) for v in value]
        if isinstance(value, dict):
            return {
                self.to_python(k, _depth=_depth + 1): self.to_python(v, _depth=_depth + 1)
                for k, v in value.items()
            }
        if isinstance(value, NanoRange):
            return range(value.start, value.end, value.step)
        if isinstance(value, NanoFunction) and self._nano_caller is not None:
            caller = self._nano_caller

            def _cb(*args: Any) -> Any:
                nano_args = [self.to_nano(a) for a in args]
                return self.to_python(caller(value, nano_args, None))

            return _cb
        if isinstance(value, NanoBuiltin):
            return value.func
        return value
