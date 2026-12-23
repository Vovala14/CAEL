"""Unseen words in general chat (lexicon.py): dictionary readings, spelling, prefixes, compounds, names by role,
word kinds, and the card matcher's use of them."""
import os

os.environ.setdefault('CAEL_WEB_SEARCH', '0')
os.environ.setdefault('CAEL_ONLINE', '0')

from cael_unified import cards, lexicon as L


def test_readings_from_the_dictionary():
    assert L.reading('cockatiel', "we're thinking of getting a cockatiel")[0] == 'parrot'
    assert L.reading('molar', 'my molar has been aching')[0] == 'tooth'
    assert L.reading('peckish', 'feeling a bit peckish')[0] == 'hungry'


def test_spelling_prefix_compound():
    assert L.rewrite('I didnt recieve my parcel')[0] == 'I didnt receive my parcel'
    assert L.rewrite('is regifting a present rude')[0] == 'is gifting a present rude'
    assert L.rewrite('how do I find a good dogsitter')[0] == 'how do I find a good dog sitter'


def test_names_are_not_rewritten_but_read_by_role():
    assert L.rewrite('Quillmart sent me the wrong size shoes')[1] == []
    assert L.names('Zorbly keeps logging me out every five minutes') == [('Zorbly', 'app')]
    assert L.names('Quillmart sent me the wrong size shoes') == [('Quillmart', 'company')]
    assert L.names('we booked Harrowgate Lodge for May') == [('Harrowgate Lodge', 'lodge')]
    assert L.names('Should I go?') == [] and L.names('Hi Sam') == []


def test_proper_noun_sense_not_used_for_lowercase_word():
    assert L.reading('ottoman', 'my cat keeps scratching the new ottoman')[0] != 'member'


def test_word_kinds():
    assert L.kind("I'm well chuffed, passed my driving test first time!") == 'good'
    assert L.kind('my tooth has been aching for three days') == 'trouble'
    assert L.kind('I am not happy with it') == 'trouble'


def test_card_matcher_reads_forms_and_phrases():
    assert cards.find(['my tooth has been aching for three days']).id == 'health.toothache'
    assert cards.find(['my molar has been aching for three days']).id == 'health.toothache'
    assert cards.find(["feeling a bit peckish, what's a healthy snack I can make quickly?"]).id == 'food.healthy-eating'


def test_weak_reply_detection():
    assert L.weak_for({'route': 'chat/tone-reaction', 'response': "That's the worst. Does it happen a lot?"},
                      'my app keeps logging me out every five minutes')
    assert not L.weak_for({'route': 'chat/tone-reaction', 'response': 'Congratulations, brilliant news!'},
                          'I passed my driving test, so happy!')
