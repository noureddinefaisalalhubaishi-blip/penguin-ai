"""The shared constants are present, sane and immutable."""

import pytest

import core
from core import constants


def test_versions_are_text():
    assert isinstance(constants.CORE_VERSION, str)
    assert constants.CORE_VERSION.count(".") == 2
    assert constants.API_VERSION == "v1"
    assert core.CORE_VERSION == constants.CORE_VERSION


@pytest.mark.parametrize(
    "name",
    [
        "DEFAULT_PAGE_SIZE",
        "MAX_PAGE_SIZE",
        "MAX_MESSAGE_LENGTH",
        "MAX_TITLE_LENGTH",
        "MAX_GOAL_LENGTH",
        "MAX_ROUTE_LENGTH",
        "MAX_LABEL_LENGTH",
        "MAX_ERROR_DETAILS",
        "MAX_CONTEXT_METADATA",
        "MAX_EVENT_PAYLOAD_BYTES",
        "MAX_SUBSCRIBERS_PER_KIND",
        "ID_TOKEN_BYTES",
    ],
)
def test_every_limit_is_a_positive_integer(name):
    value = getattr(constants, name)
    assert isinstance(value, int)
    assert value > 0


def test_the_page_size_fits_inside_the_maximum():
    assert constants.DEFAULT_PAGE_SIZE <= constants.MAX_PAGE_SIZE


def test_the_id_prefixes_are_known_kinds():
    assert set(constants.ID_PREFIXES) == {
        "conversation",
        "task",
        "approval",
        "event",
        "request",
    }
    assert len(set(constants.ID_PREFIXES.values())) == len(constants.ID_PREFIXES)


def test_the_id_prefixes_cannot_be_changed():
    with pytest.raises(TypeError):
        constants.ID_PREFIXES["task"] = "other"  # type: ignore[index]


def test_the_token_size_matches_the_id_format():
    assert constants.ID_TOKEN_BYTES == 8
