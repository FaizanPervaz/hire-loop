"""arch: a box is the phone's country when MOST choices are dial codes; one name no table knows does not switch it off."""
import pytest
from hireloop import countries

ODD = [("Kosovo", "+383"), ("Myanmar (Burma)", "+95"), ("Cote d'Ivoire", "+225"), ("Curaçao", "+599"), ("Åland Islands", "+358"),
       ("Guernsey", "+44"), ("Congo (DRC)", "+243"), ("Macedonia (FYROM)", "+389"), ("American Samoa", "+1 684")]
WORLD = [(countries.country_name(code), f"+{200 + n}") for n, code in enumerate(sorted(countries.CODES))] + ODD


@pytest.mark.parametrize("shape", ["{c} {n}", "{n} {c}", "{n} ({c})", "({c}) {n}", "\U0001F1F5\U0001F1F0 {n} {c}", "{c} - {n}", "{c}"])
def test_the_list_of_the_whole_world_is_one_in_every_spelling(shape):
    assert countries.dial_list(["Select"] + [shape.format(n=name, c=code) for name, code in WORLD])


@pytest.mark.parametrize("labels", [
    ["+5 years", "+3 years", "+1 year"], ["+10% bonus", "+5% bonus"], ["UTC +5 Pakistan", "UTC +1 Germany"],
    ["UTC +5", "UTC +1"], ["GMT+1", "GMT+5"], ["United States", "Pakistan"], ["Yes", "No"], ["1+", "2+", "5+"],
    ["+1 guest", "+2 guests"], ["C++", "C"], [],
])
def test_other_lists_with_a_plus_are_none(labels):
    assert not countries.dial_list(labels)
