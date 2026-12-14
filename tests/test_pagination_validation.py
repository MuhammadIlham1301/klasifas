"""Kontrak validasi paginasi lintas endpoint: hanya digit ASCII positif."""
import pytest

from app.services.audit_service import parse_and_validate_audit_filter_params
from app.services.chat_log_service import parse_admin_chat_log_filters
from app.services.complaint_service import (
    parse_and_validate_filter_params,
    parse_and_validate_technician_filter_params,
)
from app.services.faq_service import parse_admin_faq_filters


def _faq_parser(raw_params):
    return parse_admin_faq_filters(raw_params, [])


def _chat_log_parser(raw_params):
    return parse_admin_chat_log_filters(raw_params, [])


PARSERS = [
    pytest.param(parse_and_validate_filter_params, id="admin"),
    pytest.param(parse_and_validate_audit_filter_params, id="audit"),
    pytest.param(parse_and_validate_technician_filter_params, id="technician"),
    pytest.param(_faq_parser, id="faq"),
    pytest.param(_chat_log_parser, id="chat_log"),
]

INVALID_VALUES = ["\u00b2", "+1", "1_0", "-1", "1e2", "9" * 5000]


@pytest.mark.parametrize("parser", PARSERS)
@pytest.mark.parametrize("value", INVALID_VALUES)
def test_invalid_page_rejected(parser, value):
    validated, errors = parser({"page": value})

    assert validated is None
    assert "page" in errors


@pytest.mark.parametrize("parser", PARSERS)
@pytest.mark.parametrize("value", INVALID_VALUES)
def test_invalid_per_page_rejected(parser, value):
    validated, errors = parser({"per_page": value})

    assert validated is None
    assert "per_page" in errors
