import pytest

from ocr_to_epub.tools.spec import (
    TOOL_SPECS,
    ToolValidationError,
    page_selection,
    parse_page_range,
    validate_options,
)


def test_parse_page_range_variants() -> None:
    assert parse_page_range("all", 5) == [1, 2, 3, 4, 5]
    assert parse_page_range("", 3) == [1, 2, 3]
    assert parse_page_range("1-3,5", 6) == [1, 2, 3, 5]
    assert parse_page_range("4-", 5) == [4, 5]
    assert parse_page_range("2", 5) == [2]


@pytest.mark.parametrize("value", ["0", "3-2", "a-b", "1,,2"])
def test_parse_page_range_rejects_invalid(value: str) -> None:
    with pytest.raises(ToolValidationError):
        parse_page_range(value, 10)


def test_parse_page_range_rejects_overflow() -> None:
    with pytest.raises(ToolValidationError):
        parse_page_range("1-9", 5)


def test_page_selection_compresses_ranges() -> None:
    assert page_selection("all", 5) is None
    assert page_selection("1-3,5", 6) == "1-3,5"
    assert page_selection("2-4", 5) == "2-4"
    assert page_selection("1,3,5", 6) == "1,3,5"


def test_validate_options_applies_defaults() -> None:
    options = validate_options(TOOL_SPECS["rotate"], {})
    assert options["pages"] == "all"
    assert options["angle"] == "90"


def test_validate_options_rejects_unknown_field() -> None:
    with pytest.raises(ToolValidationError) as error:
        validate_options(TOOL_SPECS["compress"], {"unknown": True})
    assert error.value.code == "unknown_option"


def test_validate_options_rejects_invalid_enum() -> None:
    with pytest.raises(ToolValidationError) as error:
        validate_options(TOOL_SPECS["rotate"], {"angle": "45"})
    assert error.value.code == "invalid_option_value"


def test_validate_options_checks_rects() -> None:
    options = validate_options(
        TOOL_SPECS["watermark-remove"],
        {"confirm_authorized": True, "rects": [[1, 2, 30, 40]]},
    )
    assert options["rects"] == [[1.0, 2.0, 30.0, 40.0]]
    with pytest.raises(ToolValidationError) as error:
        validate_options(
            TOOL_SPECS["watermark-remove"],
            {"confirm_authorized": True, "rects": [[40, 2, 1, 40]]},
        )
    assert error.value.code == "invalid_rect"


def test_watermark_remove_requires_authorization() -> None:
    with pytest.raises(ToolValidationError) as error:
        validate_options(TOOL_SPECS["watermark-remove"], {})
    assert error.value.code == "authorization_required"
    with pytest.raises(ToolValidationError) as error:
        validate_options(TOOL_SPECS["watermark-remove"], {"confirm_authorized": False})
    assert error.value.code == "authorization_required"
