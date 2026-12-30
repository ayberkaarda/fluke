"""Writes the types of the published files for the lab: uv run python -m studies.lab_types

The input is the JSON schema of the classes in `fluke.report`, and the output is code for Zod, which
checks a file while it is read and gives the TypeScript types. A limit that is not known
here is an error. What the validators of the classes compare is not in the schema, so
lab/src/engine/forecast.ts does it again.
"""

import json
from pathlib import Path
from typing import Any, Final

from pydantic.json_schema import models_json_schema

from fluke.report import Forecast, Report

FILE: Final = Path(__file__).parent.parent / "lab/src/engine/report.ts"
HEAD: Final = """\
// Made by `uv run python -m studies.lab_types` from src/fluke/report.py. Do not edit it.
import * as z from "zod/mini";
"""
LIMITS: Final = {"minimum": "z.gte", "maximum": "z.lte"}
PLAIN: Final = {"string": "z.string()", "boolean": "z.boolean()", "null": "z.null()"}

KNOWN: Final = {
    *("$ref", "const", "enum", "anyOf", "oneOf", "type", "items", "properties", "required"),
    *("additionalProperties", *LIMITS),
    # These say nothing about what is allowed.
    *("title", "description", "default", "discriminator"),
}
FORMATS: Final = {"date-time"}
"""Texts in these formats are shown and not read."""

type Schema = dict[str, Any]


def types() -> str:
    """The whole file."""
    roots = (Forecast, Report)
    _, schema = models_json_schema([(root, "serialization") for root in roots])
    definitions: Schema = schema["$defs"]
    written: list[str] = []
    done: set[str] = set()

    def write(name: str) -> None:
        if name in done:
            return
        done.add(name)
        for needed in _references(definitions[name]):
            write(needed)
        written.append(
            f"export const {name} = {code(definitions[name])};\n"
            f"export type {name} = z.infer<typeof {name}>;\n"
        )

    for root in roots:
        write(root.__name__)
    return "\n".join([HEAD, *written])


def _references(value: object) -> list[str]:
    if isinstance(value, list):
        return [name for part in value for name in _references(part)]
    if not isinstance(value, dict):
        return []
    own = [value["$ref"].rpartition("/")[2]] if "$ref" in value else []
    return own + [
        name for key, part in value.items() if key != "$ref" for name in _references(part)
    ]


def code(schema: Schema) -> str:
    """The code for one type."""
    unknown = schema.keys() - KNOWN - {"format"}
    if unknown or schema.get("format", "date-time") not in FORMATS:
        raise ValueError(f"There is no rule for {sorted(unknown) or schema['format']} in {schema}")
    if "$ref" in schema:
        return str(schema["$ref"]).rpartition("/")[2]
    if "const" in schema:
        return f"z.literal({json.dumps(schema['const'])})"
    if "enum" in schema:
        return f"z.enum({json.dumps(schema['enum'])})"
    for choice in ("anyOf", "oneOf"):
        if choice in schema:
            return f"z.union([{', '.join(map(code, schema[choice]))}])"
    kind = schema.get("type")
    if kind in ("number", "integer"):
        checks = [f"{check}({schema[name]:g})" for name, check in LIMITS.items() if name in schema]
        number = "z.number()" if kind == "number" else "z.int()"
        return number + (f".check({', '.join(checks)})" if checks else "")
    if kind == "array":
        return f"z.array({code(schema['items'])})"
    if kind == "object" and "properties" in schema:
        parts = [f"  {name}: {code(part)},\n" for name, part in schema["properties"].items()]
        return f"z.strictObject({{\n{''.join(parts)}}})"
    if kind == "object":
        return f"z.record(z.string(), {code(schema['additionalProperties'])})"
    if kind in PLAIN:
        return PLAIN[kind]
    raise ValueError(f"There is no rule for {schema}")


if __name__ == "__main__":
    FILE.write_text(types(), encoding="utf-8", newline="\n")
