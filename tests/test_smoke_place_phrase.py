"""A place phrase after the subject ("in the boys' room") must not hide the thing that is smoking."""
import pytest

from cael_unified import general_answer


def urgent(text):
    return general_answer.urgent_check([dict(role='user', content=text)], dict(route='x', response=''))


@pytest.mark.parametrize('text', [
    "The heater in the boys' room is smoking.",
    'The heater in the boys room is smoking.',
    "Help, the fan in the girls' room is smoking!",
    "The router in my parents' study is smoking.",
    'The toaster on the counter is smoking.',
    'The cord behind the TV is smoking.',
])
def test_device_with_a_place_phrase_is_urgent(text):
    assert urgent(text)


@pytest.mark.parametrize('text', [
    'The brisket in the smoker is smoking nicely.',
    'My uncle in the garden is smoking a cigar.',
    'The salmon on the rack has been smoking for hours.',
])
def test_food_or_person_with_a_place_phrase_is_not(text):
    assert not urgent(text)
