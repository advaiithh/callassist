"""Tests for the safe template renderer and the five templates."""

from __future__ import annotations

import pytest

from legal.render import TEMPLATE_NAMES, TemplateError, TemplateName, numbered, render, slots

REQUIRED_TEXT: dict[TemplateName, str] = {
    "rti_6_1": "Section 6(1)",
    "rti_19_1": "Section 19(1)",
    "rti_19_3": "Section 19(3)",
    "cpgrams_grievance": "Description of the grievance",
    "cpgrams_appeal": "Nodal Appellate Authority",
    "local_complaint": "Respected Sir/Madam",
}


def sample_values(name: TemplateName) -> dict[str, str]:
    return {slot: f"<{slot}>" for slot in slots(name)}


@pytest.mark.parametrize("name", TEMPLATE_NAMES)
def test_every_template_renders_completely(name: TemplateName) -> None:
    text = render(name, sample_values(name))

    assert "{{" not in text
    assert "}}" not in text
    assert REQUIRED_TEXT[name] in text
    for slot in slots(name):
        assert f"<{slot}>" in text


@pytest.mark.parametrize("name", TEMPLATE_NAMES)
def test_templates_identify_the_applicant(name: TemplateName) -> None:
    assert {"applicant_name", "applicant_address", "date"} <= slots(name)


def test_rti_application_cites_6_2_and_6_3() -> None:
    text = render("rti_6_1", sample_values("rti_6_1"))

    assert "Section 6(2)" in text
    assert "Section 6(3)" in text


def test_missing_slots_fail_loudly() -> None:
    values = sample_values("rti_6_1")
    del values["applicant_name"]

    with pytest.raises(TemplateError, match="applicant_name"):
        render("rti_6_1", values)


def test_unknown_slots_fail_loudly() -> None:
    with pytest.raises(TemplateError, match="applicant_nmae"):
        render("rti_6_1", {**sample_values("rti_6_1"), "applicant_nmae": "typo"})


def test_values_are_never_expanded() -> None:
    values = {**sample_values("rti_6_1"), "applicant_name": "{{authority}} }}x{{"}

    text = render("rti_6_1", values)

    assert "{{" not in text
    assert "}}" not in text
    assert "{ {authority} }" in text


def test_numbered_items() -> None:
    assert numbered(["  copies of   notings ", "", "   ", "dates of orders"]) == (
        "1. copies of notings\n2. dates of orders"
    )
    assert numbered([]) == ""
