"""Tests for channel routing, including its two hard invariants."""

from __future__ import annotations

from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from legal.data import load_states
from legal.router import (
    Channel,
    ExclusionReason,
    GovernmentLevel,
    RequestType,
    RouteRequest,
    route,
)


@pytest.mark.parametrize(
    ("request_", "channel"),
    [
        (RouteRequest("grievance", "central"), Channel.CPGRAMS),
        (RouteRequest("cpgrams_appeal", "central"), Channel.CPGRAMS),
        (RouteRequest("grievance", "unknown"), Channel.CPGRAMS),
        (RouteRequest("grievance", "state", "Rajasthan"), Channel.STATE_GRIEVANCE),
        (RouteRequest("grievance", "state", "Kerala"), Channel.CPGRAMS),
        (RouteRequest("grievance", "state", None), Channel.CPGRAMS),
        (RouteRequest("rti_application", "central"), Channel.RTI_ONLINE),
        (RouteRequest("first_appeal", "central"), Channel.RTI_ONLINE),
        (RouteRequest("rti_application", "state", "maharashtra"), Channel.STATE_RTI),
        (RouteRequest("rti_application", "state", "Tamil Nadu"), Channel.STATE_RTI),
        (RouteRequest("rti_application", "state", None), Channel.STATE_RTI),
        (RouteRequest("second_appeal", "central"), Channel.CIC),
        (RouteRequest("second_appeal", "unknown"), Channel.CIC),
        (RouteRequest("second_appeal", "state", "Gujarat"), Channel.SIC),
        (RouteRequest("second_appeal", "state", None), Channel.SIC),
        (RouteRequest("second_appeal", "state", "Delhi"), Channel.CIC),
        (RouteRequest("excluded", exclusion_reason="court"), Channel.LEGAL_AID),
        (RouteRequest("excluded"), Channel.LEGAL_AID),
        (RouteRequest("grievance", "central", exclusion_reason="religious"), Channel.LEGAL_AID),
        (RouteRequest("grievance", exclusion_reason="service_matter"), Channel.DEPARTMENTAL),
        (RouteRequest("grievance", "central", exclusion_reason="rti"), Channel.RTI_ONLINE),
    ],
)
def test_routing_table(request_: RouteRequest, channel: Channel) -> None:
    assert route(request_).channel is channel


def test_state_portal_routes_carry_the_portal_and_stay_unconfirmed() -> None:
    result = route(RouteRequest("grievance", "state", "Rajasthan"))

    assert result.portal_url == "https://sampark.rajasthan.gov.in"
    assert result.confident is False


def test_state_without_rti_portal_means_post() -> None:
    result = route(RouteRequest("rti_application", "state", "Kerala"))

    assert result.portal_url is None
    assert "by post" in result.reason


def test_sic_names_the_commission() -> None:
    assert route(RouteRequest("second_appeal", "state", "Bihar")).body == (
        "Bihar State Information Commission"
    )


def test_unknown_level_is_never_confident() -> None:
    for kind in ("grievance", "rti_application", "second_appeal"):
        assert route(RouteRequest(kind, "unknown")).confident is False


def test_central_routes_are_confident_and_official() -> None:
    for kind, url in [
        ("grievance", "https://pgportal.gov.in"),
        ("rti_application", "https://rtionline.gov.in"),
        ("second_appeal", "https://dsscic.nic.in"),
    ]:
        result = route(RouteRequest(kind, "central"))  # type: ignore[arg-type]
        assert result.confident is True
        assert result.portal_url == url


requests = st.builds(
    RouteRequest,
    request_type=st.sampled_from(get_args(RequestType)),
    government_level=st.sampled_from(get_args(GovernmentLevel)),
    state=st.none() | st.sampled_from([state.name for state in load_states()]),
    exclusion_reason=st.none() | st.sampled_from(get_args(ExclusionReason)),
)


@given(requests)
def test_excluded_matters_never_go_to_cpgrams(request_: RouteRequest) -> None:
    excluded = request_.request_type == "excluded" or request_.exclusion_reason in (
        "court",
        "religious",
        "service_matter",
    )
    if excluded:
        assert route(request_).channel is not Channel.CPGRAMS


@given(requests)
def test_states_never_go_to_the_cic(request_: RouteRequest) -> None:
    result = route(request_)
    states_with_commission = {state.name for state in load_states() if state.has_own_commission}
    if request_.government_level == "state" and request_.state in states_with_commission:
        assert result.channel is not Channel.CIC
