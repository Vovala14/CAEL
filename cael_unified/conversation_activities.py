"""Reusable ways to acknowledge a group milestone with explicit requirements."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Activity:
    kind: str
    title: str
    channels: frozenset[str]
    minutes: int
    per_person: int
    detail: str
    exclusions: frozenset[str] = frozenset()
    requires_later: bool = False


ACTIVITIES = (
    Activity('celebration', 'One thing that worked', frozenset({'room'}), 2, 1,
             'In the room, invite each person to name one thing someone else did that helped with {goal}. '
             'Anyone can pass. End by thanking the group for one thing they did together.',
             frozenset({'talking'})),
    Activity('celebration', 'A shared appreciation thread', frozenset({'chat', 'email'}), 3, 0,
             'In {channel} that everyone can access, post one sentence marking {goal}. '
             'Invite each person to add one specific contribution they appreciated when they have time. '
             'Give everyone the same chance to reply and leave participation optional.',
             frozenset({'writing', 'screens'})),
    Activity('celebration', 'A short audio thank-you', frozenset({'phone'}), 4, 0,
             'Use a shared audio call for {goal}. Open with one concrete thank-you and invite a couple of short contributions. '
             'Let people pass and finish on time.',
             frozenset({'talking', 'audio'})),
    Activity('celebration', 'A shared moment on video', frozenset({'video'}), 5, 0,
             'Use one video call for everyone celebrating {goal}, including anyone away from the room. '
             'Thank the group, invite a few short contributions, and let people keep cameras off or pass.',
             frozenset({'talking', 'audio', 'screens', 'video'})),
    Activity('celebration', 'A quiet group thank-you', frozenset({'room'}), 2, 0,
             'Bring the group together briefly for {goal}. Invite a quiet wave of thanks to the people who helped, '
             'then let everyone go back to what they were doing. Nobody has to speak or write.'),
    Activity('celebration', 'Two lines for the next group', frozenset({'chat', 'email'}), 4, 0,
             'Use {channel} that reaches everyone to mark {goal}. Name one decision the group got right and one thing worth '
             'carrying into the next project. Invite optional replies, without requiring everyone to log on at once.',
             frozenset({'writing', 'screens'})),
    Activity('debrief', 'Keep one thing and change one thing', frozenset({'room'}), 3, 1,
             'For {goal}, ask each person for one thing to keep or one thing to change. Limit each contribution to a '
             'minute. Agree on one change to try next time before closing.',
             frozenset({'talking'})),
    Activity('debrief', 'Two prompts in one message', frozenset({'chat', 'email'}), 4, 0,
             'Use {channel} that reaches everyone for {goal}. Ask people to reply when they can with one thing worth '
             'keeping and one change to test. Pick one experiment after people have had time to contribute.',
             frozenset({'writing', 'screens'}), requires_later=True),
    Activity('debrief', 'A four-minute chat debrief', frozenset({'chat'}), 4, 0,
             'For {goal}, if everyone can join {channel} at the same time, give them two minutes '
             'to post one thing to keep and one change. Use the last two minutes to pick a change to try. '
             'Let people pass and stop when the four minutes are up.',
             frozenset({'writing', 'screens'})),
    Activity('debrief', 'A short shared audio debrief', frozenset({'phone'}), 5, 0,
             'On an audio call about {goal}, take one example of what worked and one example of what slowed people down. '
             'Finish with the smallest change to test next time.',
             frozenset({'talking', 'audio'})),
)
