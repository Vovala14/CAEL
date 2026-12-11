"""Reusable content for grounded ordinary conversations.

Entries describe actions, observable details, and conditional trade-offs. The
composer supplies the user's setting or action. None is an answer keyed to a
question or a claim about an actual person or venue.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Activity:
    verbs: str
    benefit: str
    limit: str
    qualities: tuple[str, ...]


ACTIVITIES = (
    Activity('repair restore fix mend refurbish',
             'You can test the result against what the object could do before.',
             'Hidden damage can turn a small job into a much longer one.', ('feedback', 'hands-on', 'reuse')),
    Activity('record photograph film document map',
             'You get a record you can revisit and notice details you missed the first time.',
             'Choosing what to record also means leaving some of the experience out.', ('observation', 'record')),
    Activity('interview ask meet talk',
             'A surprising answer gives you something to follow up on in the moment.',
             'What you learn depends on whether the other person has time and wants to share.', ('people', 'feedback')),
    Activity('design build make sew carve assemble',
             'You can try a small version, see where it falls short and change the next one.',
             'A usable first version usually takes more work than sketching the idea.', ('feedback', 'hands-on', 'create')),
    Activity('bake cook grow plant',
             'You can change one ingredient or condition on the next attempt and see what difference it makes.',
             'Some changes take a while to show, so it helps to keep track of what you tried.', ('hands-on', 'experiment')),
    Activity('explore visit wander walk hike',
             'You can stop when something catches your attention and follow it a little further.',
             'An unplanned route gives you less control over what you will actually find.', ('observation', 'surprise')),
    Activity('read listen watch study',
             'You can return to a passage where you changed your mind or missed a detail.',
             'A second look is easier if the material is available again.', ('observation', 'reflection')),
    Activity('collect gather save archive',
             'Putting several examples side by side makes the differences easier to see.',
             'A collection can reflect what was easiest to find more than what was most common.', ('observation', 'record')),
    Activity('write draw sketch compose invent',
             'You can make the idea concrete, try a different version and compare the two.',
             'An unfinished draft can take time to revise before it works for someone else.', ('reflection', 'create')),
    Activity('teach show demonstrate coach',
             'Someone else’s questions expose the steps you take for granted.',
             'The pace has to leave room for the learner to try and make mistakes.', ('people', 'feedback')),
    Activity('learn practice practise rehearse train',
             'You can return to the same attempt and see which part has become easier.',
             'The result depends on what you practice and how well you can spot mistakes.', ('feedback', 'experiment')),
)


@dataclass(frozen=True)
class Signal:
    lead: str
    because: str
    illustration: str
    caution: str


SIGNALS = {
    'feedback': Signal(
        'Point to one observable choice and give the person a next attempt they can actually try.',
        'Specific feedback connects an action to something the person can notice or change.',
        '“I lost track when the labels changed. Could we try the same names in both places?”',
        'Specific feedback can still be wrong. Check what the person was trying to achieve.'),
    'listening': Signal(
        'A good sign is a follow-up that uses a detail the other person actually said.',
        'Responding to that detail shows where their account changed the listener’s understanding.',
        '“You said the delay was fine until the plan changed a second time. Was the uncertainty the frustrating part?”',
        'Someone can paraphrase accurately and still misunderstand what matters most.'),
    'apology': Signal(
        'Look for a specific acknowledgment of what happened and a concrete repair the person can carry out.',
        'Those details show that the speaker understands the impact and can change what happens next.',
        '“I changed the plan after you had arranged your day. Next time I’ll ask before moving it.”',
        'What the person does later matters more than how polished the apology sounds.'),
    'help': Signal(
        'Offer something specific, make it easy to decline, and let the other person set the terms.',
        'A real choice lets them accept what helps without taking on an obligation they never agreed to.',
        '“I’m already heading that way and can drop it off if that helps. You can leave it with me or sort it out yourself.”',
        'An offer can still feel loaded if the same person controls something the recipient needs.'),
    'practice': Signal(
        'Use a short repeatable attempt where you can see one difference from last time.',
        'Once you can spot the source of an error, you can correct that part instead of repeating the whole task blindly.',
        'Repeat one small segment at the same pace, change one move, and check whether the same error returns.',
        'Improved performance on one familiar exercise does not always transfer to a different task.'),
    'confidence': Signal(
        'One sign is being willing to name the part you are uncertain about while still moving the conversation forward.',
        'That separates commitment to the task from a need to defend every part of the first answer.',
        '“I’m confident about the schedule. I still need to check which room is free.”',
        'Confidence can look different across people. One remark is weak evidence on its own.'),
    'trust': Signal(
        'Look for small commitments that get kept even when nobody is checking.',
        'Repeated follow-through makes it easier for people to plan around each other.',
        'Someone who cannot finish their part tells the next person early enough for the plan to change.',
        'One good handoff helps, but it takes repeated evidence to judge reliability.'),
    'learning': Signal(
        'An explanation is easier to follow when the listener can try one concrete case and predict what will happen.',
        'That gives both people a way to see exactly where the explanation stopped making sense.',
        'Show one worked example, change a single detail, and ask what should now be different.',
        'Give a second example with a different surface form before assuming the idea will transfer.'),
}


@dataclass(frozen=True)
class Scene:
    label: str
    fits: str
    routine: str
    tension: str
    welcome: str
    traces: tuple[str, ...]


SCENES = (
    Scene('public room', r'\b(?:hall|room|theat(?:er|re)|foyer|clubhouse|auditorium|studio|lobby|inn|café|cafe|tavern)\b',
          'Someone steadies a wobbly chair with a folded program before hanging up their coat.',
          'A chair scrapes once. The person moving it leaves an empty space facing the doorway.',
          'People shift their chairs to make space as a newcomer arrives, before anyone has to ask.',
          ('the most-used sign with its handwritten corrections', 'a seating plan marked up after a crowded day',
           'a program with a visitor’s notes', 'a sketch of where people actually gathered')),
    Scene('exchange place', r'\b(?:market|shop|bazaar|exchange|stall|kiosk|canteen|store|bakery|distributor|pantry)\b',
          'A regular leaves the empty container on the counter and reaches for the return tray without looking.',
          'A queue forms, but the person at the counter keeps wrapping an order nobody has come to collect.',
          'The person at the counter turns the handwritten price board so a newcomer can read it from the queue.',
          ('a receipt with one correction written by hand', 'a sign for a regular delivery day',
           'a hand-drawn layout showing what people pass on the way in', 'a card with an old opening time crossed out')),
    Scene('work space', r'\b(?:workshop|workbench|shed|forge|mill|repair bay|laboratory|printing room|yard)\b',
          'A worker puts the tool back by touch, into the only clean patch on a dusty shelf.',
          'All the tools are back in their outlines except one. The person sweeping stops when they notice the gap.',
          'Someone clears half the work surface and pushes the shared tools where a first-time visitor can reach them.',
          ('the most worn tool handle or a labelled photo of it', 'a corrected job sheet showing an actual mistake',
           'a shelf map marked with the things that move most often', 'a pencil note left for the next shift')),
    Scene('shared outdoors', r'\b(?:village|town|street|square|park|pier|hill|trail|harbo[u]?r|bridge|courtyard|station|platform|dock)\b',
          'Two people step around the same dip in the path without looking down, then go straight back to talking.',
          'A gate is hooked open as usual, but everyone coming up the path stops just short of it.',
          'Someone moves their bag from the one dry seat before the next person reaches it.',
          ('a hand-marked map of the shortcuts people used', 'a dated photo of the busiest spot on an ordinary day',
           'a notice showing when people normally met', 'a short note describing which route people took in bad weather')),
    Scene('performance', r'\b(?:stage|performance|rehearsal|concert|show|backstage|dance|recital|playhouse)\b',
          'A performer finds their mark by sliding a shoe against the worn edge of the tape without looking down.',
          'One light stays on after the others go out. A figure steps toward it and stops just outside the lit space.',
          'A performer holds their entrance for a beat, making room for the latecomers to settle before beginning.',
          ('a program with a last-minute correction', 'a rehearsal note marking a missed cue',
           'a diagram of where people waited before going on', 'a ticket from an ordinary performance')),
)
DEFAULT_SCENE = Scene('unspecified place', r'(?!)',
                      'A regular reaches for something kept in an odd place without pausing to look for it.',
                      'Everyone moves normally until one small familiar sound stops. Then one person turns toward it.',
                      'Someone makes room for a newcomer before the newcomer has to ask where to go.',
                      ('a rough map showing where people actually went', 'a dated picture of an ordinary moment',
                       'a small sign with a correction written by hand', 'a note explaining a shared routine'))
