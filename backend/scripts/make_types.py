"""Write the TypeScript types of the website from our Pydantic schemas, so both sides always agree.

    python -m scripts.make_types           rewrite frontend/src/types/*.ts
    python -m scripts.make_types --check   only report if a file is out of date (used by a test)
"""
import inspect
import sys
import types
from datetime import date, datetime
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Annotated, Any, Literal, Union, get_args, get_origin
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import In, Out

FOLDER = Path(__file__).parents[2] / "frontend" / "src" / "types"
MODULES = ("identity", "search", "catalogue", "feeds", "checkout", "agents", "b2b", "operations")
SIMPLE = {str: "string", UUID: "string", date: "string", datetime: "string", Decimal: "string", int: "number", float: "number",
          bool: "boolean", type(None): "null", dict: "Record<string, any>", Any: "any"}
ROLES = ["consumer", "merchant", "catalogue_manager", "supplier", "requester", "approver", "operator"]
SPECIAL = {("UserOut", "role"): " | ".join(f"'{r}'" for r in ROLES)}


def public_name(model: type[BaseModel]) -> str:
    return model.__name__.removesuffix("Out")


def to_ts(annotation, used: set) -> str:
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        return to_ts(args[0], used)
    if origin is Literal:
        return " | ".join(f"'{a}'" if isinstance(a, str) else str(a).lower() for a in args)
    if origin in (Union, types.UnionType):
        return " | ".join(dict.fromkeys(to_ts(a, used) for a in args))
    if origin is list:
        inner = to_ts(args[0], used)
        return f"({inner})[]" if " | " in inner else f"{inner}[]"
    if origin is dict:
        return f"Record<string, {to_ts(args[1], used)}>"
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel):
        used.add(annotation)
        return public_name(annotation)
    return SIMPLE.get(annotation, "string")


def interface(model: type[BaseModel], used: set) -> str:
    lines = [f"export interface {public_name(model)} {{"]
    for name, field in model.model_fields.items():
        optional = "?" if issubclass(model, In) and not field.is_required() else ""
        lines.append(f"  {name}{optional}: {SPECIAL.get((model.__name__, name)) or to_ts(field.annotation, used)}")
    return "\n".join([*lines, "}"])


def build(module_name: str) -> str:
    module = import_module(f"app.schemas.{module_name}")
    models = [m for _, m in inspect.getmembers(module, inspect.isclass)
              if issubclass(m, BaseModel) and m.__module__ == module.__name__ and m not in (In, Out)]
    models.sort(key=lambda m: inspect.getsourcelines(m)[1])
    used: set = set()
    body = "\n\n".join(interface(m, used) for m in models)
    imports: dict[str, list[str]] = {}
    for model in sorted(used, key=public_name):
        if model.__module__ != module.__name__:
            imports.setdefault(model.__module__.rsplit(".", 1)[-1], []).append(public_name(model))
    head = "".join(f"import type {{ {', '.join(names)} }} from './{source}'\n" for source, names in sorted(imports.items()))
    return f"// Made by backend/scripts/make_types.py from app/schemas/{module_name}.py. Do not edit.\n{head}\n{body}\n"


def main() -> None:
    old = [m for m in MODULES if not (FOLDER / f"{m}.ts").exists() or (FOLDER / f"{m}.ts").read_text() != build(m)]
    if "--check" in sys.argv:
        sys.exit(f"Out of date: {', '.join(old)}. Run: python -m scripts.make_types" if old else 0)
    for name in old:
        (FOLDER / f"{name}.ts").write_text(build(name))
    print("Written:", ", ".join(old) or "nothing, all types are up to date")


if __name__ == "__main__":
    main()
