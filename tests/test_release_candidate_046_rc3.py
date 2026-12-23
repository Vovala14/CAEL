"""Authored compound-turn tests separate from the withheld release holdout."""
import re
import pytest

from test_reply_completion import chat, converse


@pytest.mark.parametrize('verb', ['Pick Oak or Ash and write an invite', 'Choose between Oak and Ash, and draft an invitation'])
def test_choice_and_draft_fully_specified(chat, verb):
    prompt = ('Oak costs $38. Ash costs $80. My budget is $50. '
              'The rehearsal is on Saturday at 4 pm. ' + verb + ' with the chosen venue and time.')
    reply = converse(chat, [prompt])[-1]
    assert "I'd choose Oak" in reply['response']
    assert 'rehearsal at Oak on Saturday at 4 pm' in reply['response']
    assert '?' not in reply['response'] and 'sent' not in reply['response'].lower()


def test_choice_settled_while_missing_draft_time_is_filled_and_corrected(chat):
    replies = converse(chat, [
        'Oak costs $38. Ash costs $80. My budget is $50. The rehearsal is on Saturday. '
        'Pick Oak or Ash and write an invite including the time and chosen venue.',
        '4 pm.',
        'Actually, make it 5 pm.',
    ])
    first, second, third = (reply['response'] for reply in replies)
    assert "I'd choose Oak" in first and '[time]' in first and first.count('?') == 1
    assert 'rehearsal at Oak on Saturday at 4 pm' in second and "I'd choose" not in second
    assert 'rehearsal at Oak on Saturday at 5 pm' in third and '4 pm' not in third
    assert '?' not in second + third


def test_impossible_choice_does_not_block_independent_draft(chat):
    reply = converse(chat, ['Oak costs $70. Ash costs $80. My budget is $50. '
                            'The rehearsal is on Saturday at 4 pm. Pick Oak or Ash and write an invite.'])[-1]['response']
    assert 'Neither option' in reply and 'join us for the rehearsal on Saturday at 4 pm' in reply
    assert 'at Oak' not in reply and 'at Ash' not in reply and '?' not in reply


def test_required_venue_waits_for_upstream_price(chat):
    replies = converse(chat, ['Oak costs $70. Ash is an option. My budget is $50. The rehearsal is on Saturday at 4 pm. '
                              'Pick Oak or Ash and write an invite with the chosen venue.', 'Ash costs $40.'])
    assert '[venue]' in replies[0]['response'] and 'Ash' in replies[0]['response'].split('?')[0]
    assert replies[0]['response'].count('?') == 1
    assert "I'd choose Ash" in replies[1]['response'] and 'at Ash' in replies[1]['response']


def test_arithmetic_and_independent_draft_are_separate(chat):
    reply = converse(chat, ['Calculate 18 + 24. Draft a message to Eli saying the invoices are ready.'])[-1]['response']
    assert '42' in reply and 'Hi Eli, the invoices are ready.' in reply


def test_undefined_arithmetic_does_not_block_independent_draft(chat):
    reply = converse(chat, ['Calculate 18 / 0. Draft a message to Eli saying the invoices are ready.'])[-1]['response']
    assert 'undefined' in reply.lower() and 'Hi Eli, the invoices are ready.' in reply


def test_draft_with_result_depends_on_completed_calculation(chat):
    reply = converse(chat, ['Calculate 18 + 24 and draft a message to Eli saying the total is [result].'])[-1]['response']
    assert 'Hi Eli, the total is 42.' in reply and '[result]' not in reply


@pytest.mark.parametrize('opening', ['Plan a 20-minute study session.', 'Give me a study plan for 20 minutes.'])
def test_timed_plan_uses_current_budget_and_explains_it(chat, opening):
    replies = converse(chat, [opening, 'Actually, make it 35 minutes.', 'How do you know?'])
    def minutes(reply):
        return sum(int(value) for value in re.findall(r'\b(\d+) minutes:', reply['response']))
    assert minutes(replies[0]) == 20 and minutes(replies[1]) == 35
    assert '35 minutes' in replies[2]['response'] and '20 minutes' not in replies[2]['response']


def test_compound_calculation_explains_its_own_result(chat):
    replies = converse(chat, ['What is 3 times 5?', 'Calculate 19 + 24. Draft a message to Eli saying the invoices are ready.',
                              'How do you know?'])
    assert '19 + 24 = 43' in replies[-1]['response'] and '3 * 5' not in replies[-1]['response']
