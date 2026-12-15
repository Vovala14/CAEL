"""Everyday chat read from sentence shape, WordNet class and problem (cael_unified/unseen_compose.py)."""
from cael_unified import unseen_compose as U


def test_class_from_wordnet_hypernyms():
    assert U.class_of('marquee')[0] == 'shelter'
    assert U.class_of('secateurs')[0] == 'tool'
    assert U.class_of('gerbil')[0] == 'animal'
    assert U.class_of('chutney')[0] == 'food'
    assert U.class_of('scooter')[0] == 'vehicle'


def test_class_of_a_compound_the_dictionary_lacks():
    assert U.class_of('wetsuit')[0] == 'garment'
    assert U.class_of('childminder')[0] == 'carer'


def test_weak_readings_are_dropped():
    assert U.class_of('quiche') is None or U.class_of('quiche')[0] == 'food'


def test_feeling_from_the_dictionary():
    assert U.feeling_of('flabbergasted') == 'surprise'
    assert U.feeling_of('ravenous') == 'hungry'
    assert U.feeling_of('heartbroken') == 'sad'


def test_question_shapes():
    assert U.frame_of('is it still ok to eat?') == 'safe'
    assert U.frame_of('what should I check before hiring a cleaner?') == 'check'
    assert U.frame_of('what should we pack?') == 'bring'
    assert U.frame_of('is it weird that I sing in the shower?') == 'normal'


def test_class_and_problem_answer():
    r = U.compose('my pruning saw has gone rusty and stiff')
    assert r and r['kind'] == 'tool:rust' and 'oil' in r['response']


def test_mould_on_soft_food_is_not_scraped():
    r = U.compose('there is fuzzy mould on the jam, can I scrape it off?')
    assert r and r['kind'] == 'food:mould' and 'throw it away' in r['response']


def test_a_deposit_asked_for_is_not_a_deposit_kept():
    r = U.compose('we booked Larchfield Lodge but now they want an extra deposit')
    assert r is None or 'deposit back' not in r['response']


def test_good_news_and_not_a_failure():
    assert U.compose("just heard I've been promoted!")['kind'] == 'good'
    assert U.compose("I didn't pass my exam") is None or U.compose("I didn't pass my exam")['kind'] != 'good'


def test_passed_away_is_a_loss_not_good_news():
    assert U.compose('our old rabbit passed away this morning')['kind'] == 'died'


def test_nothing_read_gives_none():
    assert U.compose('what is the capital of France?') is None
