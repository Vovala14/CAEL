"""Evidence must support the answer that was accepted for the current turn."""
from dataclasses import replace

from cael_unified import message_tasks, request_reading
from test_reply_completion import chat, converse


def test_corrected_calculation_explains_current_evidence(chat):
    first, corrected, evidence = converse(chat, [
        'Each crate has 6 oranges. There are 42 oranges. How many crates?',
        'Actually 54 oranges, not 42.',
        'How do you know?',
    ])
    record = corrected['answer_record']
    assert record['supersedes'] == first['answer_record']['id']
    assert record['result'] == '9' and record['derivation']
    assert dict((item['value'], item['turn']) for item in record['evidence']['inputs']) == {'6': 0, '54': 2}
    assert '54' in evidence['response'] and '9' in evidence['response'] and '42' not in evidence['response']
    assert evidence['confidence_label'] == corrected['confidence_label'] == record['confidence_label']
    assert evidence['sources'] == record['sources']


def test_corrected_pickup_draft_cites_both_corrected_fields(chat):
    _, corrected, evidence = converse(chat, [
        'Tell Noor that pickup is on Friday at 5 pm at the north entrance.',
        'Actually, make it Thursday at 3. Write the message.',
        'How do you know?',
    ])
    assert 'Thursday at 3' in corrected['response'] and 'Friday' not in corrected['response'] and '5 pm' not in corrected['response']
    assert 'Thursday at 3' in evidence['response'] and 'north entrance' in evidence['response']
    facts = corrected['answer_record']['evidence']
    assert facts['day']['turn'] == facts['time']['turn'] == 2
    assert facts['recipient']['turn'] == 0
    assert 'Friday at 5 pm' in facts['message']['value'] and facts['message']['turn'] == 0
    assert evidence['confidence_label'] == corrected['confidence_label']


def test_unconfirmed_suggestion_keeps_original_plan_as_evidence(chat):
    _, draft, evidence = converse(chat, [
        'Tell Dan that pickup is on Monday at 2 pm by the side door.',
        'Maybe Wednesday at 4 pm would work. Write the message.',
        'How do you know?',
    ])
    assert 'Monday at 2 pm' in draft['response'] and 'Wednesday' not in draft['response']
    assert 'Monday at 2 pm' in evidence['response'] and 'Wednesday' not in evidence['response']
    assert draft['answer_record']['evidence']['day']['turn'] == 0
    assert draft['answer_record']['evidence']['time']['turn'] == 0
    unknown = converse(chat, ['How do you know?'])[-1]
    assert 'no evidence' in unknown['response'].lower() and unknown['sources'] == []


def test_draft_checker_uses_the_schedule_record_even_if_rendered_body_is_stale():
    messages = [dict(role='user', content=text) for text in (
        'Tell Noor that pickup is on Friday at 5 pm at the north entrance.',
        'Actually, Thursday at 3. Write the message.',
    )]
    reading = request_reading.read(messages)
    state = message_tasks.read_message(messages)
    stale_body = 'pickup is on Thursday at 5 pm at the north entrance'
    stale = 'Hi Noor, ' + stale_body + '.'
    candidate = dict(response=stale, completed_tasks={'draft': stale})
    assert 'draft changes or omits the confirmed day or time' in message_tasks.verify(
        reading, messages, candidate, replace(state, body=stale_body))


def test_provenance_carries_only_sources_of_the_current_answer(chat, monkeypatch):
    museum = dict(title='Museum guide', url='https://example.test/museum')
    park = dict(title='Park guide', url='https://example.test/park')

    def draft(messages, *args):
        question = messages[-1]['content']
        if 'museum' in question:
            return dict(route='chat/factual', response='The museum opens at noon.', sources=[museum])
        if 'park' in question:
            return dict(route='chat/factual', response='The park opens at dawn.', sources=[park])
        return dict(route='chat/evidence-missing', response='I have no evidence for that.', sources=[])

    monkeypatch.setattr(chat, '_draft', draft)
    _, current, evidence = converse(chat, ['When does the museum open?', 'When does the park open?', 'How do you know?'])
    assert current['confidence_label'] == evidence['confidence_label'] == 'sourced'
    assert evidence['sources'] == [park] and 'Museum' not in evidence['response']
    unsupported = converse(chat, ['When does the museum open?', 'When does the library open?', 'How do you know?'])[-1]
    assert 'no evidence' in unsupported['response'].lower() and not unsupported['sources']


def test_ambiguous_time_asks_only_which_time(chat):
    reply = converse(chat, ['Tell Noor that pickup on Friday starts at 2 pm and ends at 5 pm.',
                            'Actually Thursday at 3. Write the message.'])[-1]
    assert reply['response'] == 'Which time in the message should change to 3?'
    assert 'answer_record' not in reply
