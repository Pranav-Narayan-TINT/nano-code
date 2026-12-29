"""Standard built-in functions and value methods for NanoCode."""

from __future__ import annotations

import math
from typing import Any, Callable

from .errors import NanoExit, NanoRuntimeError, SourceSpan
from .values import NanoBuiltin, NanoRange, format_value, is_number, is_truthy, nano_type_name

InvokeFn = Callable[[Any, list[Any], SourceSpan | None], Any]


def _expect_arity(name: str, args: list[Any], min_args: int, max_args: int | None = None) -> None:
    count = len(args)
    hi = min_args if max_args is None else max_args
    if count < min_args or count > hi:
        expected = f"{min_args}" if min_args == hi else f"{min_args}..{hi}"
        raise NanoRuntimeError(f"Built-in '{name}' expects {expected} argument(s), got {count}", code="E410")


def _expect_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise NanoRuntimeError(
            f"Built-in '{name}' expected int, got {nano_type_name(value)}",
            code="E411",
        )
    return value


def _expect_number(name: str, value: Any) -> int | float:
    if not is_number(value):
        raise NanoRuntimeError(
            f"Built-in '{name}' expected number, got {nano_type_name(value)}",
            code="E411",
        )
    return value


def _expect_str(name: str, value: Any) -> str:
    if not isinstance(value, str):
        raise NanoRuntimeError(
            f"Built-in '{name}' expected str, got {nano_type_name(value)}",
            code="E411",
        )
    return value


def _expect_list(name: str, value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise NanoRuntimeError(
            f"Built-in '{name}' expected list, got {nano_type_name(value)}",
            code="E411",
        )
    return value


def _expect_map(name: str, value: Any) -> dict[Any, Any]:
    if not isinstance(value, dict):
        raise NanoRuntimeError(
            f"Built-in '{name}' expected map, got {nano_type_name(value)}",
            code="E411",
        )
    return value


def create_builtins(invoker: InvokeFn) -> dict[str, NanoBuiltin]:
    """Create the standard NanoCode built-in function table."""

    def b_type(*args: Any) -> str:
        _expect_arity("type", list(args), 1)
        return nano_type_name(args[0])

    def b_int(*args: Any) -> int:
        _expect_arity("int", list(args), 1)
        val = args[0]
        if isinstance(val, bool):
            return 1 if val else 0
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            return int(val)
        if isinstance(val, str):
            try:
                return int(val.strip())
            except ValueError as exc:
                raise NanoRuntimeError(f"Cannot convert string {val!r} to int", code="E412") from exc
        raise NanoRuntimeError(f"Cannot convert {nano_type_name(val)} to int", code="E412")

    def b_float(*args: Any) -> float:
        _expect_arity("float", list(args), 1)
        val = args[0]
        if isinstance(val, bool):
            return 1.0 if val else 0.0
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str):
            try:
                return float(val.strip())
            except ValueError as exc:
                raise NanoRuntimeError(f"Cannot convert string {val!r} to float", code="E412") from exc
        raise NanoRuntimeError(f"Cannot convert {nano_type_name(val)} to float", code="E412")

    def b_str(*args: Any) -> str:
        _expect_arity("str", list(args), 1)
        return format_value(args[0])

    def b_bool(*args: Any) -> bool:
        _expect_arity("bool", list(args), 1)
        return is_truthy(args[0])

    def b_len(*args: Any) -> int:
        _expect_arity("len", list(args), 1)
        val = args[0]
        if isinstance(val, (str, list, dict, NanoRange)):
            return len(val)
        raise NanoRuntimeError(f"Object of type '{nano_type_name(val)}' has no length", code="E413")

    def b_append(*args: Any) -> list[Any]:
        _expect_arity("append", list(args), 2)
        lst = _expect_list("append", args[0])
        lst.append(args[1])
        return lst

    def b_pop(*args: Any) -> Any:
        _expect_arity("pop", list(args), 1, 2)
        lst = _expect_list("pop", args[0])
        if not lst:
            raise NanoRuntimeError("Cannot pop from an empty list", code="E414")
        if len(args) == 2:
            idx = _expect_int("pop", args[1])
            try:
                return lst.pop(idx)
            except IndexError as exc:
                raise NanoRuntimeError(f"List index {idx} out of range", code="E414") from exc
        return lst.pop()

    def b_insert(*args: Any) -> list[Any]:
        _expect_arity("insert", list(args), 3)
        lst = _expect_list("insert", args[0])
        idx = _expect_int("insert", args[1])
        lst.insert(idx, args[2])
        return lst

    def b_remove(*args: Any) -> Any:
        _expect_arity("remove", list(args), 2)
        col = args[0]
        if isinstance(col, list):
            try:
                col.remove(args[1])
                return col
            except ValueError as exc:
                raise NanoRuntimeError(f"Value {format_value(args[1], repr_strings=True)} not found in list", code="E415") from exc
        if isinstance(col, dict):
            if args[1] not in col:
                raise NanoRuntimeError(f"Key {format_value(args[1], repr_strings=True)} not found in map", code="E415")
            return col.pop(args[1])
        raise NanoRuntimeError(f"Built-in 'remove' expects list or map, got {nano_type_name(col)}", code="E411")

    def b_keys(*args: Any) -> list[Any]:
        _expect_arity("keys", list(args), 1)
        return list(_expect_map("keys", args[0]).keys())

    def b_values(*args: Any) -> list[Any]:
        _expect_arity("values", list(args), 1)
        return list(_expect_map("values", args[0]).values())

    def b_has(*args: Any) -> bool:
        _expect_arity("has", list(args), 2)
        col, key = args
        if isinstance(col, (dict, list, str, NanoRange)):
            return key in col
        raise NanoRuntimeError(f"Built-in 'has' does not support type '{nano_type_name(col)}'", code="E411")

    def b_range(*args: Any) -> NanoRange:
        _expect_arity("range", list(args), 1, 3)
        if len(args) == 1:
            return NanoRange(0, _expect_int("range", args[0]), 1)
        if len(args) == 2:
            return NanoRange(_expect_int("range", args[0]), _expect_int("range", args[1]), 1)
        step = _expect_int("range", args[2])
        if step == 0:
            raise NanoRuntimeError("range() step cannot be zero", code="E416")
        return NanoRange(_expect_int("range", args[0]), _expect_int("range", args[1]), step)

    def b_list(*args: Any) -> list[Any]:
        _expect_arity("list", list(args), 0, 1)
        if not args:
            return []
        val = args[0]
        if isinstance(val, list):
            return list(val)
        if isinstance(val, (str, NanoRange)):
            return list(val)
        if isinstance(val, dict):
            return list(val.keys())
        raise NanoRuntimeError(f"Cannot convert {nano_type_name(val)} to list", code="E412")

    def b_slice(*args: Any) -> Any:
        _expect_arity("slice", list(args), 2, 3)
        col = args[0]
        start = _expect_int("slice", args[1])
        end = _expect_int("slice", args[2]) if len(args) == 3 else None
        if isinstance(col, (list, str)):
            return col[start:end]
        raise NanoRuntimeError(f"Built-in 'slice' expects list or str, got {nano_type_name(col)}", code="E411")

    def b_reverse(*args: Any) -> Any:
        _expect_arity("reverse", list(args), 1)
        col = args[0]
        if isinstance(col, list):
            return list(reversed(col))
        if isinstance(col, str):
            return col[::-1]
        raise NanoRuntimeError(f"Built-in 'reverse' expects list or str, got {nano_type_name(col)}", code="E411")

    def b_sort(*args: Any) -> list[Any]:
        _expect_arity("sort", list(args), 1)
        lst = _expect_list("sort", args[0])
        try:
            return sorted(lst)
        except TypeError as exc:
            raise NanoRuntimeError(f"Cannot sort list with incompatible element types: {exc}", code="E417") from exc

    def b_join(*args: Any) -> str:
        _expect_arity("join", list(args), 1, 2)
        lst = _expect_list("join", args[0])
        sep = _expect_str("join", args[1]) if len(args) == 2 else ""
        return sep.join(format_value(item) for item in lst)

    def b_split(*args: Any) -> list[str]:
        _expect_arity("split", list(args), 1, 2)
        text = _expect_str("split", args[0])
        if len(args) == 2:
            sep = _expect_str("split", args[1])
            if sep == "":
                raise NanoRuntimeError("split() separator cannot be empty", code="E416")
            return text.split(sep)
        return text.split()

    def b_upper(*args: Any) -> str:
        _expect_arity("upper", list(args), 1)
        return _expect_str("upper", args[0]).upper()

    def b_lower(*args: Any) -> str:
        _expect_arity("lower", list(args), 1)
        return _expect_str("lower", args[0]).lower()

    def b_trim(*args: Any) -> str:
        _expect_arity("trim", list(args), 1)
        return _expect_str("trim", args[0]).strip()

    def b_replace(*args: Any) -> str:
        _expect_arity("replace", list(args), 3)
        return _expect_str("replace", args[0]).replace(
            _expect_str("replace", args[1]),
            _expect_str("replace", args[2]),
        )

    def b_startswith(*args: Any) -> bool:
        _expect_arity("startswith", list(args), 2)
        return _expect_str("startswith", args[0]).startswith(_expect_str("startswith", args[1]))

    def b_endswith(*args: Any) -> bool:
        _expect_arity("endswith", list(args), 2)
        return _expect_str("endswith", args[0]).endswith(_expect_str("endswith", args[1]))

    def b_contains(*args: Any) -> bool:
        _expect_arity("contains", list(args), 2)
        col, item = args
        if isinstance(col, (list, str, dict, NanoRange)):
            return item in col
        raise NanoRuntimeError(f"Built-in 'contains' does not support type '{nano_type_name(col)}'", code="E411")

    def b_map(*args: Any) -> list[Any]:
        _expect_arity("map", list(args), 2)
        lst = _expect_list("map", args[0])
        fn = args[1]
        return [invoker(fn, [item], None) for item in lst]

    def b_filter(*args: Any) -> list[Any]:
        _expect_arity("filter", list(args), 2)
        lst = _expect_list("filter", args[0])
        fn = args[1]
        return [item for item in lst if is_truthy(invoker(fn, [item], None))]

    def b_reduce(*args: Any) -> Any:
        _expect_arity("reduce", list(args), 3)
        lst = _expect_list("reduce", args[0])
        fn = args[1]
        acc = args[2]
        for item in lst:
            acc = invoker(fn, [acc, item], None)
        return acc

    def b_abs(*args: Any) -> int | float:
        _expect_arity("abs", list(args), 1)
        return abs(_expect_number("abs", args[0]))

    def b_min(*args: Any) -> Any:
        if len(args) == 1 and isinstance(args[0], list):
            if not args[0]:
                raise NanoRuntimeError("min() received an empty list", code="E414")
            return min(args[0])
        if not args:
            raise NanoRuntimeError("min() expects at least 1 argument", code="E410")
        return min(args)

    def b_max(*args: Any) -> Any:
        if len(args) == 1 and isinstance(args[0], list):
            if not args[0]:
                raise NanoRuntimeError("max() received an empty list", code="E414")
            return max(args[0])
        if not args:
            raise NanoRuntimeError("max() expects at least 1 argument", code="E410")
        return max(args)

    def b_sum(*args: Any) -> int | float:
        _expect_arity("sum", list(args), 1)
        lst = _expect_list("sum", args[0])
        total: int | float = 0
        for item in lst:
            total += _expect_number("sum", item)
        return total

    def b_round(*args: Any) -> int | float:
        _expect_arity("round", list(args), 1, 2)
        num = _expect_number("round", args[0])
        if len(args) == 2:
            return round(num, _expect_int("round", args[1]))
        return round(num)

    def b_floor(*args: Any) -> int:
        _expect_arity("floor", list(args), 1)
        return math.floor(_expect_number("floor", args[0]))

    def b_ceil(*args: Any) -> int:
        _expect_arity("ceil", list(args), 1)
        return math.ceil(_expect_number("ceil", args[0]))

    def b_sqrt(*args: Any) -> float:
        _expect_arity("sqrt", list(args), 1)
        num = _expect_number("sqrt", args[0])
        if num < 0:
            raise NanoRuntimeError("sqrt() cannot be called on a negative number", code="E416")
        return math.sqrt(num)

    def b_assert(*args: Any) -> None:
        _expect_arity("assert", list(args), 1, 2)
        if not is_truthy(args[0]):
            msg = format_value(args[1]) if len(args) == 2 else "Assertion failed"
            raise NanoRuntimeError(msg, code="E420")
        return None

    def b_exit(*args: Any) -> None:
        _expect_arity("exit", list(args), 0, 1)
        code = _expect_int("exit", args[0]) if args else 0
        raise NanoExit(code)

    def b_enumerate(*args: Any) -> list[list[Any]]:
        _expect_arity("enumerate", list(args), 1)
        lst = _expect_list("enumerate", args[0])
        return [[i, v] for i, v in enumerate(lst)]

    table = {
        "type": (b_type, "Return the type name of a value."),
        "int": (b_int, "Convert a value to an integer."),
        "float": (b_float, "Convert a value to a floating-point number."),
        "str": (b_str, "Convert a value to a string."),
        "bool": (b_bool, "Convert a value to a boolean."),
        "len": (b_len, "Return the length of a string, list, map, or range."),
        "append": (b_append, "Append an item to a list in place and return the list."),
        "pop": (b_pop, "Remove and return the last item (or item at index) from a list."),
        "insert": (b_insert, "Insert an item into a list at the specified index."),
        "remove": (b_remove, "Remove an item from a list or key from a map."),
        "keys": (b_keys, "Return a list of keys in a map."),
        "values": (b_values, "Return a list of values in a map."),
        "has": (b_has, "Check if a collection contains a key or value."),
        "range": (b_range, "Create a numeric range."),
        "list": (b_list, "Convert a string, range, or map keys into a list."),
        "slice": (b_slice, "Return a slice of a list or string."),
        "reverse": (b_reverse, "Return a reversed copy of a list or string."),
        "sort": (b_sort, "Return a sorted copy of a list."),
        "join": (b_join, "Join list items into a string."),
        "split": (b_split, "Split a string into a list of substrings."),
        "upper": (b_upper, "Convert a string to uppercase."),
        "lower": (b_lower, "Convert a string to lowercase."),
        "trim": (b_trim, "Strip leading and trailing whitespace from a string."),
        "replace": (b_replace, "Replace occurrences of a substring in a string."),
        "startswith": (b_startswith, "Check whether a string starts with a prefix."),
        "endswith": (b_endswith, "Check whether a string ends with a suffix."),
        "contains": (b_contains, "Check whether a collection contains an element."),
        "map": (b_map, "Transform each element of a list with a function."),
        "filter": (b_filter, "Keep elements of a list matching a predicate function."),
        "reduce": (b_reduce, "Fold a list into a single value with a function."),
        "abs": (b_abs, "Return the absolute value of a number."),
        "min": (b_min, "Return the smallest value."),
        "max": (b_max, "Return the largest value."),
        "sum": (b_sum, "Return the sum of numbers in a list."),
        "round": (b_round, "Round a number."),
        "floor": (b_floor, "Round a number down to the nearest integer."),
        "ceil": (b_ceil, "Round a number up to the nearest integer."),
        "sqrt": (b_sqrt, "Return the square root of a non-negative number."),
        "assert": (b_assert, "Raise a runtime error if condition is false."),
        "exit": (b_exit, "Terminate program execution with an optional exit code."),
        "enumerate": (b_enumerate, "Return [index, value] pairs for a list."),
    }
    return {name: NanoBuiltin(name=name, func=fn, doc=doc) for name, (fn, doc) in table.items()}


def resolve_method(
    target: Any,
    method_name: str,
    invoker: InvokeFn,
    builtins: dict[str, NanoBuiltin] | None = None,
) -> NanoBuiltin | None:
    """Resolve safe dot-methods for built-in list, str, and map values."""
    table = builtins if builtins is not None else create_builtins(invoker)

    def _bind(builtin_name: str) -> NanoBuiltin:
        b = table[builtin_name]
        return NanoBuiltin(
            name=f"{nano_type_name(target)}.{method_name}",
            func=lambda *args: b.func(target, *args),
            doc=b.doc,
        )

    if isinstance(target, list):
        mapping = {
            "len": "len",
            "append": "append",
            "push": "append",
            "pop": "pop",
            "insert": "insert",
            "remove": "remove",
            "reverse": "reverse",
            "sort": "sort",
            "join": "join",
            "slice": "slice",
            "contains": "contains",
            "has": "has",
            "map": "map",
            "filter": "filter",
            "reduce": "reduce",
            "sum": "sum",
            "enumerate": "enumerate",
        }
        if method_name in mapping:
            return _bind(mapping[method_name])

    if isinstance(target, str):
        mapping = {
            "len": "len",
            "upper": "upper",
            "lower": "lower",
            "trim": "trim",
            "split": "split",
            "replace": "replace",
            "startswith": "startswith",
            "endswith": "endswith",
            "contains": "contains",
            "has": "has",
            "slice": "slice",
            "reverse": "reverse",
        }
        if method_name in mapping:
            return _bind(mapping[method_name])

    if isinstance(target, dict):
        mapping = {
            "len": "len",
            "keys": "keys",
            "values": "values",
            "has": "has",
            "contains": "contains",
            "remove": "remove",
        }
        if method_name in mapping:
            return _bind(mapping[method_name])

    if isinstance(target, NanoRange):
        if method_name == "to_list":
            return NanoBuiltin("range.to_list", lambda: target.to_list())
        if method_name == "len":
            return _bind("len")
        if method_name == "contains":
            return _bind("contains")

    return None
