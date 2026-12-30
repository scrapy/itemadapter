import json
from dataclasses import dataclass, field, make_dataclass
from enum import Enum
from typing import Literal

import pytest

from itemadapter import ItemAdapter


class SimpleEnum(Enum):
    foo = "foo"
    not_finite = float("inf")


@pytest.mark.parametrize(
    ("field_type", "expected"),
    [
        (Literal["cpu", "cuda"], {"type": "string", "enum": ["cpu", "cuda"]}),
        (
            Literal[0, False, "n/a"],
            {"type": ["boolean", "integer", "string"], "enum": [0, False, "n/a"]},
        ),
        (Literal[SimpleEnum.foo, "foo"], {"type": "string", "enum": ["foo"]}),
        (list[Literal[4, 8]], {"type": "array", "items": {"type": "integer", "enum": [4, 8]}}),
        (
            Literal["cpu"] | None,
            {"anyOf": [{"type": "null"}, {"type": "string", "enum": ["cpu"]}]},
        ),
        (Literal["cpu", b"cuda"], {}),
        (Literal[SimpleEnum.not_finite], {}),
        (Literal[()], {}),
    ],
)
def test_literal(field_type, expected):
    item_class = make_dataclass("Item", [("value", field_type)])
    actual = ItemAdapter.get_json_schema(item_class)["properties"]["value"]
    assert json.dumps(actual, allow_nan=False) == json.dumps(expected)


def test_literal_enum_override():
    @dataclass
    class Product:
        size: Literal["S", "M", "L"] = field(metadata={"json_schema_extra": {"enum": ["S", "L"]}})

    actual = ItemAdapter.get_json_schema(Product)["properties"]["size"]
    assert actual == {"type": "string", "enum": ["S", "L"]}
