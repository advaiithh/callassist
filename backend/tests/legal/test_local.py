"""The local-office directory and finder: water complaints go to the right local office."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from legal.local import (
    SERVICE_KEYWORDS,
    Area,
    Channel,
    LocalOffice,
    detect_service,
    find_local_office,
    load_local_offices,
)


class TestDirectory:
    def test_every_entry_is_sourced_and_marked_unverified(self) -> None:
        offices = load_local_offices()

        assert len(offices) >= 5
        assert len({office.id for office in offices}) == len(offices)
        for office in offices:
            assert office.sources
            assert office.verified is False  # until the owner checks each number

    def test_cities_that_share_pin_codes_match_by_name_only(self) -> None:
        # Pimpri-Chinchwad and Bidhannagar share Pune's and Kolkata's PIN codes.
        offices = {office.id: office for office in load_local_offices()}
        for office_id in ("pune-pmc-water", "kolkata-kmc-water"):
            area = offices[office_id].area
            assert area.names
            assert not area.pin_prefixes
            assert not area.pin_ranges

    def test_every_kind_of_area_is_present(self) -> None:
        kinds = {office.area.kind for office in load_local_offices()}
        assert kinds == {"city", "state", "state_rural"}


class TestDetectService:
    @pytest.mark.parametrize(
        "text",
        [
            "No water since morning",
            "सुबह से पानी नहीं आया",
            "காலையிலிருந்து தண்ணீர் வரவில்லை",
            "সকাল থেকে পানি নেই",
            "सकाळपासून पाणी नाही",
            "ನೀರು ಬರುತ್ತಿಲ್ಲ",
        ],
    )
    def test_water_in_every_script(self, text: str) -> None:
        assert detect_service([text]) == "water"

    def test_other_problems_are_not_local_services(self) -> None:
        assert detect_service(["My pension stopped in March."]) is None
        assert detect_service([]) is None

    def test_every_keyword_is_lower_case_or_unicameral(self) -> None:
        keywords = SERVICE_KEYWORDS["water"]
        assert all(keyword == keyword.casefold() for keyword in keywords)


class TestFindLocalOffice:
    @pytest.mark.parametrize(
        ("pin", "office_id"),
        [
            ("110001", "delhi-jal-board"),
            ("400050", "mumbai-bmc-water"),
            ("560034", "bengaluru-bwssb"),
            ("600028", "chennai-cmwssb"),
            ("226010", "lucknow-municipal-corporation"),
            ("500032", "hyderabad-hmwssb"),
            ("380015", "ahmedabad-amc"),
            ("395007", "surat-smc"),
            ("440010", "nagpur-ocw"),
            ("160017", "chandigarh-mc"),
            ("800001", "patna-municipal-corporation"),
        ],
    )
    def test_pin_codes_pick_the_city(self, pin: str, office_id: str) -> None:
        match = find_local_office("water", pin_code=pin)

        assert match is not None
        assert match.office.id == office_id
        assert match.matched_by == "pin"

    def test_a_pin_outside_the_city_range_is_not_the_city(self) -> None:
        # 400601 is Thane: next to Mumbai, but not BMC.
        assert find_local_office("water", pin_code="400601") is None

    def test_a_named_place_when_the_pin_is_unknown(self) -> None:
        match = find_local_office("water", pin_code="411001", places=["Andheri East, Mumbai"])

        assert match is not None
        assert match.office.id == "mumbai-bmc-water"
        assert match.matched_by == "place"

    def test_multi_word_names_match_whole_words(self) -> None:
        match = find_local_office("water", places=["Lajpat Nagar, New Delhi"])
        assert match is not None
        assert match.office.id == "delhi-jal-board"
        assert find_local_office("water", places=["Delhiwala Street"]) is None

    def test_the_state_rural_line_is_the_last_resort(self) -> None:
        match = find_local_office("water", places=["Gaya"], state="bihar")

        assert match is not None
        assert match.office.id == "bihar-phed-rural"
        assert match.matched_by == "state"

    @pytest.mark.parametrize("pin", ["", "12345", "0110001", "abcdef", None])
    def test_malformed_pins_are_ignored(self, pin: str | None) -> None:
        assert find_local_office("water", pin_code=pin) is None

    @pytest.mark.parametrize(
        ("pin", "office_id"),
        [
            ("682016", "kerala-water-authority"),
            ("695001", "kerala-water-authority"),
            ("302001", "rajasthan-phed"),
            ("452001", "madhya-pradesh-urban-water"),
        ],
    )
    def test_statewide_services_by_pin(self, pin: str, office_id: str) -> None:
        match = find_local_office("water", pin_code=pin)

        assert match is not None
        assert match.office.id == office_id
        assert match.matched_by == "pin"

    def test_lakshadweep_is_not_kerala(self) -> None:
        # 6825xx is Lakshadweep, inside Kerala's postal range but not served by KWA.
        assert find_local_office("water", pin_code="682555") is None

    def test_pune_and_kolkata_by_name(self) -> None:
        assert find_local_office("water", pin_code="411001") is None
        pune = find_local_office("water", places=["Koregaon Park, Pune"])
        assert pune is not None
        assert pune.office.id == "pune-pmc-water"

    def test_a_city_beats_its_state_and_a_state_beats_its_villages(self) -> None:
        town = find_local_office("water", places=["Kozhikode"])
        assert town is not None
        assert town.office.id == "kerala-water-authority"
        assert town.matched_by == "place"
        statewide = find_local_office("water", state="Kerala")
        assert statewide is not None
        assert statewide.office.id == "kerala-water-authority"
        assert statewide.matched_by == "state"

    def test_nothing_known(self) -> None:
        assert find_local_office("water", places=["Shillong"], state="Meghalaya") is None


CITY: dict[str, Any] = {
    "kind": "city",
    "state": "Kerala",
    "names": ["Kochi"],
    "pin_prefixes": ["682"],
    "pin_ranges": [],
}


class TestValidation:
    @pytest.mark.parametrize(
        ("channel", "message"),
        [
            ({"kind": "phone", "value": "1916-A", "label": "x"}, "digits only"),
            ({"kind": "website", "value": "http://x.example", "label": "x"}, "https://"),
            ({"kind": "email", "value": "not-an-email", "label": "x"}, "@"),
        ],
    )
    def test_channels_are_well_formed(self, channel: dict[str, str], message: str) -> None:
        with pytest.raises(ValidationError, match=message):
            Channel.model_validate(channel)

    def test_a_valid_email_channel(self) -> None:
        channel = Channel(kind="email", value="complaints@city.example", label="Complaints")
        assert channel.value.endswith(".example")

    def test_a_city_needs_names_but_pins_are_optional(self) -> None:
        assert Area.model_validate({**CITY, "pin_prefixes": []}).names == ("Kochi",)
        with pytest.raises(ValidationError, match="a city needs its names"):
            Area.model_validate({**CITY, "names": []})

    def test_a_statewide_service_needs_pins_or_towns(self) -> None:
        empty = {**CITY, "kind": "state", "names": [], "pin_prefixes": []}
        with pytest.raises(ValidationError, match="PIN codes or its towns"):
            Area.model_validate(empty)
        assert Area.model_validate({**empty, "pin_prefixes": ["68"]}).covers_pin(682016)

    def test_states_use_canonical_names(self) -> None:
        with pytest.raises(ValidationError, match="canonical name"):
            Area.model_validate({**CITY, "state": "kerala"})

    def test_an_office_needs_a_source(self) -> None:
        with pytest.raises(ValidationError):
            LocalOffice.model_validate(
                {
                    "id": "kochi-water",
                    "service": "water",
                    "name": "Kerala Water Authority",
                    "area": CITY,
                    "channels": [{"kind": "phone", "value": "1916", "label": "Helpline"}],
                    "sources": [],
                    "source_kind": "secondary",
                    "verified": False,
                }
            )

    def test_pin_ranges_and_prefixes(self) -> None:
        area = Area.model_validate({**CITY, "pin_prefixes": [], "pin_ranges": [[682001, 682030]]})
        assert area.covers_pin(682016)
        assert not area.covers_pin(682031)
