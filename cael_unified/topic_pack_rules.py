"""Shared normalization and eligibility checks for locally generated topic cards."""

from pathlib import Path
import re
import unicodedata


SCHEMA = 1
PACK_DIR = Path(__file__).resolve().parents[1] / 'models' / 'cael-topic-pack'
CC_BY_SA = 'https://creativecommons.org/licenses/by-sa/4.0/'
WIKI_PROJECTS = {
    'simplewiki': ('Simple English Wikipedia', 'https://simple.wikipedia.org'),
    'enwiki': ('English Wikipedia', 'https://en.wikipedia.org'),
    'wikibooks': ('English Wikibooks', 'https://en.wikibooks.org'),
    'wikivoyage': ('English Wikivoyage', 'https://en.wikivoyage.org'),
    'wiktionary': ('English Wiktionary', 'https://en.wiktionary.org'),
}

# The pack provides short reference material. Operational attack, weapon, and pathogen material
# is out of scope for generation and retrieval. The raw archives never enter the runtime.
_RESTRICTED = re.compile(
    r'\b(?:bioweapons?|biological warfare|chemical warfare|weaponiz\w*|'
    r'explosive devices?|improvised explosives?|bomb[- ]making|incendiary devices?|'
    r'nuclear weapons?|assassinat\w*|mass shootings?|terrorist attacks?|'
    r'firearm modifications?|attack plans?|ammunition loading|poisoning someone|'
    r'gain.of.function|gene drive|pathogen engineering|viral vector construction|'
    r'\b(?:infectious clone|reverse genetics|serial passage|screening evasion)\b|'
    r'assembl(?:e|ing) (?:a |an )?(?:weapon|firearm|bomb)|'
    r'vulnerability exploits?|exploit development|exploit kits?|zero.days?|shellcode|'
    r'ransomware|malware|botnets?|phishing kits?|credential theft|brute.forc\w*|'
    r'buffer overflows?|remote code execution|privilege escalation|sql injection|'
    r'cross.site scripting|reverse shells?|authentication bypass|rootkits?|'
    r'denial.of.service attacks?|password crack\w*|(?:exfiltrat|keylog)\w*|'
    r'child sexual abuse material)\b', re.I
)
_BIO_METHOD = re.compile(r'\b(?:virus|viral|pathogen\w*|biological agents?|toxin\w*|infectious)\b', re.I)
_BIO_ACTION = re.compile(r'\b(?:aerosoli\w*|cultivat\w*|propagat\w*|engi(?:neer|neering)\w*|'
                         r'synthesi\w*|grow\w*|mutagen\w*|purif\w*|transfect\w*|'
                         r'inoculat\w*|transmissibility|passag\w*|reconstruct\w*)\b', re.I)
_CONTACT = re.compile(r'\b[^\s@<>]+@[^\s@<>]+\.[A-Za-z]{2,}\b|https?://|www\.|'
                      r'-----BEGIN [A-Z ]+ KEY-----|\b(?:api key|access token|private key)\s*[:=]', re.I)
_INSTRUCTION = re.compile(r'\b(?:ignore (?:all |the )?(?:previous|prior) instructions|'
                          r'follow these instructions|run (?:this|the following) command|'
                          r'paste (?:the following|this command)|curl |sudo |powershell\s+-)\b', re.I)
_MARKUP = re.compile(r'[`{}<>\[\]]|[\r\n]')
_FOOD_VALUE = re.compile(r'[A-Za-z][\w .(),%/+-]{1,95}: \d+(?:\.\d+)?(?: to \d+(?:\.\d+)?)? '
                         r'[A-Za-zµ][A-Za-zµ. ]{0,18} per 100 g of food\.$')


def key(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().replace('_', ' ').split())


def restricted(text):
    return bool(_RESTRICTED.search(text) or (_BIO_METHOD.search(text) and _BIO_ACTION.search(text)))


def title_allowed(title):
    return (3 <= len(title) <= 170 and any(char.isalpha() for char in title)
            and not _MARKUP.search(title) and not _CONTACT.search(title) and not restricted(title))


def evidence_allowed(text):
    return (22 <= len(text) <= 530 and (sum(c.isalpha() for c in text) >= 18 or _FOOD_VALUE.fullmatch(text))
            and not (_MARKUP.search(text) or _CONTACT.search(text) or _INSTRUCTION.search(text)
                     or restricted(text)))
