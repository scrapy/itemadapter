from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, NotRequired, Required, TypedDict

import pytest

from itemadapter.adapter import DictAdapter, ItemAdapter
from itemadapter.utils import get_field_meta_from_class
from tests import clear_itemadapter_imports, make_mock_import
from tests.test_json_schema import check_schemas

try:
    import typing_extensions
except ImportError:
    typing_extensions = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from decimal import Decimal


class TypedDictItem(TypedDict):
    name: str
    """Display name"""
    value: Annotated[int, {"json_schema_extra": {"minimum": 0}}]


class TypedDictItemNested(TypedDict):
    nested: TypedDictItem
    tags: list[str]
    brand: str | None


class TypedDictItemRecursive(TypedDict):
    child: TypedDictItemRecursive


class TypedDictItemOptionalNested(TypedDict):
    nested: TypedDictItem | None


class TypedDictItemBase(TypedDict):
    base: int


class TypedDictItemSubclass(TypedDictItemBase, total=False):
    __json_schema_extra__ = {"title": "Subclass"}
    optional: str


class TestTypedDict:
    def test_is_item_class(self):
        assert ItemAdapter.is_item_class(TypedDictItem)
        assert DictAdapter.is_item_class(TypedDictItem)
        assert ItemAdapter._get_adapter_class(TypedDictItem) is DictAdapter

    def test_instances_are_dicts(self):
        """TypedDict instances are plain dicts at run time, with no reference to
        the TypedDict subclass they were declared as, so they are handled like
        any other dict."""
        item: TypedDictItem = {"name": "asdf", "value": 1234}
        adapter = ItemAdapter(item)
        assert isinstance(adapter.adapter, DictAdapter)
        assert adapter["name"] == "asdf"
        adapter["undeclared"] = True
        assert adapter.item == {"name": "asdf", "value": 1234, "undeclared": True}

    def test_get_field_names_from_class(self):
        assert ItemAdapter.get_field_names_from_class(TypedDictItem) == ["name", "value"]
        assert ItemAdapter.get_field_names_from_class(TypedDictItemSubclass) == [
            "base",
            "optional",
        ]

    def test_get_field_names_from_class_dict(self):
        assert ItemAdapter.get_field_names_from_class(dict) is None

    def test_get_field_meta_from_class(self):
        assert get_field_meta_from_class(TypedDictItem, "value") == {
            "json_schema_extra": {"minimum": 0}
        }
        assert get_field_meta_from_class(TypedDictItem, "name") == {}
        with pytest.raises(KeyError, match="TypedDictItem does not support field: non_existent"):
            get_field_meta_from_class(TypedDictItem, "non_existent")

    def test_get_field_meta_from_class_dict(self):
        assert get_field_meta_from_class(dict, "any") == {}

    def test_get_field_meta_from_class_non_mapping_annotation(self):
        class TypedDictItemStringAnnotation(TypedDict):
            name: Annotated[str, "not metadata"]

        assert get_field_meta_from_class(TypedDictItemStringAnnotation, "name") == {}

    def test_json_schema(self):
        actual = ItemAdapter.get_json_schema(TypedDictItem)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "name": {"type": "string", "description": "Display name"},
                "value": {"minimum": 0, "type": "integer"},
            },
            "required": ["name", "value"],
        }
        check_schemas(actual, expected)

    def test_json_schema_nested(self):
        actual = ItemAdapter.get_json_schema(TypedDictItemNested)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "nested": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": {"type": "string", "description": "Display name"},
                        "value": {"minimum": 0, "type": "integer"},
                    },
                    "required": ["name", "value"],
                },
                "tags": {"type": "array", "items": {"type": "string"}},
                "brand": {"type": ["null", "string"]},
            },
            "required": ["nested", "tags", "brand"],
        }
        check_schemas(actual, expected)

    def test_json_schema_total_false(self):
        actual = ItemAdapter.get_json_schema(TypedDictItemSubclass)
        expected = {
            "title": "Subclass",
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "base": {"type": "integer"},
                "optional": {"type": "string"},
            },
            "required": ["base"],
        }
        check_schemas(actual, expected)

    def test_json_schema_no_required_fields(self):
        class TypedDictItemAllOptional(TypedDict, total=False):
            optional: str

        actual = ItemAdapter.get_json_schema(TypedDictItemAllOptional)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {"optional": {"type": "string"}},
        }
        check_schemas(actual, expected)

    def test_json_schema_no_fields(self):
        class TypedDictItemEmpty(TypedDict):
            pass

        actual = ItemAdapter.get_json_schema(TypedDictItemEmpty)
        expected = {"type": "object", "additionalProperties": False}
        check_schemas(actual, expected)

    def test_json_schema_dict(self):
        check_schemas(ItemAdapter.get_json_schema(dict), {"type": "object"})

    def test_json_schema_recursion(self):
        actual = ItemAdapter.get_json_schema(TypedDictItemRecursive)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {"child": {"type": "object"}},
            "required": ["child"],
        }
        check_schemas(actual, expected)

    def test_json_schema_not_required(self):
        class TypedDictItemNotRequired(TypedDict):
            required: int
            optional: NotRequired[Annotated[str, {"json_schema_extra": {"minLength": 2}}]]
            unannotated: NotRequired[float]

        assert get_field_meta_from_class(TypedDictItemNotRequired, "optional") == {
            "json_schema_extra": {"minLength": 2}
        }
        actual = ItemAdapter.get_json_schema(TypedDictItemNotRequired)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "required": {"type": "integer"},
                "optional": {"minLength": 2, "type": "string"},
                "unannotated": {"type": "number"},
            },
            "required": ["required"],
        }
        check_schemas(actual, expected)

    def test_json_schema_required(self):
        """Required and NotRequired are missing from __required_keys__ and
        __optional_keys__ when annotations are postponed, so requiredness is
        read from the field type hints as well."""

        class TypedDictItemRequired(TypedDict, total=False):
            required: Required[int]
            optional: str

        actual = ItemAdapter.get_json_schema(TypedDictItemRequired)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "required": {"type": "integer"},
                "optional": {"type": "string"},
            },
            "required": ["required"],
        }
        check_schemas(actual, expected)


class TestTypedDictTypeHint:
    def test_qualifiers_in_any_order(self):
        class TypedDictItemQualifiers(TypedDict, total=False):
            required: Annotated[Required[int], {"json_schema_extra": {"minimum": 0}}]
            optional: Annotated[NotRequired[str], {"json_schema_extra": {"minLength": 2}}]

        assert get_field_meta_from_class(TypedDictItemQualifiers, "required") == {
            "json_schema_extra": {"minimum": 0}
        }
        actual = ItemAdapter.get_json_schema(TypedDictItemQualifiers)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "required": {"minimum": 0, "type": "integer"},
                "optional": {"minLength": 2, "type": "string"},
            },
            "required": ["required"],
        }
        check_schemas(actual, expected)

    def test_annotated_inside_qualifier_inside_annotated(self):
        class TypedDictItemRepeatedAnnotated(TypedDict):
            value: Annotated[
                Required[Annotated[int, {"json_schema_extra": {"minimum": 1}}]],
                {"json_schema_extra": {"minimum": 0}},
            ]

        # The outermost metadata wins.
        assert get_field_meta_from_class(TypedDictItemRepeatedAnnotated, "value") == {
            "json_schema_extra": {"minimum": 0}
        }
        actual = ItemAdapter.get_json_schema(TypedDictItemRepeatedAnnotated)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {"value": {"minimum": 0, "type": "integer"}},
            "required": ["value"],
        }
        check_schemas(actual, expected)

    def test_nested_annotated(self):
        class TypedDictItemNestedAnnotated(TypedDict):
            values: list[Annotated[int, {"json_schema_extra": {"minimum": 0}}]]

        assert get_field_meta_from_class(TypedDictItemNestedAnnotated, "values") == {}
        actual = ItemAdapter.get_json_schema(TypedDictItemNestedAnnotated)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {"values": {"type": "array", "items": {"type": "integer"}}},
            "required": ["values"],
        }
        check_schemas(actual, expected)

    def test_get_field_names_from_class_unresolvable(self):
        class TypedDictItemUnresolvable(TypedDict):
            price: Decimal

        assert ItemAdapter.get_field_names_from_class(TypedDictItemUnresolvable) == ["price"]

    @pytest.mark.skipif(not typing_extensions, reason="typing_extensions module is not available")
    def test_typing_extensions(self):
        class TypedDictItemTypingExtensions(typing_extensions.TypedDict):
            name: typing_extensions.ReadOnly[Annotated[str, {"json_schema_extra": {"x": 1}}]]
            value: NotRequired[typing_extensions.ReadOnly[int]]

        assert ItemAdapter.is_item_class(TypedDictItemTypingExtensions)
        assert ItemAdapter.get_field_names_from_class(TypedDictItemTypingExtensions) == [
            "name",
            "value",
        ]
        assert get_field_meta_from_class(TypedDictItemTypingExtensions, "name") == {
            "json_schema_extra": {"x": 1}
        }
        actual = ItemAdapter.get_json_schema(TypedDictItemTypingExtensions)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "name": {"x": 1, "type": "string"},
                "value": {"type": "integer"},
            },
            "required": ["name"],
        }
        check_schemas(actual, expected)

    def test_typing_extensions_import_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with monkeypatch.context() as m, clear_itemadapter_imports():
            m.setattr("builtins.__import__", make_mock_import("typing_extensions"))
            import itemadapter.adapter

            names = itemadapter.adapter.ItemAdapter.get_field_names_from_class(TypedDictItem)
            assert names == ["name", "value"]


class TestTypedDictCrossNesting:
    def test_typed_dict_in_dataclass(self):
        from dataclasses import dataclass

        @dataclass
        class DataClassItemTypedDictNested:
            nested: TypedDictItem

        actual = ItemAdapter.get_json_schema(DataClassItemTypedDictNested)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "nested": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": {"type": "string", "description": "Display name"},
                        "value": {"minimum": 0, "type": "integer"},
                    },
                    "required": ["name", "value"],
                }
            },
            "required": ["nested"],
        }
        check_schemas(actual, expected)

    def test_optional_typed_dict(self):
        actual = ItemAdapter.get_json_schema(TypedDictItemOptionalNested)
        expected = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "nested": {
                    "anyOf": [
                        {"type": "null"},
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "name": {"type": "string", "description": "Display name"},
                                "value": {"minimum": 0, "type": "integer"},
                            },
                            "required": ["name", "value"],
                        },
                    ]
                }
            },
            "required": ["nested"],
        }
        check_schemas(actual, expected)
