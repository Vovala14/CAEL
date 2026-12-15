"""Development regressions for the visible answer, including hostile evidence controls."""
from cael_unified import web_search
from test_reply_completion import chat, converse


def test_event_sources_survive_multiple_edits(chat):
    answers = converse(chat, [
        'Write an invitation to Vera for the demo on Tuesday at 4 pm in Studio 3.',
        'Change the date to Monday at 7 pm.',
        'Change the room to Studio 9.',
        'How do you know?',
    ])
    for answer in answers[-2:]:
        text = answer['response']
        assert all(item in text for item in ('Monday', '7 pm', 'Studio 9', 'Vera', 'demo'))
        assert all(item not in text for item in ('Tuesday', '4 pm', 'Studio 3'))
    assert 'message 3' in answers[-1]['response']


def test_current_choice_reason(chat):
    replies = converse(chat, [
        'North costs $37. South costs $57. My budget is $60. Choose the cheaper option and explain why.',
        'Correction: North costs $61.', 'Explain the decision.',
    ])
    assert 'choose North' in replies[0]['response']
    for reply in replies[1:]:
        assert all(term in reply['response'] for term in ('choose South', '$57', '$60', '$61'))
        assert '$37' not in reply['response']


def test_revised_step_and_infeasible_total(chat):
    replies = converse(chat, [
        'Make a 35-minute agenda: 5 minutes for setup, 20 minutes for practice, and 10 minutes for cleanup.',
        'Change practice to 15 minutes.', 'How do you know?', 'Make it 24 minutes.', 'Explain the plan.',
    ])
    assert '15 minutes: practice' in replies[1]['response']
    assert '5 minutes: unallocated buffer' in replies[1]['response']
    assert '5 + 15 + 10 + 5 = 35 minutes' in replies[2]['response']
    for reply in replies[-2:]:
        assert '30 minutes' in reply['response'] and 'too little time' in reply['response']
        assert 'add up to 24' not in reply['response']


def test_explanation_uses_current_calculation(chat):
    reply = converse(chat, [
        'Each bag fits 4 apples. There are 28 apples. How many bags?',
        'Actually 36 apples, not 28.', 'Explain the calculation.',
    ])[-1]
    assert '36 apples' in reply['response'] and '9 bags' in reply['response']
    assert '28' not in reply['response']


def test_precise_version_and_direct_link(chat, monkeypatch):
    monkeypatch.setenv('CAEL_WEB_SEARCH', '1')
    url = 'https://docs.example.org/releases/470'
    pages = {url: 'LarkStudio 4.7.0\nRelease date: Jan. 17, 2025',
             url + 'b1': 'LarkStudio 4.7.0b1 was released in 2024 with a new preview.'}
    monkeypatch.setattr(web_search, 'read_page', lambda url, **kw: dict(status='read', text=pages[url], url=url))
    monkeypatch.setattr(web_search, 'search', lambda *args, **kw: (
        [web_search.Result('LarkStudio', link, '', 'fixture') for link in reversed(pages)], ['fixture']))
    reply = converse(chat, ['According to docs.example.org, when was LarkStudio 4.7.0 released?'])[-1]
    assert 'Jan. 17, 2025' in reply['response'] and '2024' not in reply['response']
    assert [row['url'] for row in reply['sources']] == [url]
    pages.pop(url)
    missing = converse(chat, ['According to docs.example.org, when was LarkStudio 4.7.0 released?'])[-1]
    assert missing['evidence']['state'] == 'insufficient' and not missing['sources']


def test_no_wrong_dimension(chat, monkeypatch):
    monkeypatch.setenv('CAEL_WEB_SEARCH', '1')
    url = 'https://planning.example.org/survey'
    monkeypatch.setattr(web_search, 'read_page', lambda url, **kw: dict(
        status='read', text='Alder Tower measures 15 metres wide near the front door.', url=url))
    reply = converse(chat, [f'Check this source {url} How tall is Alder Tower in metres?'])[-1]
    assert reply['evidence']['state'] == 'insufficient'
    assert not reply['sources'] and '15 metres' not in reply['response']
