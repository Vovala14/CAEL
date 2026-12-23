"""Pass 11: read the task and its edits as one record, change only what the user changed, and deliver the result.

The wordings here were written for the tests; none is copied from the sealed sets (fix11e/f/g).
"""
import pytest

from cael_unified import chat_record as cr, deliverable as D


def _edited(goal, *edits):
    ops = [op for e in edits for op in D.read_edit(goal, e)]
    return D.apply_edits(goal, ops)


@pytest.mark.parametrize('goal, edit, old, new', [
    ('Write a note to my neighbour asking to borrow a ladder on Saturday morning.', 'Make it Sunday afternoon.',
     'Saturday morning', 'Sunday afternoon'),
    ('Make a schedule for a club meeting from 6pm to 8pm.', 'It ends at 9pm now.', '8pm', '9pm'),
    ('Make a schedule for a club meeting from 6pm to 8pm.', 'Start at 7pm instead.', '6pm', '7pm'),
    ('Give me a 6-week plan to learn the guitar, 20 minutes a day.', 'Make it 4 weeks.', '6-week', '4-week'),
    ('Draft a message to the choir saying rehearsal is on the 3rd.', "It's moved to the 10th.", 'the 3rd', 'the 10th'),
])
def test_only_the_changed_value_changes(goal, edit, old, new):
    new_goal, _ = _edited(goal, edit)
    assert new in new_goal and old not in new_goal
    assert new_goal.replace(new, old) == goal                # everything else stays as the user wrote it


def test_less_formal_is_the_opposite_tone():
    ops = D.read_edit('Write an apology to my friend Sam for being late.', 'Less formal.')
    assert ('tone', 'casual') in ops


@pytest.mark.parametrize('goal, edits, must, must_not', [
    ('Write a thank-you note to my uncle Theo for the books.', ['Sign it from Ava.'], ['Theo', 'books', 'Ava'], ['[Your name]']),
    ('Write a message to my landlord saying the boiler is leaking.', ['Also ask when someone can come.', 'Shorter.'],
     ['boiler', 'when someone can come'], ['Kind regards']),
    ('Write a note to my son\'s coach, Mr. Diaz, saying Leo will miss practice on Monday.', ['Change Monday to Tuesday.'],
     ['Mr. Diaz', 'Leo', 'Tuesday'], ['Monday', "'s coach"]),
    ('Write a short toast for my brother\'s wedding.', ["His wife's name is Ana."], ['Ana', 'glasses'], []),
])
def test_revised_draft_is_delivered(goal, edits, must, must_not):
    new_goal, ops = _edited(goal, *edits)
    text = D.draft(new_goal, ops)
    assert text and not D.FAILED.search(text)
    for word in must:
        assert word in text, (word, text)
    for word in must_not:
        assert word not in text, (word, text)


def test_one_missing_detail_finishes_the_draft_and_asks_once():
    text = D.draft("Write an invitation to Maya's leaving drinks on Thursday.", [])
    assert "Maya's leaving drinks" in text and 'Thursday' in text
    assert text.count('?') == 1 and 'time' in text.split('\n')[-1].casefold()


def test_timed_plan_fills_the_window_in_order():
    text = D._timeline('Plan an evening routine from 6pm to 9:30pm.')
    stamps = [D._clock_value(t)[0] for t in __import__('re').findall(r"\*\*(\d{1,2}(?::\d\d)?(?:am|pm))\*\*", text)]
    assert stamps[0] == 18 * 60 and stamps[-1] == 21 * 60 + 30 and stamps == sorted(stamps)


def test_out_of_order_times_are_not_a_plan():
    assert not D._fits_plan('Plan a party from 2pm to 5pm.', '1. **5pm**: arrive\n2. **2:30pm**: games\n3. **4pm**: cake')


def test_skipped_room_is_left_out_and_days_are_not_reused():
    text = D._cleaning('Make a cleaning schedule for a two-bedroom flat.', ['the bathroom'])
    days = [d for d in ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday') if f'**{d}**' in text]
    assert 'Bathroom' not in text and len(days) == len(set(days))


def test_food_exclusion_covers_what_is_made_of_it():
    banned = D.excluded_foods("We don't eat pork.")
    assert {'pork', 'bacon', 'ham'} <= banned


def test_loan_example_states_assumptions_and_asks_for_the_real_terms():
    text = D._loan_example('Show me $10,000.')
    assert 'assuming' in text and text.count('?') == 1
    exact = D._loan_example('$10,000 over 2 years at 6%.')
    assert '$443' in exact and '?' not in exact


def test_learning_plan_is_not_exam_revision():
    text = D._study_plan('Give me a 3-week plan to learn knitting, 10 minutes a day.', 3, 'week')
    assert 'knitting' in text and 'test' not in text.casefold() and '10 minutes a day' in text


def test_plan_echoing_the_request_is_not_delivered():
    tips = "Here's what helps with a 2-day trip to Vienna with the opera:\n\n- Pack light.\n- Book early."
    assert not D._delivers('plan', 'Plan a 2-day trip to Vienna with the opera.', tips)


def _decide(*turns):
    messages = []
    for i, turn in enumerate(turns):
        if i:
            messages.append(dict(role='assistant', content='Noted.'))
        messages.append(dict(role='user', content=turn))
    return cr.reply(messages)


def test_opening_hours_are_a_hard_limit_and_update_alone():
    first = _decide('Two cafes: Bloom is $8 and closes at 6pm; Ember is $11 and open until 10pm. I work there at 8pm. Which?')
    assert first and first['response'].startswith("I'd choose Ember")
    later = _decide('Two cafes: Bloom is $8 and closes at 6pm; Ember is $11 and open until 10pm. I work there at 8pm. Which?',
                    'Bloom now stays open until 9pm, and cheaper is better.')
    assert later and later['response'].startswith("I'd choose Bloom")

