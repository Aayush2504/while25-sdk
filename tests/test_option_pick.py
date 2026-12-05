"""while25.option()'s pure half (2026-10-24): what an author writes, and how
the expiry and the strike are chosen from the lists the platform answers with.

The strike rules are the Options Builder's, and these pin them: ATM is the
listed strike nearest the money with a tie going to the HIGHER strike; ATM+N
is N strikes higher and ATM-N N strikes lower, for calls and puts alike; a
step is one listed strike; a price must be listed, never rounded onto a
neighbour; a money beyond the listed strikes is no ATM at all.
"""
from datetime import date, datetime
from decimal import Decimal

import pytest

from while25 import While25Error
from while25 import option_pick as op


# ---- what the author writes ----

@pytest.mark.parametrize("text,letter", [
    ("CALL", "C"), ("call", "C"), ("C", "C"), ("CE", "C"), (" ce ", "C"),
    ("PUT", "P"), ("p", "P"), ("PE", "P"),
])
def test_a_right_reads_as_call_or_put(text, letter):
    assert op.parse_right(text) == letter


@pytest.mark.parametrize("bad", ["", None, "X", "CALLS", "straddle"])
def test_anything_else_is_not_a_right(bad):
    with pytest.raises(ValueError):
        op.parse_right(bad)


@pytest.mark.parametrize("text,offset", [
    ("ATM", 0), ("atm", 0), ("ATM+2", 2), ("ATM-2", -2), ("ATM + 3", 3), ("atm-10", -10),
])
def test_an_atm_strike_reads_as_steps_from_the_money(text, offset):
    spec = op.parse_strike(text)
    assert spec.offset == offset and spec.price is None


@pytest.mark.parametrize("value,price", [
    ("5000", Decimal("5000")), ("152.5", Decimal("152.5")), (230, Decimal("230")),
    (152.5, Decimal("152.5")), (Decimal("24500"), Decimal("24500")),
])
def test_a_price_reads_exactly(value, price):
    spec = op.parse_strike(value)
    assert spec.price == price and spec.offset is None


@pytest.mark.parametrize("bad", [True, 0, -5, "ATM+", "ATM*2", "near", float("nan"), None])
def test_anything_else_is_not_a_strike(bad):
    with pytest.raises(ValueError):
        op.parse_strike(bad)


def test_settlement_defaults_to_the_close():
    assert op.parse_settlement(None) == "pm"
    assert op.parse_settlement("") == "pm"
    assert op.parse_settlement("AM") == "am"
    with pytest.raises(ValueError):
        op.parse_settlement("noon")


def test_atm_defaults_to_the_option_prices():
    assert op.parse_atm_from(None) == "options"
    assert op.parse_atm_from("SPOT") == "spot"
    with pytest.raises(ValueError):
        op.parse_atm_from("forward")


# ---- the date an expiry names ----

def test_a_day_of_the_month_is_the_next_date_that_falls_on_it():
    today = date(2026, 10, 24)
    assert op.target_date("26th", today) == date(2026, 10, 26)
    assert op.target_date("26", today) == date(2026, 10, 26)
    assert op.target_date(26, today) == date(2026, 10, 26)
    assert op.target_date("24", today) == date(2026, 10, 24), "today counts"
    assert op.target_date("1st", today) == date(2026, 11, 1)


def test_a_month_without_the_day_is_passed():
    assert op.target_date("31st", date(2026, 11, 2)) == date(2026, 12, 31)
    assert op.target_date("30", date(2027, 2, 1)) == date(2027, 3, 30)


def test_a_date_is_that_date():
    today = date(2026, 10, 24)
    assert op.target_date("2026-11-20", today) == date(2026, 11, 20)
    assert op.target_date("20261120", today) == date(2026, 11, 20)
    assert op.target_date(date(2026, 11, 20), today) == date(2026, 11, 20)
    assert op.target_date(datetime(2026, 11, 20, 9, 30), today) == date(2026, 11, 20)


@pytest.mark.parametrize("bad", ["2026-02-30", "32", "0th", "next friday", True])
def test_anything_else_is_not_an_expiry(bad):
    with pytest.raises(ValueError):
        op.target_date(bad, date(2026, 10, 24))


# ---- which board a date reads ----

EXPIRIES = ["2026-10-23", "2026-10-30", "2026-11-20"]
MORNING = ["2026-11-20 AM"]


def test_the_plain_date_is_read_by_default():
    assert op.board_for(date(2026, 11, 20), "pm", EXPIRIES, MORNING, "SPX") == "2026-11-20"


def test_am_reads_the_morning_board_where_one_lists():
    assert op.board_for(date(2026, 11, 20), "am", EXPIRIES, MORNING, "SPX") == "2026-11-20 AM"


def test_am_on_a_date_with_one_kind_reads_the_plain_date_for_the_board_to_judge():
    # The plain date may itself be morning-settled; the board says (morning_settled).
    assert op.board_for(date(2026, 10, 30), "am", EXPIRIES, MORNING, "SPX") == "2026-10-30"


def test_a_date_with_no_expiry_names_the_nearest_that_have_one():
    with pytest.raises(While25Error) as e:
        op.board_for(date(2026, 10, 26), "pm", EXPIRIES, MORNING, "AAPL")
    assert e.value.code == "NO_EXPIRY"
    assert "2026-10-23 and 2026-10-30" in e.value.message


# ---- the strike ----

S = [Decimal(x) for x in ("220", "225", "230", "235", "240")]


def test_atm_is_the_strike_nearest_the_money():
    assert op.nearest_index(S, Decimal("231.4")) == 2
    assert op.nearest_index(S, Decimal("233.1")) == 3


def test_a_tie_goes_to_the_higher_strike():
    assert op.nearest_index(S, Decimal("232.5")) == 3


def test_atm_plus_n_is_n_strikes_higher_for_calls_and_puts_alike():
    money = Decimal("230.2")
    assert S[op.pick_strike_index(S, op.parse_strike("ATM"), money)] == Decimal("230")
    assert S[op.pick_strike_index(S, op.parse_strike("ATM+2"), money)] == Decimal("240")
    assert S[op.pick_strike_index(S, op.parse_strike("ATM-2"), money)] == Decimal("220")


def test_a_step_is_one_listed_strike_not_a_price_distance():
    uneven = [Decimal(x) for x in ("100", "150", "155", "160", "200")]
    assert uneven[op.pick_strike_index(uneven, op.parse_strike("ATM+1"), Decimal("155"))] \
        == Decimal("160")
    assert uneven[op.pick_strike_index(uneven, op.parse_strike("ATM+2"), Decimal("155"))] \
        == Decimal("200")


def test_running_off_the_list_is_refused_never_clamped():
    with pytest.raises(While25Error) as e:
        op.pick_strike_index(S, op.parse_strike("ATM+3"), Decimal("230"))
    assert e.value.code == "OFF_THE_LIST"


def test_a_money_beyond_the_listed_strikes_is_no_atm():
    with pytest.raises(While25Error) as e:
        op.pick_strike_index(S, op.parse_strike("ATM"), Decimal("260"))
    assert e.value.code == "OFF_THE_LIST"
    # Half a step past the end still belongs to the end strike.
    assert op.pick_strike_index(S, op.parse_strike("ATM"), Decimal("242")) == 4


def test_a_listed_price_is_that_strike():
    assert op.pick_strike_index(S, op.parse_strike("235"), None) == 3
    assert op.pick_strike_index(S, op.parse_strike("235.00"), None) == 3


def test_an_unlisted_price_is_refused_naming_the_nearest_never_rounded():
    with pytest.raises(While25Error) as e:
        op.pick_strike_index(S, op.parse_strike("232"), None)
    assert e.value.code == "NO_STRIKE"
    assert "230 and 235" in e.value.message


def test_counting_from_the_money_needs_a_money():
    with pytest.raises(While25Error) as e:
        op.pick_strike_index(S, op.parse_strike("ATM"), None)
    assert e.value.code == "NO_PRICE"
