from __future__ import annotations

from collections.abc import Mapping  # noqa: TC003
from types import MappingProxyType

import pytest

from itemadapter.adapter import ItemAdapter
from itemadapter.utils import get_field_meta_from_class
from tests import (
    AttrsItem,
    DataClassItem,
    PydanticModel,
    PydanticSpecialCasesModel,
    ScrapyItem,
    ScrapySubclassedItem,
    clear_itemadapter_imports,
    make_mock_import,
    requires_pydantic,
)
from tests.test_json_schema import check_schemas


class TestPydantic:
    def test_false(self):
        from itemadapter.adapter import PydanticAdapter

        assert not PydanticAdapter.is_item(int)
        assert not PydanticAdapter.is_item(sum)
        assert not PydanticAdapter.is_item(1234)
        assert not PydanticAdapter.is_item(object())
        assert not PydanticAdapter.is_item(DataClassItem())
        assert not PydanticAdapter.is_item("a string")
        assert not PydanticAdapter.is_item(b"some bytes")
        assert not PydanticAdapter.is_item({"a": "dict"})
        assert not PydanticAdapter.is_item(["a", "list"])
        assert not PydanticAdapter.is_item(("a", "tuple"))
        assert not PydanticAdapter.is_item({"a", "set"})
        assert not PydanticAdapter.is_item(PydanticModel)

        try:
            import attrs  # noqa: F401  # pylint: disable=unused-import
        except ImportError:
            pass
        else:
            assert not PydanticAdapter.is_item(AttrsItem())

        try:
            import scrapy  # noqa: F401  # pylint: disable=unused-import
        except ImportError:
            pass
        else:
            assert not PydanticAdapter.is_item(ScrapyItem())
            assert not PydanticAdapter.is_item(ScrapySubclassedItem())

    @requires_pydantic
    def test_module_import_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with monkeypatch.context() as m, clear_itemadapter_imports():
            m.setattr("builtins.__import__", make_mock_import("pydantic"))
            from itemadapter import utils
            from itemadapter.adapter import PydanticAdapter

            assert not PydanticAdapter.is_item(PydanticModel(name="asdf", value=1234))
            with pytest.raises(
                TypeError, match=r"tests.PydanticModel'\> is not a valid item class"
            ):
                utils.get_field_meta_from_class(PydanticModel, "name")

    @requires_pydantic
    def test_module_not_available(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from itemadapter.adapter import PydanticAdapter

        monkeypatch.setattr("itemadapter._utils.pydantic", None)
        assert not PydanticAdapter.is_item(PydanticModel(name="asdf", value=1234))
        with pytest.raises(TypeError, match=r"tests.PydanticModel'\> is not a valid item class"):
            get_field_meta_from_class(PydanticModel, "name")

    @requires_pydantic
    def test_true(self):
        from itemadapter.adapter import PydanticAdapter

        assert PydanticAdapter.is_item(PydanticModel())
        assert PydanticAdapter.is_item(PydanticModel(name="asdf", value=1234))
        # field metadata
        mapping_proxy_type = get_field_meta_from_class(PydanticModel, "name")
        assert mapping_proxy_type == MappingProxyType(
            {
                "annotation": str | None,
                "default_factory": mapping_proxy_type["default_factory"],
                "json_schema_extra": {"serializer": str},
                "repr": True,
            }
        )
        mapping_proxy_type = get_field_meta_from_class(PydanticModel, "value")
        assert get_field_meta_from_class(PydanticModel, "value") == MappingProxyType(
            {
                "annotation": int | None,
                "default_factory": mapping_proxy_type["default_factory"],
                "json_schema_extra": {"serializer": int},
                "repr": True,
            }
        )
        mapping_proxy_type = get_field_meta_from_class(PydanticSpecialCasesModel, "special_cases")
        assert mapping_proxy_type == MappingProxyType(
            {
                "annotation": int | None,
                "alias": "special_cases",
                "alias_priority": 2,
                "default_factory": mapping_proxy_type["default_factory"],
                "validation_alias": "special_cases",
                "serialization_alias": "special_cases",
                "frozen": True,
                "repr": True,
            }
        )
        with pytest.raises(KeyError, match="PydanticModel does not support field: non_existent"):
            get_field_meta_from_class(PydanticModel, "non_existent")

    @requires_pydantic
    def test_json_schema_forbid(self):
        from itemadapter._imports import pydantic

        class Item(pydantic.BaseModel):
            foo: str

            model_config = {
                "extra": "forbid",
            }

        actual = ItemAdapter.get_json_schema(Item)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "foo": {"type": "string"},
            },
            "required": ["foo"],
        }
        check_schemas(actual, expected)

    @requires_pydantic
    def test_json_schema_field_deprecated_bool(self):
        from itemadapter._imports import pydantic

        class Item(pydantic.BaseModel):
            foo: str = pydantic.Field(deprecated=True)

        actual = ItemAdapter.get_json_schema(Item)
        expected = {
            "type": "object",
            "properties": {
                "foo": {"type": "string", "deprecated": True},
            },
            "required": ["foo"],
        }
        check_schemas(actual, expected)

    @requires_pydantic
    def test_json_schema_field_deprecated_str(self):
        from itemadapter._imports import pydantic

        class Item(pydantic.BaseModel):
            foo: str = pydantic.Field(deprecated="Use something else")

        actual = ItemAdapter.get_json_schema(Item)
        expected = {
            "type": "object",
            "properties": {
                "foo": {"type": "string", "deprecated": True},
            },
            "required": ["foo"],
        }
        check_schemas(actual, expected)

    @requires_pydantic
    def test_json_schema_mapping_length(self):
        from itemadapter._imports import pydantic

        class Nested(pydantic.BaseModel):
            x: int

        class Model(pydantic.BaseModel):
            counts: Mapping[str, int] | list[int] | None = pydantic.Field(
                min_length=1, max_length=2
            )
            text: str | None = pydantic.Field(min_length=1)
            mixed: str | int = pydantic.Field(min_length=1)
            nested: Nested = pydantic.Field(min_length=1)

        props = ItemAdapter.get_json_schema(Model)["properties"]
        assert props["counts"] == {
            "anyOf": [
                {"type": "null"},
                {"type": "object", "additionalProperties": {"type": "integer"}},
                {"type": "array", "items": {"type": "integer"}},
            ],
            "minProperties": 1,
            "maxProperties": 2,
            "minItems": 1,
            "maxItems": 2,
        }
        assert props["text"] == {
            "type": ["null", "string"],
            "minLength": 1,
        }
        assert props["mixed"] == {
            "type": ["integer", "string"],
            "minLength": 1,
        }
        assert props["nested"] == {
            "type": "object",
            "properties": {"x": {"type": "integer"}},
            "required": ["x"],
            "minProperties": 1,
        }

    @requires_pydantic
    def test_json_schema_validators(self):
        from itemadapter._imports import pydantic

        class Model(pydantic.BaseModel):
            # String with min/max length and regex pattern
            name: str = pydantic.Field(
                min_length=3,
                max_length=10,
                pattern=r"^[A-Za-z]+$",
            )
            # Integer with minimum, maximum, exclusive minimum, exclusive maximum
            age: int = pydantic.Field(
                ge=18,
                le=99,
                gt=17,
                lt=100,
            )
            # Unsupported pattern [(?i)]
            year: str = pydantic.Field(pattern=r"(?i)\bY\d{4}\b")
            # Sequence with max_items
            tags: set[str] = pydantic.Field(max_length=50)

        actual = ItemAdapter.get_json_schema(Model)
        expected = {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "minLength": 3,
                    "maxLength": 10,
                    "pattern": "^[A-Za-z]+$",
                },
                "age": {
                    "type": "integer",
                    "exclusiveMinimum": 17,
                    "minimum": 18,
                    "exclusiveMaximum": 100,
                    "maximum": 99,
                },
                "year": {
                    "type": "string",
                },
                "tags": {
                    "type": "array",
                    "uniqueItems": True,
                    "items": {
                        "type": "string",
                    },
                    "maxItems": 50,
                },
            },
            "required": ["name", "age", "year", "tags"],
        }
        check_schemas(actual, expected)

    @requires_pydantic
    def test_json_schema_validators_without_json_schema_equivalent(self):
        from decimal import Decimal  # noqa: TC003

        from itemadapter._imports import pydantic

        class Model(pydantic.BaseModel):
            # Not a pattern, and not reflected in the JSON Schema.
            value: Decimal = pydantic.Field(max_digits=5, decimal_places=2)

        actual = ItemAdapter.get_json_schema(Model)
        expected = {
            "type": "object",
            "properties": {"value": {}},
            "required": ["value"],
        }
        check_schemas(actual, expected)
