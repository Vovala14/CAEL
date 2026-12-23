"""Authored qualitative mechanisms used by the symbolic chat composer.

Each effect describes what a feature can do under the stated conditions.
Direction is relative to the named dimension, not an overall recommendation.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Effect:
    dimension: str
    direction: int
    explanation: str


@dataclass(frozen=True)
class Feature:
    name: str
    aliases: tuple[str, ...]
    effects: tuple[Effect, ...]


DIMENSIONS = {
    'waiting': ('waiting time', 'waits', 'wait time', 'queues', 'lines'),
    'spontaneity': ('spontaneity', 'flexibility', 'last-minute access', 'drop-in access'),
    'discoverability': ('discoverability', 'finding things', 'ease of finding things', 'finding information',
                        'navigation', 'wayfinding', 'ease of navigation'),
    'coordination': ('coordination', 'handoffs', 'keeping everyone in sync', 'working together'),
    'delay': ('response time', 'response delay', 'decision time', 'time to respond', 'speed'),
    'consistency': ('consistency', 'uniformity', 'consistent treatment', 'quality control'),
    'adaptability': ('adaptability', 'local control', 'local decisions', 'handling exceptions'),
    'concentration': ('concentration', 'focus', 'quiet', 'distractions'),
    'participation': ('participation', 'attendance', 'who can take part', 'who gets to join'),
    'revision': ('ease of updating', 'keeping information current', 'edits', 'updating information',
                 'making changes', 'ease of revision'),
    'outage resilience': ('outage resilience', 'reliability without power', 'working offline', 'power cuts',
                           'power outages', 'service outages', 'outages'),
    'capacity': ('capacity', 'throughput', 'people served', 'how many people get served'),
    'recovery': ('recovery', 'resilience', 'handling breakdowns',
                 'recovering from a failure'),
    'privacy': ('privacy', 'data exposure', 'confidentiality'),
}

FEATURES = (
    Feature('timed appointments', ('booked slots', 'advance bookings', 'time slots', 'appointment slots',
                                   'timed entry', 'appointments', 'advance reservations', 'reservations'), (
        Effect('waiting', -1, 'Assigning arrivals to different slots can spread demand across the day when the slots match service capacity.'),
        Effect('spontaneity', -1, 'People who cannot plan ahead may have to wait for a cancellation or miss out entirely.'),
    )),
    Feature('walk-ins', ('drop-ins', 'walk-in service', 'first come first served', 'walk-in access',
                        'first-come first-served', 'open entry'), (
        Effect('waiting', 1, 'When arrivals bunch together, a walk-in queue has to absorb the surge and the last arrivals wait.'),
        Effect('spontaneity', 1, 'People can turn up when they have time, as long as there is room to serve them.'),
    )),
    Feature('clear labels', ('labels', 'clear signs', 'signs', 'signage', 'wayfinding signs', 'direction signs',
                           'shelf labels'), (
        Effect('discoverability', 1, 'A label beside a choice tells people what they can find there before they commit to a route or open a container.'),
    )),
    Feature('printed signs', ('paper signs', 'printed labels', 'paper labels'), (
        Effect('discoverability', 1, 'A visible sign lets people at a decision point tell where each route goes.'),
        Effect('outage resilience', 1, 'Printed labels remain visible when a device or network is down, provided the space is lit.'),
    )),
    Feature('a searchable index', ('searchable index', 'searchable directory', 'search box', 'a search box',
                                  'a searchable catalogue', 'a searchable catalog', 'keyword search'), (
        Effect('discoverability', 1, 'People who know a name or a distinctive term can jump to matching entries instead of checking each category.'),
        Effect('revision', 1, 'An index generated from the current records can be refreshed centrally when those records change.'),
    )),
    Feature('a shared record', ('shared record', 'one shared record', 'shared log', 'shared document',
                               'a shared document', 'one shared document', 'one shared log', 'central log'), (
        Effect('coordination', 1, 'People can see the same current status and pick up work where someone else left off.'),
        Effect('revision', 1, 'Editing one shared record avoids distributing a fresh copy to everyone whenever something changes.'),
    )),
    Feature('separate copies', ('individual copies', 'local copies', 'separate records', 'separate logs',
                              'separate documents', 'personal copies'), (
        Effect('coordination', -1, 'Independent copies can get out of sync, so a handoff needs a way to identify the latest version.'),
        Effect('recovery', 1, 'A copy stored independently can still be available if another copy becomes unusable.'),
    )),
    Feature('live discussion', ('live meeting', 'live meetings', 'live calls', 'a live call', 'live chat',
                               'real-time discussion', 'synchronous discussion', 'face-to-face discussion'), (
        Effect('delay', -1, 'People can ask and answer a follow-up immediately while everyone is present.'),
        Effect('participation', -1, 'Anyone who cannot make that time misses the live exchange unless there is a way to contribute later.'),
    )),
    Feature('asynchronous messages', ('written messages', 'written updates', 'email updates', 'async messages',
                                    'asynchronous discussion', 'an email thread', 'email thread', 'email'), (
        Effect('delay', 1, 'A decision may wait while messages sit unread or a clarification makes another trip back and forth.'),
        Effect('participation', 1, 'People can read and contribute in their own time if the response window is long enough.'),
    )),
    Feature('a common checklist', ('common checklist', 'shared checklist', 'standard checklist', 'checklists',
                                 'written checklist', 'a checklist', 'checklist'), (
        Effect('consistency', 1, 'A visible list lets each person check for the same omissions before finishing the work.'),
        Effect('coordination', 1, 'Marking finished steps shows the next person what still needs doing.'),
    )),
    Feature('local discretion', ('local judgement', 'local judgment', 'case-by-case decisions', 'case by case decisions',
                                 'individual judgment', 'individual judgement', 'local decision-making'), (
        Effect('consistency', -1, 'People making separate judgments can handle similar cases differently unless they share criteria.'),
        Effect('adaptability', 1, 'The person close to an unusual case can act on details a uniform rule may omit.'),
    )),
    Feature('a single service point', ('single service point', 'one counter', 'single counter', 'single service desk',
                                    'one service desk', 'one station', 'one staffed counter'), (
        Effect('waiting', 1, 'If the one station is busy, everyone else waits behind the current customer.'),
        Effect('recovery', -1, 'If the single point goes offline, the service has nowhere else to run.'),
    )),
    Feature('parallel service points', ('two counters', 'a second counter', 'another staffed counter',
                                      'more counters', 'two service desks', 'a second service desk',
                                      'parallel service stations', 'two stations'), (
        Effect('capacity', 1, 'When both points are staffed and supplied, they can serve different people at the same time.'),
        Effect('waiting', -1, 'A second staffed point can shorten a queue when serving people at the counter is the actual bottleneck.'),
        Effect('recovery', 1, 'One point can keep serving if the other fails, provided they do not depend on the same failed system.'),
    )),
    Feature('printed copies', ('printed copy', 'paper copies', 'paper copy', 'printed notices', 'paper notices',
                              'printed handouts', 'paper handouts', 'printed sheets', 'printed versions'), (
        Effect('outage resilience', 1, 'Someone with the sheet in hand can read it without a charged device or internet connection.'),
        Effect('revision', -1, 'A correction has to reach people who already have a copy, or old copies will keep circulating.'),
    )),
    Feature('a web page', ('web page', 'web pages', 'website', 'online version', 'online notice', 'online notices',
                          'online copy', 'online copies', 'live webpage', 'online handouts', 'an online page'), (
        Effect('outage resilience', -1, 'A reader may lose access when their device or connection fails unless they saved an offline copy.'),
        Effect('revision', 1, 'One published page can be corrected in place, so people opening it later see the updated version.'),
    )),
    Feature('uninterrupted work blocks', ('focus blocks', 'quiet hours', 'uninterrupted time', 'protected work blocks',
                                          'notification-free blocks', 'scheduled quiet time'), (
        Effect('concentration', 1, 'Fewer interruptions mean fewer occasions to drop the task and reconstruct where you were.'),
        Effect('delay', 1, 'Messages held until the end of the block can wait longer for a reply unless there is an urgent channel.'),
    )),
    Feature('instant notifications', ('push notifications', 'instant alerts', 'real-time alerts', 'immediate alerts',
                                     'desktop notifications', 'notifications'), (
        Effect('concentration', -1, 'Each alert competes with the current task and can cost time when the person has to regain their place.'),
        Effect('delay', -1, 'An alert can bring a time-sensitive message to someone before they would otherwise check for it.'),
    )),
    Feature('data minimization', ('collecting less data', 'fewer personal details', 'anonymous sign-up',
                                   'anonymous signup', 'anonymous registration', 'removing identifiers'), (
        Effect('privacy', 1, 'Details that were never collected or retained cannot be disclosed later from that record.'),
    )),
    Feature('detailed registration', ('collecting personal details', 'named registration', 'retaining identifiers',
                                     'requiring full names'), (
        Effect('privacy', -1, 'Linking more details to a name exposes more about each person if the record is shared too widely.'),
    )),
)
