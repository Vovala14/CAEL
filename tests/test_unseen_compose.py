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
    assert U.compose('our old rabbit passed away this morning')['kind'].startswith('died')


def test_nothing_read_gives_none():
    assert U.compose('what is the capital of France?') is None


def test_context_picks_the_reading():
    # a problem said of a word picks the reading it needs: slugs eating plants are creatures, a mole that changed is skin
    assert U.compose('slugs are eating all my lettuces')['kind'] == 'animal:pest'
    assert 'netting' in U.compose('slugs are eating all my lettuces')['response']
    assert U.compose("should I be worried about a mole that's got darker?")['kind'] == 'body:change'


def test_feeders_vs_plants():
    assert 'feeders' in U.compose('foxes keep getting into the bins')['response']
    assert 'feeders' in U.compose('pigeons keep eating all the food on my bird table')['response']


def test_tired_and_money_shapes():
    assert U.compose('knackered after a twelve hour shift')['kind'] == 'tired:load'
    assert U.compose('I am so tired of people asking me that') is None
    assert U.compose('keep ending up in my overdraft before payday')['kind'] == 'money:short'


def test_pass24_readings():
    # an apology is not guilt; "broke" is money; a bought thing's fault is the seller's
    assert U.compose('Sorry, it was 6 mugs, not 4.') is None
    assert U.compose('broke until Friday and the car insurance payment is due')['kind'] == 'money'
    assert U.compose('the kettle I bought last week has stopped working') is None
    # a worry about a pet goes to a vet; a word's second sense is tried only on a gloss tie
    assert U.compose("should I be worried about a lump on my cat's neck?")['kind'] == 'animal:change'
    assert 'body' not in U.readings('oriel')
    assert U.compose('ants keep coming into the kitchen')['response'].startswith('- Clean up')
    assert U.compose('Harriet never texts back but is always online')['kind'] == 'person:ignored'
    assert U.compose("gutted, I didn't get the job after the final interview")['kind'] == 'setback'


def test_pass25_shapes():
    # feelings are said of oneself, not of things or verbs
    assert U.compose('the fridge smells awful even after I cleared it out')['kind'] == 'device:smell'
    assert U.compose('sliced my thumb on the mandoline, it keeps bleeding through the plaster') is None
    assert U.compose('fed up that my partner never does the washing up')['kind'] == 'anger:pattern'
    assert U.compose('the garden gate creaks really loudly')['kind'] == 'fitting:noise'
    assert U.compose('I think I left my keys on the bus')['kind'] == 'lost:left'
    assert U.compose('should I be worried that my dog keeps scratching his ears?')['kind'] == 'animal:change'
    assert U.compose("my sister's hamster died and she's devastated")['kind'] == 'died:other'
    assert 'grate' in U.compose('starving, only got pasta and a bit of cheese')['response']


def test_pass26_shapes():
    # money short only when the speaker is short; someone else taking or borrowing is its own problem
    assert U.compose('Streamly keeps taking payments after I cancelled')['kind'] == 'company:charged'
    assert U.compose('my cousin keeps borrowing money and never pays me back')['kind'] == 'person:owes'
    assert U.compose('someone scratched my car door in the car park')['kind'] == 'crime'
    assert U.compose('my mentor at work is retiring at Christmas and I will miss her')['kind'] == 'leaving'
    assert 'omelette' in U.compose('starving, all I have is eggs and a tomato')['response']
