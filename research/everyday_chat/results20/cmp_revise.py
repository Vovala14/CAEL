"""Draft revisions three ways, with the corrected state held fixed:
  A  the current path (goal + read edits -> apply_edits -> draft)
  B  rebuild from the corrected state (the goal as the user would have written it, no edits)
  C  edit the previous draft text (replace old value by new wherever it appears)
Report which keep a superseded value or lose an untouched fact."""
import sys, re, json
sys.path.insert(0, '.')
from cael_unified import deliverable as D

CASES = [
    # (first request, edit, corrected request, superseded, untouched facts)
    ("Write a message to the team saying the planning meeting is on Thursday at 3pm in room 4", "it's moved to 4pm",
     "Write a message to the team saying the planning meeting is on Thursday at 4pm in room 4", ["3pm"], ["Thursday", "room 4"]),
    ("Write a note to my neighbour Gill asking her to water the tomatoes while we're in Devon next week", "actually we're going to Cornwall, not Devon",
     "Write a note to my neighbour Gill asking her to water the tomatoes while we're in Cornwall next week", ["Devon"], ["Gill", "tomatoes", "next week"]),
    ("Draft a message to my manager saying I'll be late tomorrow because of a dentist appointment", "it's a doctor's appointment, not the dentist",
     "Draft a message to my manager saying I'll be late tomorrow because of a doctor's appointment", ["dentist", "appointment appointment"], ["late tomorrow"]),
    ("Write a text to Mo asking if he can pick up the kids at 5 on Friday", "make it Thursday",
     "Write a text to Mo asking if he can pick up the kids at 5 on Thursday", ["Friday"], ["Mo", "kids", "at 5"]),
    ("Write an email to the school office saying Aisha will miss Monday's swimming lesson because she has an ear infection, signed Rachel", "it's Tuesday's lesson",
     "Write an email to the school office saying Aisha will miss Tuesday's swimming lesson because she has an ear infection, signed Rachel", ["Monday"], ["Aisha", "ear infection", "Rachel"]),
    ("Write a thank-you note to my neighbour Mrs Okafor who fed our tortoise while we were in Lisbon", "change Lisbon to Porto, I got that wrong",
     "Write a thank-you note to my neighbour Mrs Okafor who fed our tortoise while we were in Porto", ["Lisbon", "got that wrong"], ["Okafor", "tortoise"]),
    ("Email my landlord: the kitchen tap has been dripping for two weeks and I'd like it fixed by Friday", "the tap has been dripping for three weeks now",
     "Email my landlord: the kitchen tap has been dripping for three weeks and I'd like it fixed by Friday", ["two weeks"], ["kitchen tap", "Friday"]),
    ("Write a message to Priya saying the party starts at 8 at our flat, bring a bottle", "the party's at Tom's house now, not our flat",
     "Write a message to Priya saying the party starts at 8 at Tom's house, bring a bottle", ["our flat", "your flat"], ["Priya", "at 8", "bottle"]),
    ("Write a note to the parcel driver saying leave parcels with number 12 if we're out", "number 14, not 12",
     "Write a note to the parcel driver saying leave parcels with number 14 if we're out", ["number 12"], ["parcel"]),
    ("Write a message to my coach saying I'll miss training on Thursday because of a work trip", "I meant Wednesday",
     "Write a message to my coach saying I'll miss training on Wednesday because of a work trip", ["Thursday"], ["training", "work trip"]),
]


def text_edit(prev, edit, goal=''):
    ops = D.read_edit(goal, edit)
    out = prev
    for op in ops:
        if op[0] == 'replace' and len(op) >= 3:
            out = re.sub(re.escape(str(op[1])), str(op[2]), out, flags=re.I)
    return out, ops


def check(text, gone, kept):
    low = (text or '').casefold()
    stale = [g for g in gone if g.casefold() in low]
    lost = [k for k in kept if k.casefold() not in low]
    return stale, lost


for first, edit, fixed, gone, kept in CASES:
    msgs = [dict(role='user', content=first)]
    frame = D.goal_and_edits(msgs + [dict(role='assistant', content='x'), dict(role='user', content=edit)])
    goal = frame['text'] if frame else first
    ops = [op for e in (frame['edits'] if frame else [edit]) for op in D.read_edit(goal, e)]
    new_goal, rest = D.apply_edits(goal, ops)
    a = D.draft(new_goal, rest)
    b = D.draft(fixed, [])
    prev = D.draft(goal, [])
    c, cops = text_edit(prev or '', edit, goal)
    print('=' * 8, edit)
    print('   ops   ', ops)
    print('   state ', new_goal, rest)
    for tag, t in (('A cur', a), ('B fix', b), ('C txt', c)):
        stale, lost = check(t, gone, kept)
        flag = 'OK ' if not stale and not lost else 'BAD'
        print(f"   {tag} {flag} stale={stale} lost={lost} | {(t or '').replace(chr(10), ' / ')[:230]}")
