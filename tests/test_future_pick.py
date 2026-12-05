"""while25.future()'s pure half (2026-10-24): which contract "front", "next"
or a named month means among a root's live contracts. The platform is not
involved: these are the rules alone."""
import pytest

from while25 import While25Error
from while25.future_pick import parse_expiry, pick


def _c(key, symbol, month):
    return {"key": key, "symbol": symbol, "month": month}


MNQ = [
    _c("FUT:US:MNQ:202612", "MNQZ6", "2026-12"),
    _c("FUT:US:MNQ:202703", "MNQH7", "2027-03"),
    _c("FUT:US:MNQ:202706", "MNQM7", "2027-06"),
]


# ---- reading what was asked ----

@pytest.mark.parametrize("text,spec", [
    (None, "front"), ("front", "front"), (" FRONT ", "front"), ("next", "next"),
    ("2027-03", "2027-03"), ("202703", "2027-03"),
])
def test_it_reads_front_next_and_a_month(text, spec):
    assert parse_expiry(text) == spec


@pytest.mark.parametrize("bad", ["", "2027-13", "2027-3", "H7", "26th", "2027-03-19", 3])
def test_anything_else_is_the_authors_mistake(bad):
    with pytest.raises(ValueError):
        parse_expiry(bad)


# ---- front ----

def test_front_is_the_contract_the_line_is_on():
    assert pick("front", MNQ, "FUT:US:MNQ:202703", True, "MNQ")["symbol"] == "MNQH7"


def test_no_line_means_no_front_never_a_guessed_one():
    with pytest.raises(While25Error) as e:
        pick("front", MNQ, "", False, "MNQ")
    assert e.value.code == "NO_FRONT"
    assert "2026-12" in str(e.value), "it names the months that can be asked for"


def test_a_front_the_listing_lacks_is_refused():
    with pytest.raises(While25Error) as e:
        pick("front", MNQ, "FUT:US:MNQ:202609", True, "MNQ")
    assert e.value.code == "NOT_LISTED"


# ---- next ----

def test_next_is_the_first_later_month_after_the_front():
    assert pick("next", MNQ, "FUT:US:MNQ:202612", True, "MNQ")["symbol"] == "MNQH7"


def test_next_skips_another_contract_of_the_fronts_own_month():
    weekly = MNQ[:1] + [_c("FUT:US:MNQ:20261218", "MNQW", "2026-12")] + MNQ[1:]
    assert pick("next", weekly, "FUT:US:MNQ:202612", True, "MNQ")["symbol"] == "MNQH7"


def test_no_later_contract_is_no_next():
    with pytest.raises(While25Error) as e:
        pick("next", MNQ, "FUT:US:MNQ:202706", True, "MNQ")
    assert e.value.code == "NO_NEXT"


def test_next_needs_the_line_too():
    with pytest.raises(While25Error) as e:
        pick("next", MNQ, "", False, "MNQ")
    assert e.value.code == "NO_FRONT"


# ---- a named month ----

def test_a_month_is_that_months_contract_whatever_the_line():
    assert pick("2027-06", MNQ, "", False, "MNQ")["key"] == "FUT:US:MNQ:202706"


def test_a_month_not_listed_names_the_listed_ones():
    with pytest.raises(While25Error) as e:
        pick("2027-09", MNQ, "", False, "MNQ")
    assert e.value.code == "NOT_LISTED"
    assert "2026-12, 2027-03, 2027-06" in str(e.value)


def test_two_contracts_in_one_month_are_never_chosen_between():
    two = MNQ + [_c("FUT:US:MNQ:20270618", "MNQW", "2027-06")]
    with pytest.raises(While25Error) as e:
        pick("2027-06", two, "", False, "MNQ")
    assert e.value.code == "AMBIGUOUS_MONTH"
