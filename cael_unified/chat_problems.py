"""Everyday practical problems: health niggles, car trouble, baking failures, starting to exercise (0.4.6 dev loop, 2026-12-01).

A problem is a small, authored record:

    stmt      when a user statement describes it ("My cake sank in the middle.")
    react     the first reply: the usual causes or first steps, and one question that narrows it down
    causes    (detail pattern, explanation): a later detail ("I opened the oven door halfway.") that points to one cause
    serious   the answer to "Should I see a doctor?", "Is it safe to drive?", "Can I keep driving?"
    help      the answer to "What can I do?", "How do I fix it?", "Any tips?"

and three general kinds of later question are read against the newest problem in the conversation:

    cause     "Was that the problem?", "Could that be it?", "What does that mean?", "What am I doing wrong?"
    serious   "Should I see a doctor?", "Is it safe to drive?", "Can I keep driving?", "Is it serious?"
    help      "What can I do?", "What helps?", "How do I fix it?", "Where do I begin?"

A cause question is answered from the details the user gave: when one matched a cause, that cause is confirmed and
explained; otherwise the usual causes are listed. Runs after the main pipeline and the other readers (assistant.respond)
and replaces a weak or loose reply; silent on crisis, heavy news and requests not to be advised.
"""
import re

from .chat_dialogue import CRISIS, HEAVY, LIMITS, out

# Only a request not to be advised silences these modules ("just let me vent", "I don't want advice"), not any
# "don't want" ("I don't want to use harsh chemicals"); the shared LIMITS pattern is broader than that.
LIMITS = __import__('re').compile(r"(?i)\b(?:don'?t|do not|please don'?t|no need to)\s+(?:give|giving|offer|suggest|lecture|fix|try to fix)\b|\bno (?:advice|tips|suggestions|solutions)\b|"
                                  r"\bjust (?:listen|vent|need to vent|want to vent)\b|\b(?:don'?t|do not) (?:want|need) (?:any )?(?:advice|tips|solutions|suggestions|you to)\b|"
                                  r"\bwithout (?:giving|offering|any) (?:me )?(?:advice|tips|solutions|suggestions)\b|\b(?:don'?t|do not) (?:advise|ask) me\b|\bno questions\b|"
                                  r"\b(?:listen|just listen) without\b")
from .chat_reader import NO_ASK

ROUTE = 'chat/problem'
# replies that are safe to replace when a problem is recognised: acknowledgements, refusals, generic advice and topic
# openers that did not understand the problem
LOOSE = re.compile(r'followup-noted|personal-noted|guard-unsure|talk-unsure|talk-good-news|memory-talk-noted|detail-focus|followup-clarify|dialogue-followup-clarify|'
                   r'check-clarify|last-resort|core-|web-|advice-schema|chat/advice$|chat/advice-|dialogue-topic|dialogue-slot|chat/reader|plus-|'
                   r'thinking|counsel|context-memory|context-reasoning|reflection|evidence-missing|chat/ideas|smalltalk-topic|talk-feelings|memory-talk-plan|talk-converse|core-news|local-smalltalk')

CAUSE_Q = re.compile(r"(?i)^\s*(?:so\s+|and\s+|hmm,?\s+|but\s+)?(?:why am i (?:still |always |so )?\w+|could (?:it|this|that) be (?:seasonal|stress|hormonal|my \w+|the \w+|\w+)|what (?:could|might|would) be (?:draining|causing|doing|making)\b|is (?:that|this|it) (?:normal|ok|okay|common|usual|expected|weird|strange|odd|bad|wrong)|is it normal (?:for|that|to)|was (?:that|it) (?:the problem|it|why|the reason|the cause|the \w+|my \w+)|could (?:that|it) be (?:it|why|the \w+|my \w+)|is it (?:the|my) \w+|"
                     r"is (?:that|it) (?:why|the reason|the problem|it)|what does (?:that|it) mean|what am i doing wrong|what did i do wrong|why (?:does|did|is|would|has|do) (?:it|that|this|she|he|they|my \w+)|"
                     r"what(?:'s| is) causing (?:it|this)|what causes (?:it|this|that))\b.{0,30}\?*\s*$")
SERIOUS_Q = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:is (?:it|this|that) an emergency|do i need (?:an )?(?:emergency|urgent) (?:appointment|dentist|care)|when (?:should|do) (?:i|we) (?:worry|be worried|see a doctor|call (?:a|the) doctor|go to (?:a&e|the er|hospital))|is (?:it|this|that|the \w+) (?:about|going) to (?:break|die|fail|pack up|stop working|give up)|is (?:it|this|she|he) (?:broken|failing|dying|dead|ruined|gone off|off)|should i (?:take|bring) (?:him|her|them|it|my \w+|the \w+) (?:to|in to|into) (?:the |a )?(?:vet|vets|doctor|gp|hospital|a&e|er|garage|mechanic)|should i (?:see|go to|call|visit|book) (?:a |the |my )?(?:doctor|gp|dentist|mechanic|garage|a&e|er|hospital|pharmacist)|"
                       r"do i need (?:a |to see a |to go to (?:a |the )?)?(?:doctor|gp|dentist|vet|mechanic|garage|plumber|electrician|lawyer|solicitor|antibiotics|stitches|an x-?ray)|should i (?:see|go to) (?:the |a )?dentist|is (?:it|this|that) (?:safe|ok|okay|dangerous|serious|bad|urgent|worrying)|"
                       r"can i (?:keep|still|carry on) (?:driving|drive|using|use|going)|is it safe to (?:drive|eat|use|go)|should i (?:be worried|worry|stop driving))\b.{0,40}\?*\s*$")
HELP_Q = re.compile(r"(?i)^\s*(?:so\s+|ok\s+|okay\s+|and\s+|hmm,?\s+)?(?:what (?:can|should|could) (?:i|we) (?:do|try)|what helps|what (?:can|will) help|any (?:[\w-]+ )?(?:tips|advice|ideas|suggestions|tricks|hacks)|how (?:do|can|will) (?:i|we) catch up|how (?:do|can|should) (?:i|we) (?:bring (?:it|this|that) up|raise (?:it|this|that)|approach (?:it|this|him|her|them))|is there an? (?:easy|easier|simple|simpler|quick|quicker|better|good|gentler) way|"
                    r"what do (?:i|we) (?:need|have|got) to do|what do (?:i|we) do(?: now)?|when should (?:i|we) (?:start|plant|sow|begin|do it)|what do (?:i|we) need (?:first|to start|to get)|what are some (?:easy|good|quick|simple|cheap|healthy|basic) \w+|is it too (?:soon|early|fast|quick)|how (?:do|should|can) (?:i|we) (?:choose|decide|pick|make up my mind)|how (?:do|can) (?:i|we) (?:sound|look|seem|feel) (?:more )?(?:confident|calm|professional|relaxed)|(?:can|could) (?:i|we) (?:object|complain|appeal|refuse|stop it)|how (?:do|should|can) (?:i|we) budget|what should (?:i|we) expect|will (?:she|he|they|i|we) (?:get|have) enough \w+|how long should (?:i|we) (?:train|wait|practise|practice|study|leave it|give it)|how (?:can|do|could) (?:i|we) (?:improve|boost|increase|fix|speed up) (?:it|this|that|the \w+)|what (?:breed|kind|type|sort|size|model) (?:would|should|will|might) (?:suit|work|fit)|what (?:actually|really) works|what (?:can|could|should) (?:i|we) use|how (?:do|can) (?:i|we) keep going|do (?:i|we) (?:have|need) to(?= *\?* *$)|what else (?:can|could|should) (?:i|we) (?:do|try)|what happens (?:now|next)|how (?:do|can) (?:i|we) (?:concentrate|focus|stay focused|remember)|should (?:i|we) give (?:him|her|them) (?:medicine|something|calpol|paracetamol|ibuprofen|anything)|(?:is|are) (?:he|she|they|it) going to be (?:ok|okay|alright|all right|fine)|how (?:do|can) (?:i|we) keep (?:it|them|the \w+|cats|foxes|pests) (?:away|off|out)|how much (?:does|do|will|would|should) .{1,30} cost|(?:does|will|would) it hurt|should (?:i|we) (?:support|back|help|encourage|stop|allow) (?:him|her|them)|what (?:can|could|should) (?:i|we) (?:make|cook|serve|bake)|how (?:do|can) (?:i|we) get (?:the )?(?:best|a good|more|a better) (?:price|deal)|(?:will|would) (?:he|she|they|it) be (?:ok|okay|alright|all right|fine)|how (?:do|should|can) (?:i|we) (?:talk about|discuss|structure|plan|write|organi[sz]e) (?:it|this|that)|what (?:plants|flowers|vegetables|trees|shrubs) (?:will|would|can|could) (?:grow|do well|work|survive)|what should (?:my|the|our) \w+ look like|(?:can|could) (?:i|we) get (?:them|it|those|these) back|what size (?:does|do|should|would) \w+|what size (?:bike|shoe|bed|tv|pot)|any (?:exercises|ideas|tricks|activities|games|tips)\b|how (?:do|can) (?:i|we) get (?:my|our|the|it) \w+ back|where(?:'s| is| are) (?:a )?good (?:place|places)|where can (?:i|we) (?:save|cut|go|find|get)|what should (?:i|we) (?:include|put|write|mention|add|leave out)|how (?:do|should|can) (?:i|we) (?:ask|request|word it|go about it|phrase it|apply)(?= *\?* *$)|how (?:do|can|could) (?:i|we) make (?:it|this|things|the move) (?:easier|better)|how (?:do|can|should) i do (?:it|this|that)(?: kindly| well| properly| right| nicely)?|what(?:'s| is) the best (?:route|way|plan|place to start)|"
                    r"(?:are|is) (?:they|it|this) (?:hard|easy|difficult|a lot of work) to (?:look after|keep|care for|do|learn|maintain)|where (?:should|could|can) (?:i|we) (?:start|begin|go|look)|what should (?:i|we) (?:check|look for|look out for|ask|watch out for)|what (?:colou?rs?|paint|style|games?|things|kind) (?:would|should|will|could|can) (?:work|i use|we use|go|i play|we play|suit)|how (?:should|do|can) (?:i|we) prepare|which (?:one|\w+) (?:is (?:the )?best|is easiest|should (?:i|we|she|he) (?:start|choose|pick|get))|how (?:do|can) (?:i|we) (?:move on|get over (?:it|this|that)|let (?:it|this) go|stop thinking about it)|what (?:do|should|will) (?:i|we) (?:need to )?(?:buy|get|bring|pack)|how (?:do|can|should) (?:i|we) (?:best )?(?:support|help|comfort|cheer up|be there for) (?:her|him|them|my \w+)|how (?:do|can|should) (?:i|we) (?:tell|ask|say it to|explain (?:it )?to|talk to|bring it up with) (?:her|him|them|my \w+)|how (?:do|can|will) (?:i|we) (?:survive|cope with|get through|deal with|handle|manage)|what (?:should|do|can|could) (?:i|we) say|how (?:do|should|can) (?:i|we) (?:respond|react|reply)|what(?:'s| is| are) (?:expected of me|my (?:job|duties|role))|what does (?:a|the) [a-z ]{3,25} do|"
                    r"how much should (?:i|we) (?:save|put aside|put away|set aside|budget)|"
                    r"how (?:do|can|should) (?:i|we) (?:get rid of|clean|fix|stop|prevent|treat|sort|avoid|start|begin|get started)(?: (?:it|this|that|them))?|where do (?:i|we) (?:start|begin)|"
                    r"what should (?:i|we) (?:do|eat|take|use|try|bake|make|cook|read|watch|play|learn)(?: next)?|what should (?:she|he|they) eat|what can (?:i|she|he|they) eat|how do i make (?:it|them) (?:better|work)|help)\b.{0,40}\?*\s*$")
OR_Q = re.compile(r"(?i)^\s*(?:an? |the )?[a-z-]+(?: [a-z-]+)? or (?:an? |the )?[a-z-]+(?: [a-z-]+)?\s*\?\s*$")
TAKE_Q = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:should i take (?:something|anything|a painkiller|painkillers|paracetamol|ibuprofen|aspirin|medicine|tablets|an antacid)|"
                    r"what (?:can|should|could) i take|can i take (?:something|anything|paracetamol|ibuprofen|painkillers)|is there (?:something|anything) i can take)\b.{0,30}\?*\s*$")
_OTC = (" Follow the dose on the pack, don't take more than one product containing the same medicine, and ask a pharmacist first if you're pregnant, "
        "take other medicines, or have stomach, kidney, liver or heart problems or asthma (ibuprofen isn't suitable for everyone).")
PAIN = {
    'headache': "For an ordinary headache, yes, a simple painkiller usually helps: paracetamol, or ibuprofen with food." + _OTC +
                " Water, something to eat and a short break from screens help too. If headaches come most days, see a doctor rather than taking painkillers daily.",
    'sore_throat': "Yes: paracetamol or ibuprofen ease the pain and any temperature, and throat lozenges or sprays help for a short while." + _OTC + " Antibiotics don't help viral sore throats.",
    'back_pain': "Yes: paracetamol or ibuprofen (or ibuprofen gel rubbed on the sore area) can make it easier to keep moving, which is what actually helps it heal." + _OTC,
    'heartburn': "Yes: an antacid from the pharmacy (chewable tablets or liquid) usually works within minutes; for frequent heartburn a pharmacist can suggest an acid-reducing medicine." + _OTC,
}
DURATION_Q = re.compile(r"(?i)^\s*(?:so\s+|and\s+)?(?:when (?:will|does|do) (?:it|this|that|the \w+) (?:stop|get better|go away|ease|end|pass|stop hurting)\b.{0,20}\?*\s*$)|^\s*(?:so\s+|and\s+)?how long (?:will|does|do|is|should|can) (?:it|this|that|they|jet ?lag|the \w+) (?:last|take|go on|be)\b.{0,30}\?*\s*$")
DECIDE_Q = re.compile(r"(?i)^\s*(?:so\s+|and\s+|but\s+)?(?:should i (?:replace|buy|get|fix|repair|change|upgrade|call|bin|throw|switch|quit|leave|move)(?![a-z])|should (?:i|we) let (?:him|her|them)|should (?:i|we) (?:talk|speak) to (?:the |her |his |their |my )?(?:teacher|school|head ?teacher|principal|manager|boss|hr|doctor|gp|landlord|neighbou?r|parents)|should i (?:stop|keep|carry on|give up) (?:running|training|exercising|going|playing|using it)|should (?:i|we) (?:take (?:it|the \w+|(?:his|her|their) \w+) away|ban (?:it|the \w+)|confiscate)|can i (?:cut|trim|remove|chop) (?:it|them|the|those|back)|am i allowed to|can i (?:appeal|challenge|dispute|contest|fight|claim|get (?:a refund|my money back)|complain)|is it legal to|can i (?:fix|do|repair|replace|change) (?:it|this|that)|is (?:that|it|this) (?:crazy|mad|stupid|silly|a mistake|a bad idea|irresponsible|selfish|a good idea|reckless|realistic)|am i (?:crazy|mad|being silly|being stupid)|is it worth (?:it|fixing|replacing|repairing|getting|buying)|would it be worth it|is (?:it|that) a good idea|should i (?:go for it|do it|get one)|do i need (?:a new|to replace))\b.{0,40}\?*\s*$")
QUESTION = re.compile(r"\?\s*$")


def _days(text):
    m = re.search(r"(?i)\bfor (?:about |nearly |over |almost )?(\d+|a|one|two|three|four|five|six|seven|ten) (day|days|week|weeks)\b", text)
    if not m:
        return None
    n = {'a': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'ten': 10}.get(m.group(1).lower())
    n = int(m.group(1)) if n is None else n
    return n * (7 if m.group(2).lower().startswith('week') else 1)


PROBLEMS = [
    dict(
        name='sore_throat',
        stmt=r"\bsore throat\b|\bthroat (?:is |'s )?(?:really |so |very )?(?:sore|hurts|killing me|is killing me|feels raw)\b|\bmy throat hurts\b",
        react=("Sorry, that's miserable. Most sore throats are caused by a virus and clear up by themselves within about a week. What helps meanwhile: "
               "warm drinks with honey and lemon (or cold drinks and ice lollies, if those feel better), gargling warm salt water, lozenges, rest, "
               "and paracetamol or ibuprofen if they're suitable for you.\n\nDo you have a temperature, or any white patches at the back of your throat?"),
        causes=[(r"hurts? to swallow|painful to swallow|can'?t swallow|swallowing hurts",
                 "Pain when swallowing is very common with a sore throat. Soft foods, cool drinks and taking a painkiller about 30 minutes before eating make it easier. "
                 "If you can't swallow your own saliva or start drooling, that needs urgent help."),
                (r"fever|temperature|hot and cold|shivery|chills",
                 "A temperature usually means your body is fighting an infection, most often a virus. Rest, fluids and paracetamol or ibuprofen help. "
                 "A high temperature with white patches on the tonsils and no cough can be a bacterial throat infection, which a doctor or pharmacist can check."),
                (r"white (?:patches|spots)|pus|swollen (?:tonsils|glands)",
                 "White patches with swollen tonsils can be tonsillitis, sometimes bacterial. It's worth having a pharmacist or doctor look, especially with a fever.")],
        serious=("Usually not yet: most sore throats get better within a week with home care. Do see a doctor (or a pharmacist first) if:\n\n"
                 "- it's not getting better after about a week, or keeps coming back;\n"
                 "- you have a high temperature or feel very unwell;\n"
                 "- there are white patches on your tonsils with a fever and no cough;\n"
                 "- the pain is much worse on one side, or your jaw is hard to open;\n"
                 "- you have a weakened immune system.\n\n"
                 "**Get urgent help** if you have trouble breathing, can't swallow your saliva, or are drooling.{days}"),
        days_note=" At {n} days with pain on swallowing but no other warning signs, it's reasonable to keep looking after it at home for a few more days.",
        help=None,
    ),
    dict(
        name='back_pain',
        stmt=r"\b(?:my )?(?:lower |upper )?(?:back|neck|shoulders?)(?: is| are|'s)? (?:really |so |very |)(?:hurts?|hurting|aches?|aching|sore|stiff|killing me|in pain)\b|\b(?:back|neck) ?(?:ache|pain)\b",
        react=("Sorry, that's wearing. Most everyday back and neck pain comes from muscles stiffening or being strained, and it gets better by keeping gently moving "
               "rather than resting. Heat on the sore area and simple painkillers help in the meantime.\n\nDo you sit a lot during the day, or did it start after lifting or a sudden movement?"),
        causes=[(r"desk|sit(?:ting)? (?:all day|a lot|for hours)|computer|laptop|office|work from home|wfh|gaming",
                 "That's one of the most common causes: hours in one position stiffen the back, whatever your posture. The biggest fixes are moving often "
                 "(stand up or walk for a minute or two every 30 to 45 minutes) and setting up the desk: screen at eye level, feet flat, hips a little higher "
                 "than knees, and the chair supporting your lower back. A laptop on its own almost always makes you hunch, so a stand or a separate keyboard helps."),
                (r"lift|lifted|lifting|moved (?:a |some )?(?:box|furniture|sofa)|bent down|twisted",
                 "That sounds like a muscle strain. They feel alarming but usually ease within a few days to a few weeks. Keep moving gently, use heat, and avoid heavy lifting for a while.")],
        serious=("Most back pain isn't serious and improves within a few weeks. See a doctor if it's not improving after a few weeks or it stops you working or sleeping. "
                 "**Get urgent help** if you have numbness around your bottom or genitals, trouble controlling your bladder or bowels, weakness in your legs, "
                 "a fever with back pain, or pain after a fall or accident."),
        help=("What helps desk-related back pain most:\n\n"
              "1. **Move little and often**: stand up, walk to get water or stretch every 30 to 45 minutes. A timer helps.\n"
              "2. **Set up the desk**: top of the screen at eye level, elbows at about 90 degrees, feet flat, a cushion or rolled towel behind your lower back.\n"
              "3. **Gentle stretches** a few times a day: knee-to-chest, cat-cow, and slow shoulder rolls.\n"
              "4. **Strengthen** over the weeks: walking, swimming, pilates or simple core exercises like bridges make the back more resilient.\n"
              "5. **Heat** (a hot water bottle or warm shower) eases stiffness, and simple painkillers can help you keep moving.\n\n"
              "Most people notice a difference within a couple of weeks of moving more."),
    ),
    dict(
        name='heartburn',
        stmt=r"\bheartburn\b|\bacid reflux\b|\breflux\b|\bindigestion\b|\bburning (?:in|feeling in) my (?:chest|throat)\b",
        react=("That's uncomfortable. Heartburn happens when stomach acid comes back up into the food pipe. It's very common, especially after big, fatty or late meals. "
               "An antacid from the pharmacy usually eases it quickly.\n\nDoes it happen mostly at night, or after particular foods?"),
        causes=[(r"eat late|late dinner|eat (?:right )?before bed|late at night|go to bed (?:right )?after|lie down after",
                 "That's very likely a big part of it. Lying down with a full stomach makes it much easier for acid to flow back up. "
                 "Try to finish eating about three hours before bed, and if you do eat late, keep it small and not too fatty."),
                (r"coffee|alcohol|wine|beer|spicy|chocolate|fatty|fried|tomato|citrus|fizzy|smok",
                 "That's a common trigger. Coffee, alcohol, spicy, fatty or fried food, chocolate, tomatoes, citrus and fizzy drinks all make heartburn worse for many people. "
                 "Try cutting the likely one for a week or two and see if it changes.")],
        serious=("Occasional heartburn isn't a worry. See a doctor if you get it most days for three weeks or more, it doesn't respond to pharmacy treatments, or you're over 55 "
                 "and it's new. **Get help promptly** if you have trouble swallowing, are losing weight without trying, vomiting, or have black stools. "
                 "Chest pain that spreads to your arm, jaw or back, or comes with breathlessness or sweating, needs emergency help, because it can be the heart."),
        help=("What usually helps heartburn:\n\n"
              "1. **Eat earlier**: finish your last meal about three hours before bed.\n"
              "2. **Smaller meals**, eaten slowly, rather than one big one.\n"
              "3. **Notice your triggers**: common ones are coffee, alcohol, spicy or fatty food, chocolate, tomatoes and fizzy drinks.\n"
              "4. **Raise the head of your bed** by 10 to 20 cm (blocks under the legs, not just extra pillows).\n"
              "5. **Loose clothes** around the waist, and losing a little weight if you're carrying extra, both reduce pressure on the stomach.\n"
              "6. **Antacids** from the pharmacy work quickly; a pharmacist can suggest something stronger if you need it often.\n\n"
              "If it's happening most days for a few weeks, see a doctor."),
    ),
    dict(
        name='headache',
        stmt=r"\b(?:i ?(?:keep getting|get|have|'ve got|have got|'ve been getting|have been getting|'ve had|have had|had|woke up with|'ve been having|have been having) (?:a |lots of |a lot of |bad |these |this |an awful |a terrible |a splitting)?(?:headaches?|migraines?))\b|\bmy head (?:hurts|is pounding|is killing me)\b|\bheadaches? (?:every|in the|most)\b",
        react=("Sorry, those are draining. Common causes of regular headaches are not drinking enough water, too much or too little caffeine, long stretches at a screen, "
               "skipped meals, poor sleep and stress. Do they come at a particular time of day, and how much coffee or tea do you usually have?"),
        causes=[(r"coffee|caffeine|energy drinks?|cola|tea",
                 "That could well be it. Caffeine causes headaches in two ways: too much of it, and withdrawal as it wears off. An afternoon headache after morning coffees "
                 "is a classic withdrawal pattern. Cut down gradually over a week or two (sudden stopping causes headaches too), have water alongside each coffee, "
                 "and see whether they ease."),
                (r"screen|computer|laptop|phone|reading",
                 "Long screen time is a common cause: eye strain and holding your head still for hours. Take a short break every 20 to 30 minutes, check the screen isn't too bright, "
                 "and it may be worth an eye test."),
                (r"(?:didn'?t|did not|couldn'?t|haven'?t) sleep|slept (?:badly|poorly|terribly|little)|bad night|poor sleep|no sleep|late night",
                 "Poor sleep is one of the most common headache triggers, and it usually eases once you've caught up. Drink a big glass of water, eat something, "
                 "get some fresh air, and plan an early night. If you need it, a simple painkiller like paracetamol or ibuprofen (if they're suitable for you, following the label) usually helps."),
                (r"skip (?:lunch|breakfast|meals?)|don'?t eat|forget to eat|not eating",
                 "Skipping meals is a common trigger: low blood sugar brings on headaches. Regular meals and snacks often fix it."),
                (r"don'?t drink (?:much )?water|not enough water|dehydrat",
                 "Not drinking enough is one of the most common causes. Keep a bottle of water on your desk and aim to sip through the day.")],
        serious=("Most headaches aren't serious. See a doctor if you're getting them often, they're getting worse, or painkillers are needed more than a couple of days a week "
                 "(overusing them can itself cause headaches). **Get urgent help** for a sudden, very severe headache (the worst you've ever had), a headache with fever and a stiff neck or rash, "
                 "after a head injury, or with weakness, confusion, slurred speech or changes in vision."),
        help=("What helps regular headaches:\n\n"
              "1. **Water**: a glass with each meal and a bottle on the desk.\n"
              "2. **Steady caffeine**: if you have a lot, cut down slowly; if you have it, keep the timing regular.\n"
              "3. **Screen breaks** every 20 to 30 minutes, and an eye test if it's been a while.\n"
              "4. **Regular meals**, and a consistent sleep time.\n"
              "5. **A headache diary** for two weeks (time, food, drink, sleep, screen) often shows the pattern.\n\n"
              "If they keep coming, a doctor can help work out the type and the right treatment."),
    ),
    dict(
        name='diabetes',
        stmt=r"\b(?:diagnosed with|has|have|got|developed) (?:type ?[12] |pre-?|gestational )?diabetes\b|\bdiabetes diagnosis\b",
        react=("That's a lot to take in, but it's very manageable, and lots of people live well with it for decades. For type 2 in particular, food, movement and, if needed, "
               "medication make a real difference. Do you know if it's type 1 or type 2, and how are they feeling about it?"),
        causes=[],
        serious=("Their doctor or diabetes nurse will set up regular checks (blood sugar, eyes, feet and kidneys), and it's worth going to all of them. "
                 "Get help promptly for very high or very low blood sugar symptoms: extreme thirst, confusion, vomiting, or shakiness and sweating that doesn't settle with sugar."),
        help=("Eating well with diabetes is mostly ordinary healthy eating, done consistently:\n\n"
              "1. **The plate method**: half the plate vegetables, a quarter protein (fish, chicken, eggs, beans, tofu), a quarter starchy carbs.\n"
              "2. **Choose slower carbs**: wholegrain bread, brown rice, oats, beans and lentils raise blood sugar more gently than white bread, sugary cereals or pastries.\n"
              "3. **Cut down on sugary drinks** and fruit juice; water, tea and coffee without sugar are best.\n"
              "4. **Regular meals** rather than skipping and then eating a lot.\n"
              "5. **Watch portion sizes** of carbs rather than banning them.\n"
              "6. **Fruit is fine** in sensible portions, ideally whole rather than juiced.\n\n"
              "A structured education course (most health services offer one free after diagnosis) and a dietitian can tailor this to her, "
              "especially if she takes medication that can cause low blood sugar."),
    ),
    dict(
        name='car_wont_start',
        stmt=r"\bcar (?:won'?t|wont|will not|doesn'?t|didn'?t|did not) (?:start|turn on|turn over)\b|\b(?:car|engine) (?:is dead|died)\b|\bcar battery (?:is )?(?:dead|flat)\b",
        react=("Annoying! The most common causes, roughly in order: a flat or weak battery (especially in cold weather or if the car sat for a while), a loose or corroded "
               "battery connection, the key fob or immobiliser, and less often the starter motor or a fuel problem.\n\n"
               "When you turn the key, does it click, crank slowly, crank normally without starting, or do nothing at all?"),
        causes=[(r"click",
                 "A clicking sound almost always means the battery is flat or weak, or a battery connection is loose: there's enough power to work the starter's switch "
                 "but not to turn the engine. Try a jump start, and check that the battery terminals are tight and free of white or green crust. If it starts, drive for "
                 "30 minutes or more to recharge it, and get the battery tested: batteries older than about four or five years often need replacing."),
                (r"cranks? (?:slowly|slow)|turns over slowly|struggl",
                 "A slow crank usually means a weak battery, often from cold weather or age. A jump start should get you going; then get the battery tested."),
                (r"cranks? (?:normally|fine|but)|turns over (?:but|fine)|won'?t catch|won'?t fire",
                 "If it cranks normally but won't fire, the battery is fine and the problem is fuel or ignition: check you haven't run low on fuel, and if not, it's one for a mechanic."),
                (r"nothing|no lights|dashboard (?:is )?dead|completely dead",
                 "Nothing at all usually means the battery is completely flat or disconnected. Check the terminals, then try a jump start. If the key fob is old, its battery can also stop the car recognising the key.")],
        serious=("It's not dangerous in itself: it's a battery problem far more often than anything else. Don't keep trying to start it over and over, as that drains the battery further. "
                 "If a jump start doesn't work, or it keeps happening, a mechanic or breakdown service can test the battery, alternator and starter."),
        help=("What to do now:\n\n"
              "1. **Try a jump start** with jump leads and another car, or a portable jump starter.\n"
              "2. **Check the battery terminals** are tight and clean.\n"
              "3. If it starts, **drive for 30 minutes or more** to recharge the battery.\n"
              "4. **Get the battery tested** (many garages and parts shops do it free): if it's four or five years old, replacing it is usually the fix.\n"
              "5. If it won't jump-start, call a breakdown service or mechanic."),
    ),
    dict(
        name='engine_light',
        stmt=r"\b(?:check engine|engine (?:warning|management)|engine) light\b|\bwarning light (?:came on|is on|on the dashboard)\b|\bdashboard light\b",
        react=("A check-engine light means the car's computer has logged a fault. It can be anything from a loose fuel cap to a sensor or a misfire. "
               "Is the light steady or flashing, and is the car driving normally?"),
        causes=[(r"drives? (?:fine|normally|ok|okay)|runs? (?:fine|normally|ok|okay)|seems fine|no difference",
                 "That's a good sign. A steady light with the car driving normally is usually something minor, like a sensor or the fuel cap not clicked shut. "
                 "Check the cap first. Then get the fault code read soon: many garages and parts shops do it cheaply or free, or a basic OBD2 reader costs little."),
                (r"flash|blink",
                 "A flashing check-engine light usually means the engine is misfiring, which can quickly damage the catalytic converter. Drive gently to somewhere safe and get it checked as soon as possible."),
                (r"shak|judder|jerk|rough|losing power|lost power|smoke|smell",
                 "With rough running, loss of power or smoke, don't keep driving: get it checked as soon as you can, because that's more likely to be a misfire or something mechanical.")],
        serious=("If the light is **steady** and the car drives normally, it's usually fine to keep driving for a short while, but get the code read within a week or two. "
                 "If it's **flashing**, or the car shakes, loses power, smokes, or the temperature or oil warning comes on too, stop when it's safe and get it checked before driving further."),
        help=("What to do:\n\n1. **Check the fuel cap** is tight (a loose one is a common cause), then drive normally for a few days to see if the light goes off.\n"
              "2. **Get the fault code read**: garages and many parts shops do it cheaply, or a basic OBD2 reader is inexpensive.\n"
              "3. **Book it in** if the code points to something real, or if the light stays on.\n"
              "4. **Stop driving** if it starts flashing or the car runs badly."),
    ),
    dict(
        name='brakes',
        stmt=r"\b(?:squeal|squeak|grind|scrape)s? (?:when|as) i (?:brake|stop|slow down)\b|\bbrakes? (?:are |is )?(?:squealing|squeaking|grinding|making (?:a )?(?:noise|sound)|noisy)\b|\bnoise when (?:i )?brak",
        react=("Brake noise is common and usually means the pads are wearing. Many pads have a small metal tab that squeals on purpose when they get thin. "
               "Is it a high squeal, or more of a grinding or scraping sound? And does the car pull to one side or feel different when you brake?"),
        causes=[(r"squeal|squeak|high",
                 "A high squeal when braking is most often the pad wear indicator telling you the pads are getting thin, or sometimes just dust or moisture (especially first thing in the morning)."),
                (r"grind|scrap|metal",
                 "Grinding usually means the pads are worn down to the metal and are damaging the discs. Get it checked straight away.")],
        serious=("A squeal usually isn't an immediate danger, but it's a warning: get the brakes checked within a week or two. **Don't keep driving** and get them checked straight away if there's "
                 "grinding or scraping, the pedal feels soft or goes lower than usual, the car pulls to one side, or you feel vibration through the pedal."),
        help=("Book the car into a garage for a brake check: replacing pads is a routine, fairly cheap job, and doing it early avoids damaging the discs, which costs much more."),
    ),
    dict(
        name='car_noise',
        stmt=r"\bcar (?:is making|makes|has started making) (?:a |this )?(?:weird|strange|funny|odd|loud|new|horrible|rattling|knocking|whining|clunking) ?(?:noise|sound)\b",
        react=("Car noises are easier to pin down if you notice when they happen. Is it when you brake, turn, accelerate, go over bumps, or all the time? And is it a squeal, a grind, a knock, a rattle or a hum?"),
        causes=[(r"brak",
                 "A noise when braking usually comes from the brake pads: a squeal often means they're getting thin (many have a metal tab that squeals on purpose), and grinding means they're worn right down. Get the brakes checked soon."),
                (r"turn|steer",
                 "A noise when turning often comes from the CV joints (a clicking on tight turns), the power steering (a whine) or the suspension. Worth getting checked soon."),
                (r"bump|pothole",
                 "Clunks or knocks over bumps usually point to the suspension: worn links, bushes or shock absorbers. Not usually an emergency, but get it checked."),
                (r"accelerat|speed up|rev",
                 "A noise when accelerating can be the exhaust, a belt or the engine mounts. A garage can usually spot it quickly on a test drive.")],
        serious=("It depends on the noise. **Stop and get it checked before driving further** if it comes with a warning light, grinding when braking, a soft brake pedal, smoke, "
                 "a burning smell, or the steering feeling wrong. A squeal or rattle without those is usually fine to drive to a garage soon."),
        help=("Note when it happens (braking, turning, bumps, accelerating, all the time) and what it sounds like, then book a garage check and describe that. If you can, record it on your phone."),
    ),
    dict(
        name='cake_sank',
        stmt=r"\bcakes? (?:sank|sunk|has sunk|collapsed|fell|dipped|went flat|is sunken|sinks|keeps? sinking|always sinks|is sinking)\b|\bsank in the middle\b",
        react=("That's frustrating after all the effort, but it's one of the most common baking problems. The usual causes are: opening the oven too early, the cake being "
               "slightly underbaked, too much baking powder or soda, the oven not being hot enough, or overbeating the batter. Did anything like that happen?"),
        causes=[(r"open(?:ed)? the (?:oven )?door|opened the oven|checked (?:on )?it|peeked",
                 "Yes, that's very likely the culprit. Opening the door in the first two-thirds of the baking time lets cold air in before the cake's structure has set, "
                 "so the rising middle collapses. Next time, wait until at least three-quarters of the time is up, then test with a skewer in the centre: it should come out clean."),
                (r"(?:too much|extra|more) (?:baking powder|baking soda|bicarb|raising agent|self.raising)",
                 "That's likely it. Too much raising agent makes the cake rise fast and high, then collapse because the structure can't hold it. Measure it level, with proper measuring spoons."),
                (r"underbaked|undercooked|gooey|raw|wet in the middle|took it out early",
                 "That's the most common cause: if the middle hasn't set, it sinks as it cools. Bake a little longer and test the centre with a skewer."),
                (r"fan oven|fan-assisted|fan assisted|convection",
                 "That could well be it. Fan ovens cook hotter and faster than the temperature on the dial, so most recipes need it about 20 degrees C lower (for example 160 C fan instead of 180 C). "
                 "Too hot, and the outside sets while the middle rises fast and then collapses. Turn it down 20 degrees, bake on the middle shelf, and check with a skewer near the end."),
                (r"oven (?:is|was|runs?) (?:cold|cool|not hot)|lower temperature",
                 "An oven running cool means the cake rises before it sets, then sinks. An oven thermometer is a cheap way to check the real temperature."),
                (r"beat|mixed? (?:it )?(?:a lot|too much|for ages)|electric mixer",
                 "Overmixing after adding the flour can make it rise and fall. Mix just until the flour disappears.")],
        serious=None,
        help=("For a cake that doesn't sink:\n\n1. **Don't open the oven** until at least three-quarters of the baking time.\n2. **Check your oven temperature** with an oven thermometer.\n"
              "3. **Measure raising agents level** with proper spoons.\n4. **Test the centre** with a skewer before taking it out.\n5. **Mix gently** once the flour goes in.\n\n"
              "A sunken cake still tastes good: fill the dip with cream and fruit and nobody will know."),
    ),
    dict(
        name='cookies_spread',
        stmt=r"\bcookies? (?:spread|spreads|went flat|are (?:too )?flat|came out flat|are too thin|ran)\b|\bbiscuits? (?:spread|went flat|are flat)\b",
        react=("Flat, spreading cookies usually come down to the butter being too soft or melted, the dough being too warm, not quite enough flour, or a baking tray that was still hot. "
               "How did you add the butter?"),
        causes=[(r"melted|melt|warm butter|soft butter|very soft",
                 "Yes, that's the main reason. Melted butter makes a loose dough that spreads before the cookies set. Use butter that's soft but still cool (it should dent when pressed, not be greasy), "
                 "and chill the shaped dough for 30 to 60 minutes before baking. If a recipe does call for melted butter, chilling the dough is essential."),
                (r"hot (?:tray|pan|baking sheet)|same tray|reused",
                 "A hot tray starts melting the dough before it goes in the oven. Let trays cool between batches, or rotate two."),
                (r"less flour|not enough flour|scooped|cup",
                 "Too little flour is a common cause, especially measuring by cups. Weigh it if you can, or spoon it into the cup and level it.")],
        serious=None,
        help=("To stop cookies spreading:\n\n1. **Use cool, softened butter**, not melted.\n2. **Chill the dough** for 30 to 60 minutes (or overnight) before baking.\n"
              "3. **Weigh the flour**, or spoon and level it.\n4. **Cool trays** between batches, and use baking paper rather than greasing.\n"
              "5. **Make sure the oven is fully preheated**."),
    ),
    dict(
        name='bread_rise',
        stmt=r"\b(?:bread|dough|loaf) (?:never|doesn'?t|won'?t|didn'?t|did not|does not|isn'?t|is not|wouldn'?t|hasn'?t) (?:rise|rises|rising|risen)\b|\bbread is (?:always |so |really |)(?:dense|flat|heavy)\b",
        react=("Bread that won't rise is almost always about the yeast or the temperature. The usual causes: water that's too hot (it kills yeast) or too cold, old or inactive yeast, "
               "a cold kitchen, not enough rising time, or salt sitting directly on the yeast. What kind of yeast do you use, and how warm is your kitchen?"),
        causes=[(r"fresh yeast",
                 "Fresh yeast is great but fragile: it only keeps about two weeks in the fridge, and it should be beige, crumbly and smell pleasantly yeasty, not grey, sticky or sour. "
                 "Crumble it into lukewarm liquid (about body temperature: warm on your wrist, never hot), and check it foams within 10 minutes. If it doesn't, it's dead. "
                 "Use about twice the weight of fresh yeast as you would dried."),
                (r"dried yeast|dry yeast|instant yeast|easy.bake|fast.action|sachet",
                 "Dried yeast loses strength once opened and past its date. Test it: a teaspoon in warm water with a pinch of sugar should foam within 10 minutes."),
                (r"hot water|boiling|very warm",
                 "That's very likely it: water above about 45 degrees C kills yeast. Use lukewarm water, comfortable on your wrist."),
                (r"cold (?:kitchen|house|flat)|cold in|winter|fridge",
                 "A cold kitchen slows yeast a lot. Put the dough somewhere warm (near a radiator, or in the oven with just the light on) and give it longer: it may need two to three hours."),
                (r"salt",
                 "Salt directly on yeast slows or kills it. Mix the salt into the flour first, and keep it away from the yeast until everything is combined.")],
        serious=None,
        help=("For bread that rises:\n\n1. **Check the yeast is alive**: it should foam in warm water within 10 minutes.\n2. **Lukewarm liquid only**: warm on your wrist, never hot.\n"
              "3. **Keep salt away from the yeast** until mixed.\n4. **A warm spot** to prove, and rise until doubled, not by the clock: in a cold kitchen it can take three hours.\n"
              "5. **Knead enough** (about 10 minutes by hand) so the dough is smooth and stretchy."),
    ),
    dict(
        name='start_running',
        stmt=r"\b(?:i )?(?:want to|would like to|am going to|'m going to|plan to|need to) (?:start|get into|take up|begin) (?:running|jogging)\b|\bcouch to 5k\b|\b(?:start|starting) to run\b",
        react=("Good for you! The secret is starting slower than you think you need to. Most beginners do best with walk-run intervals, three times a week, building up over "
               "about nine weeks (that's what Couch to 5K does). What's your starting point: do you walk much at the moment?"),
        causes=[(r"overweight|heavy|big|unfit|out of shape|haven'?t exercised|never run",
                 "You can absolutely start, and lots of people do it from exactly that point. Begin with brisk walking for a week or two, then add short jogs: 1 minute jogging, 2 minutes walking, "
                 "repeated for 20 minutes, three times a week. Go slowly enough that you could talk. Good running shoes help protect your knees, and mixing in cycling or swimming "
                 "spreads the load. If you have a heart condition, high blood pressure or joint problems, check with your doctor first.")],
        serious=("Running is safe for most people. Check with a doctor first if you have a heart condition, chest pain on exertion, high blood pressure, diabetes, or joint problems. "
                 "Stop and get checked if you get chest pain, dizziness or unusual breathlessness."),
        help=("A simple way to begin:\n\n"
              "1. **Weeks 1 to 2**: brisk 20 to 30 minute walks, three times a week.\n"
              "2. **Weeks 3 to 4**: walk-run intervals: 1 minute easy jog, 2 minutes walk, for 20 minutes.\n"
              "3. **Then build slowly**: lengthen the jogs a little each week (no more than about 10 percent more in total per week).\n"
              "4. **Go slow enough to talk**: if you can't speak, slow down or walk.\n"
              "5. **Rest days** between runs, and good, properly fitted shoes.\n"
              "6. **A free app** like Couch to 5K talks you through each session.\n\n"
              "Expect some aches at first; sharp or worsening pain is a sign to rest and get it checked."),
    ),
    dict(
        name='fitness_home',
        stmt=r"\b(?:get fit|exercise|work out|get in shape|build strength|lose weight) (?:at home|without (?:a |the )?gym)\b|\bhate (?:the )?gym\b|\bcan'?t afford (?:a |the )?gym\b",
        react=("You don't need a gym at all. Bodyweight exercise, walking and a few cheap bits of kit can get you properly fit. Do you prefer something quick and intense, "
               "or steady and gentle, and how much time do you have most days?"),
        causes=[(r"\b(?:4\d|5\d|6\d|7\d)\b|forties|fifties|sixties|older",
                 "Great age to start: strength training matters more as we get older, for bones, joints and energy. Start gently, warm up properly, and build up week by week.")],
        serious=("Exercise is safe for most people. If you have a heart condition, chest pain, dizziness, high blood pressure or joint problems, check with your doctor before starting something new."),
        help=("A simple home routine, three times a week, about 25 minutes:\n\n"
              "1. **Warm up** for 5 minutes: march on the spot, arm circles, gentle squats.\n"
              "2. **Circuit**, 2 to 3 rounds: 10 squats (to a chair if needed), 8 to 10 push-ups (against a wall or the kitchen counter to start), "
              "10 glute bridges, 20-second plank (on your knees is fine), 10 step-ups on a stair each leg.\n"
              "3. **Cool down** with stretches.\n\n"
              "On other days, a brisk 30-minute walk. Free follow-along videos on YouTube are good for variety, and a pair of resistance bands is a cheap way to progress. "
              "Add a few reps or a round each week."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 2: home, tech, pets, food, travel, work
PROBLEMS += [
    dict(
        name='phone_battery',
        stmt=r"\b(?:phone|iphone|android|laptop)(?:'s)? battery (?:dies|drains|runs out|goes|doesn'?t last|is (?:terrible|awful|bad|rubbish|dying))\b|\bbattery (?:dies|drains) (?:really |so |very |too )?fast\b",
        react=("That's frustrating. Batteries wear out with age: after two or three years most phones hold noticeably less charge. Settings and a few apps can drain it fast too. "
               "How old is the phone, and did it start suddenly or gradually?"),
        causes=[(r"\b(?:two|three|four|five|2|3|4|5) years?\b|old",
                 "At that age it's very likely the battery itself: lithium batteries lose capacity with every charge cycle, and by two or three years many are down to 80 percent or less. "
                 "Check the battery health in settings (on iPhone: Settings > Battery > Battery Health; on many Androids under Battery or Device care)."),
                (r"sudden|update|new app|since",
                 "A sudden change often comes from an update or an app misbehaving. Check which apps use the most battery in settings, update or remove the worst one, and restart the phone.")],
        serious=None,
        help=("What to do:\n\n1. **Check battery health** in settings. Below about 80 percent, a **battery replacement** is the real fix, and much cheaper than a new phone "
              "(official repair or a reputable shop, often for a fraction of the price).\n2. **Find greedy apps** in the battery settings and restrict their background activity.\n"
              "3. **Lower screen brightness**, use dark mode, and turn off location and Bluetooth when you don't need them.\n4. **Update** the phone and apps.\n\n"
              "If the phone is otherwise fine, replace the battery rather than the phone; replace the phone only if it's also slow, out of updates, or the repair costs too much."),
        serious_q_help=True,
    ),
    dict(
        name='wifi',
        stmt=r"\b(?:wifi|wi-fi|internet|broadband|connection) (?:keeps |is |)(?:dropping|cutting|going) ?(?:out|off)?\b|\b(?:wifi|wi-fi|internet|broadband) (?:is |)(?:so |really |very |)(?:slow|patchy|terrible|awful|unreliable)\b",
        react=("Annoying, especially when it's on and off. The usual culprits: the router's position, distance and walls, interference, an old router, or a problem on the line itself. "
               "Is it bad everywhere, or mainly in some rooms?"),
        causes=[(r"upstairs|downstairs|some rooms|far|bedroom|garden|other room|worse in|thick walls",
                 "That points to coverage rather than the line: wifi gets weaker through floors and walls. Move the router somewhere central and raised, out of cupboards and away from the TV and microwave. "
                 "If that's not enough, a **mesh system** or a **powerline adapter** with wifi carries the signal upstairs much better than a simple extender."),
                (r"everywhere|all rooms|next to the router|right by",
                 "If it drops even next to the router, the problem is more likely the router or the line. Restart the router, check for a firmware update, and test with a cable: if a wired connection drops too, call your provider.")],
        serious=None,
        help=("What usually fixes patchy wifi:\n\n1. **Restart the router** (off for 30 seconds).\n2. **Move it**: central, high up, in the open, away from metal, microwaves and thick walls.\n"
              "3. **Use the 5 GHz band** close by and 2.4 GHz further away (many routers do this automatically).\n4. **Add a mesh system** or **powerline adapter** for upstairs or far rooms.\n"
              "5. **Test with a cable**: if it still drops when wired, the fault is on the line, so contact your provider.\n6. **Ask for a newer router** if yours is more than five years old; providers often swap them free."),
    ),
    dict(
        name='mould',
        stmt=r"\b(?:black )?(?:mould|mold|mildew) (?:in|on|around|growing)\b|\b(?:there'?s|we have|i have|got) (?:black )?(?:mould|mold|mildew)\b|\bdamp (?:patch|walls?|in)\b",
        react=("Mould is really common, especially in bathrooms and bedrooms in colder months. It grows where moist air settles on cold surfaces, so the cure is cleaning it plus getting the moisture out. "
               "Is the room well ventilated: is there a window or an extractor fan?"),
        causes=[(r"no window|without a window|windowless|don'?t have a window|no fan|no extractor|fan (?:is )?broken",
                 "That's the main reason: without a window, the steam from showers has nowhere to go. An **extractor fan** is the real fix (run it during and for 20 minutes after every shower; "
                 "a landlord should fit or repair one). Until then, leave the door open after showering, wipe down the walls and screen with a squeegee, and a small **dehumidifier** helps a lot."),
                (r"dry(?:ing)? (?:clothes|washing|laundry) (?:inside|indoors)|washing on the radiator",
                 "Drying washing indoors puts litres of water into the air. Dry it in one room with the window open or a dehumidifier running, or outside when you can."),
                (r"rent|landlord|flat",
                 "If you rent, tell your landlord in writing: damp and mould that comes from the building (leaks, broken fans, poor insulation) is usually theirs to fix.")],
        serious=("Small patches aren't dangerous for most people, but mould can make asthma, allergies and breathing problems worse, especially for babies, older people and anyone with lung conditions. "
                 "Large areas, or mould that keeps coming back fast, usually mean a leak or damp problem that needs fixing at the source."),
        help=("How to get rid of it:\n\n1. **Clean it**: wear gloves, spray with a mould remover or diluted bleach (for grout and sealant) or white vinegar, leave 15 minutes to an hour, scrub and rinse. "
              "Mould deep in silicone sealant usually needs the sealant replaced.\n2. **Get the moisture out**: extractor fan on during and after showers, window open if you have one, door open afterwards.\n"
              "3. **Wipe surfaces dry** after showering, and don't leave wet towels in the room.\n4. **A dehumidifier** for rooms without ventilation.\n"
              "5. **Keep the room a bit warmer**: cold walls attract condensation.\n\nIf it keeps returning within weeks, look for a leak or ask your landlord to fix the ventilation."),
    ),
    dict(
        name='tap_drip',
        stmt=r"\b(?:tap|faucet|shower(?:head)?)(?: is|'s)? (?:dripping|leaking|drips|leaks|won'?t stop dripping)\b|\bdripping (?:tap|faucet)\b",
        react=("A dripping tap is usually a worn washer, O-ring or cartridge: cheap parts and often a DIY job. Is it a tap with two separate handles, or a single-lever mixer?"),
        causes=[(r"mixer|single.(?:lever|handle)|one handle|lever",
                 "Single-lever mixer taps usually drip because the **ceramic cartridge** is worn. Turn the water off under the sink, take off the handle (often a hidden screw under a cap), unscrew the cartridge, "
                 "and take it to a plumbing shop to match the exact one. Fitting the new one is usually a 20-minute job."),
                (r"two (?:handles|taps)|separate|old.fashioned|cross.head|hot and cold",
                 "Older taps with separate hot and cold handles usually drip because of a **worn rubber washer**. Turn off the water, unscrew the handle and headgear, swap the washer (they cost pennies), and reassemble.")],
        serious=("A drip isn't an emergency, but it wastes a surprising amount of water and gets worse. If water is leaking from under the tap or the pipes, or you can't turn off the supply, call a plumber."),
        help=("You can usually fix it yourself:\n\n1. **Turn off the water** to the tap (isolation valve under the sink, or the main stopcock) and plug the drain so small parts can't fall in.\n"
              "2. **Take off the handle** and unscrew the cartridge or headgear.\n3. **Take the old part to a plumbing shop** so you get an exact match: a cartridge for a mixer, a washer for an older tap.\n"
              "4. **Fit the new part**, reassemble, and turn the water back on slowly.\n\nIf the tap is very old or corroded, replacing the whole tap can be simpler. A plumber will do either quickly if you'd rather not."),
        serious_q_help=True,
    ),
    dict(
        name='dog_sick',
        stmt=r"^(?!.*\bhairballs?\b).*?\b(?:my|our|the) (?:dog|puppy|cat|kitten)(?: has been| has| is| keeps| was)? (?:being )?(?:sick|vomiting|throwing up|thrown up|threw up)\b",
        react=("Sorry, that's worrying. A single bout of vomiting in a pet that otherwise seems fine is common (eating grass, something they shouldn't have, eating too fast), "
               "but it's worth watching closely. Is he still eating, drinking and acting like himself?"),
        causes=[(r"still eating|eating (?:fine|normally|ok)|acting normal|seems fine|bright|playing|happy",
                 "That's reassuring: a pet that's still eating, drinking and acting normally after a couple of vomits usually has a mild tummy upset. "
                 "Offer small amounts of water, then a bland meal (plain boiled chicken and rice) in small portions for a day, and keep an eye on him."),
                (r"not eating|won'?t eat|lethargic|tired|quiet|hiding|weak|blood|bloated|swollen|diarrh",
                 "Not eating, low energy, blood, a swollen belly or diarrhoea as well make it more serious: call the vet today.")],
        serious=("Call the vet **straight away** if there's blood in the vomit, a swollen or hard belly, retching without bringing anything up, weakness or collapse, signs of pain, "
                 "if he may have eaten something toxic (chocolate, grapes, medicines, a toy), or if he's very young, old or has health problems. Also call if the vomiting continues past a day, "
                 "he stops eating or drinking, or he gets diarrhoea too. If he's vomited twice but is still eating, drinking and behaving normally, it's usually fine to watch him closely for 24 hours "
                 "and give small bland meals, but if you're unsure, a quick call to the vet costs nothing and they'll tell you whether he needs to come in."),
        help=("For a mild upset: water in small amounts, then a bland diet (plain boiled chicken or white fish with rice) in small portions for a day or two, then back to normal food gradually. "
              "Watch for the warning signs (blood, swollen belly, lethargy, not drinking, repeated vomiting) and call the vet if any appear."),
    ),
    dict(
        name='litter',
        stmt=r"\b(?:cat|kitten)(?: has| is)? (?:stopped|stopping|not|isn'?t|won'?t|doesn'?t) (?:using|use) (?:the |her |his |its )?(?:litter|tray|box|litter box|litter tray)\b|\b(?:cat|kitten) (?:is |keeps )?(?:peeing|pooing|weeing|going) (?:outside|everywhere|on the|in the house)\b",
        react=("That's frustrating, but it's usually a sign of something specific rather than bad behaviour. The common reasons: a health problem (especially a urinary infection), "
               "stress or change, or something about the tray itself (dirty, moved, new litter, a busy spot). Has anything changed recently?"),
        causes=[(r"moved|new house|new home|new baby|new pet|new cat|new dog|renovat|builders|visitors|changed",
                 "That's very likely it: cats are very sensitive to change, and moving house is one of the biggest stresses for them. In a new place they often don't feel safe using the tray. "
                 "Put the tray in a quiet, private corner away from food, keep her to a smaller area for a while, clean any accidents with an enzyme cleaner (so the smell doesn't draw her back), "
                 "and give it a few weeks. A pheromone diffuser can help her settle."),
                (r"new litter|changed (?:the )?litter|different litter|moved the (?:tray|box)|scented",
                 "Cats can be very fussy about litter and location. Go back to the old litter (or offer both side by side), use unscented, and keep the tray where she used to like it.")],
        serious=("See the vet promptly if she's straining, going often with little coming out, there's blood in the urine, she's crying when she goes, or she's peeing on cool smooth surfaces like the bath. "
                 "Urinary problems are common and can be serious, **especially in male cats**: a male cat straining with nothing coming out is an emergency."),
        help=("What helps:\n\n1. **Rule out health**: a vet check if there's any straining, blood or frequent trips.\n2. **One tray per cat plus one**, in quiet spots away from food and noisy machines.\n"
              "3. **Keep it very clean**: scoop daily, unscented litter, a few centimetres deep.\n4. **Clean accidents with an enzyme cleaner**, not ammonia-based products, which smell like urine to cats.\n"
              "5. **Reduce stress**: routine, hiding places, a pheromone diffuser after a move.\n\nMost cats go back to the tray within a few weeks once the cause is sorted."),
    ),
    dict(
        name='rice',
        stmt=r"\brice (?:always |keeps |)(?:turns out|comes out|is|goes|gets|ends up) (?:too |really |so |always |)(?:sticky|mushy|gluey|soggy|clumpy|stodgy|burnt|hard|crunchy|undercooked)\b",
        react=("Sticky rice is usually down to extra starch and too much water. What method do you use: lots of water like pasta, or a measured amount with the lid on?"),
        causes=[(r"boil|lots of water|like pasta|in a pot|in a pan|saucepan",
                 "Boiling in a big pot works, but the trick is to **rinse the rice first** until the water runs nearly clear (that washes off the surface starch that makes it sticky), "
                 "don't stir it while it cooks, and **drain it well** as soon as it's just tender. For the fluffiest result, try the absorption method instead: "
                 "1 cup of rinsed rice to about 1.5 cups of water, bring to the boil, lid on, lowest heat for 12 minutes, then off the heat with the lid on for 10 minutes, and fluff with a fork."),
                (r"stir|stirring",
                 "Stirring is a likely culprit: it rubs starch off the grains and makes them gluey. Stir once at the start, then leave it alone."),
                (r"don'?t rinse|never rinse|no rinsing",
                 "Rinsing makes the biggest difference: surface starch is what glues the grains together. Rinse in a sieve until the water runs nearly clear.")],
        serious=None,
        help=("For fluffy rice:\n\n1. **Rinse** until the water runs nearly clear.\n2. **Measure**: about 1.5 cups of water per cup of white rice (a little less for jasmine, more for brown).\n"
              "3. **Boil, then cover and turn to the lowest heat** for 12 to 15 minutes, without stirring or lifting the lid.\n4. **Rest** off the heat, lid on, for 10 minutes.\n5. **Fluff with a fork**.\n\n"
              "Basmati and jasmine are naturally less sticky than short-grain or risotto rice, which is meant to be creamy."),
    ),
    dict(
        name='jet_lag',
        stmt=r"\b(?:i(?:'ve| have)|i'm|i am|got|have) (?:terrible |bad |awful |)jet ?lag\b|\bjet ?lagged\b",
        react=("Jet lag is rough. Your body clock is still on the old time zone. It shifts by roughly an hour a day, and the fastest way to reset it is daylight and keeping to local time. "
               "Which direction did you fly, and how many hours' difference is it?"),
        causes=[(r"new york|america|us\b|usa|canada|west",
                 "Flying east from the US to Europe is the harder direction: you're asked to go to sleep while your body thinks it's late afternoon, so lying awake at night is classic. "
                 "With a five or six hour difference, expect three to five days for it to settle."),
                (r"can'?t sleep|awake at night|wide awake|lying awake",
                 "That's typical of jet lag after flying east. Get bright light in the morning, avoid naps longer than 20 minutes, skip caffeine after midday, and go to bed at a normal local time even if you're not sleepy.")],
        serious=None,
        help=("To get over jet lag faster:\n\n1. **Live on local time** straight away: meals, bed and waking.\n2. **Morning daylight** after flying east (evening light after flying west).\n"
              "3. **Short naps only**: 20 minutes, before mid-afternoon.\n4. **No caffeine after midday**, and go easy on alcohol.\n5. **Exercise outside** during the day.\n\n"
              "A rough rule: about a day of recovery per time zone crossed, often less if you follow the light and local time."),
        duration=("Usually about a day per time zone you crossed, a bit longer flying east. From New York to Europe (five or six hours) most people feel normal in three to five days, "
                  "faster if you get morning daylight, keep to local mealtimes and avoid long naps."),
    ),
    dict(
        name='overloaded',
        stmt=r"\b(?:boss|manager|work|they)(?: keeps?| is| keeps on)? (?:giving|piling|dumping|adding|throwing) (?:me )?(?:more|extra|so much)(?: and more)? (?:work|tasks|on me)\b|\b(?:i'm|i am) (?:drowning|overloaded|swamped) (?:at|with) work\b|\btoo much work\b",
        react=("That's exhausting, and it tends to creep up: each extra task looks small, but together they don't fit in the day. How long has it been like this, and does your manager know how stretched you are?"),
        causes=[(r"staying late|work late|evenings|weekends|overtime|every day|no breaks|lunch",
                 "Regular late nights are a sign the workload doesn't fit your hours, and it's fair to raise that: managers often don't see it unless you tell them. Burnout builds slowly, so it's worth acting now.")],
        serious=("If it's affecting your sleep, health or mood for weeks, take it seriously: talk to your manager, HR or a doctor. Persistent overwork is a common route to burnout."),
        help=("How to push back without sounding unwilling:\n\n1. **Make the load visible**: list what you're working on with rough hours, and share it.\n"
              "2. **Ask about priorities instead of saying no**: \"I'm happy to take this on. Which of these should I drop or delay to make room?\"\n"
              "3. **Give a realistic date**: \"I can do this by Thursday, not today.\"\n4. **Have the conversation calmly, one to one**, ideally not in the moment of being handed more.\n"
              "5. **Protect your hours**: finish at a set time most days, so late becomes the exception.\n\nIf it doesn't change after a clear conversation, it's reasonable to involve HR."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 3: roles, decisions, plans, everyday worries
PROBLEMS += [
    dict(
        name='best_man',
        stmt=r"\b(?:i'm|i am|i've been asked to be|i'll be|i will be|asked me to be) (?:the |his |her |their |a |my [a-z]+'s |[a-z]+'s )?(?:best man|groomsman|usher)\b",
        react=("What an honour! It's a fun role, and most of it is organisation plus one good speech. Would you like the full list of what a best man usually does?"),
        causes=[],
        serious=None,
        help=("What a best man usually does:\n\n**Before the wedding**\n- **Organise the stag do**: agree the style and budget with the groom first, and keep it inclusive.\n"
              "- **Help the groom** with suits, buttonholes and any jobs he hands you.\n- **Write and practise the speech** (more below).\n- **Go to the rehearsal**, if there is one.\n\n"
              "**On the day**\n- **Get the groom there on time** and calm, and look after him in the morning.\n- **Keep the rings safe** until the ceremony.\n"
              "- **Often a witness** who signs the register.\n- **Help guide guests** and keep an eye on timings with the ushers.\n- **Give the speech** at the reception.\n\n"
              "**The speech** (about 5 to 7 minutes): thank the hosts and the couple, a couple of warm, funny stories about the groom (nothing that would embarrass the bride or grandparents), "
              "a kind word about the couple together, and a toast. Practise it out loud a few times."),
    ),
    dict(
        name='maid_of_honour',
        stmt=r"\b(?:i'm|i am|i've been asked to be|i'll be|i will be|asked me to be) (?:the |his |her |their |a |my [a-z]+'s |[a-z]+'s )?(?:maid of honou?r|matron of honou?r|chief bridesmaid|bridesmaid|bridesmaids)\b",
        react=("How lovely, that's a real honour! It's part organiser, part emotional support. Would you like a list of what's usually expected?"),
        causes=[],
        serious=None,
        help=("What a maid of honour usually does:\n\n**Before the wedding**\n- **Be the bride's right hand**: help with planning jobs she wants help with, dress shopping and fittings.\n"
              "- **Organise the hen do (bachelorette)**: agree the style and budget with her first, and keep it inclusive of everyone's budgets.\n"
              "- **Coordinate the bridesmaids**: group chat, dresses, who's doing what.\n- **Possibly a bridal shower**, depending on tradition.\n\n"
              "**On the day**\n- **Help her get ready** and keep the morning calm: snacks, water, timings, an emergency kit (plasters, safety pins, tissues, painkillers).\n"
              "- **Arrange her dress and veil**, and hold her bouquet during the vows.\n- **Often a witness** who signs the register.\n- **Look after her** all day: food, drinks, breaks.\n"
              "- **A speech or toast**, if that's the tradition where you are.\n\nThe most important part is simply being there for her."),
    ),
    dict(
        name='ev',
        stmt=r"\b(?:thinking (?:of|about)|considering|want to|going to|planning to) (?:getting|buying|get|buy|leasing|lease) (?:an? )?(?:electric car|ev|electric vehicle|hybrid|tesla)\b",
        react=("Good thing to think through. Electric cars are cheap to run and quiet, and the big questions are where you'd charge it and how far you usually drive. "
               "What's your typical driving like, and could you charge at home?"),
        causes=[(r"city|town|short (?:trips|journeys)|commute|school run|local",
                 "City driving suits an electric car very well: short trips, lots of stop-start (where EVs are at their most efficient, and regenerative braking puts energy back), and range is rarely an issue. "
                 "The key question is charging: with a driveway or garage to charge at home overnight, running costs are much lower than petrol. Without home charging, it depends on chargers near you and their prices."),
                (r"long (?:distances|trips|drives|journeys)|motorway|highway|towing|rural|countryside",
                 "Long motorway trips are where you'd notice the range and charging stops most. It works for many people, but check the real-world range of the model and fast chargers on your usual routes."),
                (r"no driveway|no garage|on.street|flat|apartment|can'?t charge at home",
                 "Without home charging, an EV is more of a hassle and public charging can cost nearly as much as petrol. Check chargers near home and work before deciding.")],
        serious=None,
        help=("Whether it's worth it usually comes down to:\n\n1. **Charging at home**: if you can, running costs are a fraction of petrol; if not, check local chargers and prices.\n"
              "2. **Your mileage**: the more you drive, the more you save on fuel and servicing.\n3. **Your typical trips**: city and commuting suit EVs perfectly; frequent long trips need more planning.\n"
              "4. **Purchase price**: compare total cost over four or five years, including any grants, lower tax and cheaper servicing, not just the sticker price. Used EVs are now good value.\n"
              "5. **Test drive** one for a day or a weekend if you can.\n\nFor mostly city driving with home charging, it's usually a clear yes."),
    ),
    dict(
        name='friend_pregnant',
        stmt=r"\b(?:my )?(?:best )?(?:friend|sister|cousin|colleague|flatmate)(?: just)? (?:told me|announced|said)? ?(?:that )?(?:she'?s|she is|is) pregnant\b",
        react=("That's big news! How does she seem to feel about it: excited, shocked, or a mix?"),
        causes=[(r"wasn'?t planning|not planned|unplanned|didn'?t plan|accident|surprise|shock|not sure|doesn'?t know|scared|worried",
                 "That changes how to respond. With an unplanned pregnancy, people can feel anything from thrilled to terrified, often both in one day, so it's best not to assume. "
                 "Follow her lead before saying congratulations.")],
        serious=None,
        help=("When it wasn't planned, the kindest thing is to let her lead:\n\n1. **Start open, not with congratulations**: \"Thank you for telling me. How are you feeling about it?\"\n"
              "2. **Listen more than you talk**, and don't share opinions about what she should do.\n3. **Mirror her mood**: if she's excited, be excited with her; if she's scared, acknowledge that it's a lot.\n"
              "4. **Offer practical support**: \"Whatever you decide, I'm here. Do you want company for appointments, or just someone to talk to?\"\n"
              "5. **Keep it private** until she says otherwise.\n\nThe most important message is simply: you're not on your own."),
    ),
    dict(
        name='guitar_fingers',
        stmt=r"\b(?:learning|started|starting|just started|picked up|taking up|learn) (?:to play )?(?:the )?(?:guitar|bass|ukulele|violin|mandolin|banjo)\b",
        react=("That's great! The first few weeks are the hardest part. What kind of music would you love to play?"),
        causes=[(r"fingers? (?:really |so |)(?:hurt|sore|ache|are sore|are killing|burn|throb)|finger ?tips? (?:hurt|are sore)|sore fingers?|hurts? (?:my|the) fingers?",
                 "Yes, completely normal: every guitarist goes through it. Pressing steel strings is hard on soft fingertips, and it takes about two to four weeks of regular playing to build calluses, "
                 "after which it stops hurting. Practise little and often (15 to 20 minutes, a couple of times a day) rather than one long session, press only as hard as you need for a clean note, "
                 "and stop if it gets sharp or the skin breaks. Lighter-gauge strings, or a nylon-string guitar, are gentler at the start. Numbness or pain in the wrist or hand is different and worth resting.")],
        serious=None,
        help=("Good habits for the first months:\n\n1. **Little and often**: 15 to 20 minutes a day beats an hour once a week.\n2. **A few open chords first** (E minor, A minor, C, G, D) and practise switching between them slowly.\n"
              "3. **Learn a song you love early on**: it keeps you going.\n4. **A tuner app** every time you play.\n5. **Free lessons** online (JustinGuitar is a popular beginner course) or a few lessons with a teacher to fix technique early."),
    ),
    dict(
        name='house_saving',
        stmt=r"\bsav(?:e|ing) (?:up )?(?:money )?(?:for|towards) (?:a |our |my |the )?(?:house|home|flat|apartment|deposit|down ?payment|mortgage)\b",
        react=("Great goal. The usual approach: work out your target (deposit plus fees), set an automatic monthly transfer, and keep the savings somewhere separate that earns interest. "
               "Roughly how much do you earn a month, and do you know your target?"),
        causes=[],
        serious=None,
        help=None,
        compute='saving',
    ),
    dict(
        name='snoring',
        stmt=r"\b(?:my )?(?:partner|husband|wife|boyfriend|girlfriend|dad|mum|mom|roommate|flatmate)(?: is| keeps)? snor(?:es|ing)\b|\bsnores? (?:really |so |very |)loud(?:ly)?\b",
        react=("That's really hard on sleep. The good news is there's a lot you can try, on both sides. Is it every night, and does it seem worse after alcohol or when they sleep on their back?"),
        causes=[(r"miss (?:sleeping|being) (?:together|next to)|miss (?:him|her|them) at night|lonely|separate (?:rooms|beds)",
                 "That makes sense: sleeping apart can feel like losing a bit of closeness, even when it's the practical choice. Lots of couples keep the closeness in other ways: going to bed together and moving rooms once one is asleep, "
                 "weekend lie-ins together, or treating the snoring so you can share again."),
                (r"can'?t sleep|keeps me (?:up|awake)|wake(?:s)? me|no sleep|exhausted|spare room|sofa",
                 "Losing sleep night after night is miserable, and it's worth tackling from both ends: things that help them snore less, and things that protect your sleep.")],
        serious=("Snoring is common and usually harmless, but if they **stop breathing, gasp or choke** in their sleep, or are very sleepy during the day, they should see a doctor: it can be sleep apnoea, which is treatable and worth catching."),
        help=("What helps with a snoring partner:\n\n**For them**\n1. **Sleep on their side**: a pillow behind the back, or a tennis ball sewn into a pyjama top, stops rolling onto the back.\n"
              "2. **Less alcohol** in the evening, and no smoking.\n3. **Raise the head** a little with an extra pillow.\n4. **Nasal strips or a saline spray** if it's nasal.\n"
              "5. **Losing some weight**, if they're carrying extra, often helps a lot.\n\n**For you**\n- **Good earplugs** (foam or moulded silicone) and a **white-noise machine or app**.\n"
              "- **Go to sleep first**, before they do.\n- **A separate room on some nights** is far more common than people admit, and can save both your sleep and your relationship.\n\n"
              "If they gasp or stop breathing at night, a doctor visit is worth it: it can be sleep apnoea."),
    ),
    dict(
        name='race_day',
        stmt=r"\b(?:my )?(?:first )?(?:marathon|half[- ]marathon|half|10k|5k|triathlon|race|ultra) (?:is )?(?:on (?:sunday|saturday|monday|the \w+)|this (?:week|weekend|sunday|saturday)|next (?:week|weekend|sunday|saturday)|tomorrow|soon|in (?:a few|two|three|\d+) days)\b|\bnervous about (?:my |the )?(?:first )?(?:marathon|half[- ]marathon|10k|5k|race|triathlon)\b",
        react=("Exciting! Nerves before a big race are completely normal, and a sign it matters to you. How has your training gone?"),
        causes=[(r"trained|training (?:went|has gone)|months|long runs|ready",
                 "Then the hard work is done: nothing you do this week can add fitness, but you can still protect it. Trust your training, rest, and keep things familiar.")],
        serious=None,
        help=("Last-minute race tips:\n\n1. **Nothing new on race day**: same shoes, kit, breakfast and gels you trained with.\n2. **Rest and sleep**: easy short runs only this week; the night before last matters most for sleep.\n"
              "3. **Eat plenty of carbs** in the two days before, and drink normally (don't overdo water).\n4. **Lay everything out the night before**: bib, pins, watch, gels, vaseline for chafing.\n"
              "5. **Start slower than you want to**: adrenaline makes the first miles feel easy. Stick to your planned pace.\n6. **Take water and fuel early**, before you feel you need it.\n"
              "7. **Break it into chunks** mentally, and enjoy the crowd.\n\nYou've trained for this. Good luck!"),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 4: good news, family, work, home, memory
PROBLEMS += [
    dict(
        name='bake_success',
        stmt=r"\b(?:baked|made) (?:my |a |our )?(?:first |own |homemade |sourdough )*(?:bread|loaf|cake|sourdough|bagels?|croissants?|pizza|brownies|cookies)\b.{0,30}\b(?:rose (?:beautifully|perfectly|well)|turned out (?:great|perfect|amazing|beautifully|well)|came out (?:great|perfect|amazing|beautifully|well)|was (?:perfect|amazing|delicious))",
        react=("That's brilliant, well done! There's nothing like pulling a good one out of the oven. What are you thinking of baking next?"),
        causes=[(r"first (?:loaf|bread|cake|time|ever|attempt)",
                 "A first loaf that rises beautifully is a real achievement: most people's first one is a brick! Make a note of exactly what you did (flour, water temperature, rising time) so you can repeat it.")],
        serious=None,
        help=("Some good next bakes:\n\n- **Focaccia**: very forgiving, no shaping, and great with olive oil, salt and rosemary.\n- **Bread rolls or burger buns**: the same dough skills, shaped small.\n"
              "- **Cinnamon rolls**: an enriched dough, and a lovely step up.\n- **A no-knead overnight loaf** in a casserole dish: a crackly crust with little effort.\n"
              "- **Soda bread**: no yeast, on the table in an hour.\n- **Sourdough**, when you're ready for a longer project: it starts with making your own starter.\n\n"
              "Focaccia is usually the most rewarding next step."),
    ),
    dict(
        name='career_stuck',
        stmt=r"\b(?:stuck|unhappy|bored|unfulfilled|trapped|stagnating|going nowhere) (?:in|at|with) (?:my )?(?:career|job|work)\b|\b(?:i )?hate my job\b|\b(?:thinking (?:of|about)|want to|considering) (?:a )?(?:changing|change|switching|switch) (?:careers?|jobs?|fields?)\b|\bcareer change\b",
        react=("That's an uncomfortable place to be, and very common. Is it the work itself you've gone off, the people or place, or the feeling of not moving forward?"),
        causes=[(r"same (?:job|role|company|position) for|been there (?:for )?\d+|(?:\d+|eight|ten|five|six|seven|nine|twelve|fifteen) years",
                 "After that long in one role, feeling stuck is natural: you've mastered it, and learning has slowed. That doesn't necessarily mean a whole new career: sometimes a new role, "
                 "company or set of responsibilities brings back the challenge.")],
        serious=None,
        help=("Changing careers is a big step, so it's worth testing before leaping:\n\n1. **Work out what's actually wrong**: the field, the company, the role, or the pace? A new job in the same field fixes the last three.\n"
              "2. **List what you'd want more of** (people, creativity, money, flexibility, meaning) and what you'd keep.\n3. **Talk to people doing the job you're curious about**: a coffee with two or three of them is the best research there is.\n"
              "4. **Try it small**: a short course, a side project, volunteering or shadowing before committing.\n5. **Plan the money**: a few months of savings makes a switch far less scary, and many people move gradually.\n\n"
              "If you find yourself excited by something specific when you look into it, that's a good sign. If it's only escaping, start with a new role or company first."),
    ),
    dict(
        name='child_quit',
        stmt=r"\b(?:son|daughter|kid|child|boy|girl|teenager)(?: wants| keeps asking| is asking| has asked)? to (?:quit|stop|give up|drop out of|leave) (?:the )?(?:piano|violin|guitar|music|football|soccer|swimming|ballet|dance|dancing|gymnastics|karate|judo|tennis|chess|scouts|lessons|club|team|drums|singing|choir|basketball|hockey|rugby|cricket)\b",
        react=("That's a really common crossroads. Before deciding, it helps to find out why: is it boredom, a hard patch, a teacher or coach they don't get on with, friends doing something else, or just too much on? Do you know what's behind it?"),
        causes=[(r"(?:three|four|five|six|\d+) years|since he was|since she was|for years|a long time",
                 "After a few years, the hard middle stage often arrives: early progress slows and practice feels like a chore. Many children who push through a few more months are glad later, but forcing it for years usually backfires.")],
        serious=None,
        help=("A balanced way to decide:\n\n1. **Ask what the real reason is**, calmly: \"What's the hardest part right now?\"\n2. **Try changing something first**: a different teacher, style of music, fewer lessons, or pieces they actually like.\n"
              "3. **Agree a finishing point** rather than quitting mid-way: the end of term, a concert or a grade exam. That teaches finishing what you start without forcing it forever.\n"
              "4. **Then let them choose**, ideally swapping in another activity they're keen on.\n\nIf they've genuinely lost interest after a fair try, letting them stop is fine: the skills they built don't disappear, and many people come back to it later by choice."),
    ),
    dict(
        name='inlaws',
        stmt=r"\b(?:hosting|having|staying with|visiting|putting up) (?:my |our |the )?(?:in-?laws|mother-in-law|father-in-law|husband'?s parents|wife'?s parents|partner'?s (?:parents|family))\b|\bin-?laws (?:are )?(?:coming|staying|visiting)\b",
        react=("That can be a lot, even when everyone gets on. How do you usually get along with them?"),
        causes=[(r"don'?t get (?:on|along)|not (?:close|great)|tension|difficult|tricky|critical|clash|argue|can'?t stand",
                 "That makes a week feel long. The goal isn't to become best friends, just to get through it calmly: a bit of structure and some breathing space go a long way.")],
        serious=None,
        help=("How to get through a week with in-laws:\n\n1. **Agree a plan with your partner first**: what you'll do together, and who handles what. Their parents, their lead on tricky moments.\n"
              "2. **Plan some outings**: days out and meals out mean less time sitting face to face.\n3. **Build in breathing space**: a walk, a gym session or an errand on your own each day is normal and healthy.\n"
              "4. **Keep the house rules light** and pick your battles: a week is short.\n5. **Have a few safe topics** ready, and steer away from the usual flashpoints.\n6. **Plan something nice for yourselves** when they leave.\n\n"
              "And be kind to yourself: tension with in-laws is one of the most common family stresses there is."),
    ),
    dict(
        name='pet_name',
        stmt=r"\b(?:can'?t (?:decide|choose|pick|think of)|need|want|looking for|help me (?:pick|choose|find)|ideas for|struggling with) (?:what to (?:name|call)|a name for|names? for) (?:my |our |the )?(?:new )?(?:puppy|dog|kitten|cat|rabbit|bunny|hamster|pet|horse)\b",
        react=("Fun dilemma! Do you want something classic, cute, funny, or a person's name? And is it a girl or a boy?"),
        causes=[(r"golden retriever|golden|labrador|lab\b|yellow|blonde|ginger|orange",
                 "For a golden dog, warm names suit really well: **Honey, Maple, Goldie, Sunny, Willow, Penny, Hazel, Daisy, Butter, Marigold** for a girl, or **Bear, Teddy, Rusty, Copper, Biscuit, Toby, Murphy, Sunny** for a boy."),
                (r"black|dark",
                 "For a dark coat: **Shadow, Onyx, Ink, Raven, Midnight, Pepper, Ebony, Bear, Jet, Luna**.")],
        serious=None,
        help=("A few popular, easy-to-call names:\n\n**Girls**: Luna, Bella, Daisy, Willow, Poppy, Rosie, Hazel, Maple, Penny, Nala.\n**Boys**: Teddy, Milo, Charlie, Bear, Oscar, Alfie, Murphy, Toby, Archie, Rocky.\n\n"
              "Tip: one or two syllables are easiest to call across a park, and avoid names that sound like commands (\"Kit\" sounds like \"sit\"). Try calling it out loud a few times before you decide."),
    ),
    dict(
        name='forgetful',
        stmt=r"\b(?:i keep|i've been|i have been|i'm|i am) (?:forgetting|so forgetful|really forgetful|very forgetful)\b|\bmy memory (?:is|has been) (?:terrible|awful|bad|getting worse|poor)\b|\bbrain fog\b",
        react=("That's unsettling, but very common, and in most people it's caused by things like stress, poor sleep, too much on, or low mood rather than anything serious. Has anything changed lately: sleep, stress, a new job or a baby?"),
        causes=[(r"stress|anxious|busy|overwhelmed|not sleeping|tired|exhausted|new baby|depressed|low",
                 "That fits: stress and poor sleep are two of the most common causes of forgetfulness at any age. A stressed brain is busy with worry, so less goes into memory in the first place. It usually improves when the stress and sleep do.")],
        serious=("For a younger or middle-aged adult under stress, forgetting things is almost always down to stress, sleep or doing too much, and isn't a sign of dementia. Do see a doctor if it's getting steadily worse, "
                 "you're getting lost in familiar places, struggling with words or everyday tasks, other people have noticed changes in you, or it comes with headaches, low mood or other new symptoms. "
                 "A GP can also check simple things like thyroid, vitamin B12 and iron, and talk about stress or low mood."),
        help=("What helps memory day to day:\n\n1. **Sleep**: seven to nine hours makes the biggest difference.\n2. **Write it down**: one calendar and reminders on your phone the moment something comes up.\n"
              "3. **One thing at a time**: multitasking is a big cause of 'forgetting', because things never went in properly.\n4. **Exercise**: even brisk walks help memory and mood.\n"
              "5. **Tackle the stress**: what's driving it, and what could be dropped or shared?"),
    ),
    dict(
        name='tree_overhang',
        stmt=r"\b(?:neighbou?r'?s?|next door'?s?) (?:tree|hedge|bush|branches)(?: is| are)? (?:hangs?|hanging|grows?|growing|overhangs?|overhanging|comes?|coming|blocks?|blocking) (?:over|into|onto|my|our|the)\b|\b(?:tree|hedge|branches) (?:hangs?|overhangs?|hanging) over (?:my|our) (?:garden|yard|fence|drive|roof)\b",
        react=("That's a common neighbour issue. Is it mainly the light it blocks, leaves and mess, or worry about damage?"),
        causes=[(r"light|shade|dark|sun",
                 "Losing light is a fair reason to want it trimmed. In many places you're allowed to cut back branches that overhang your side, but there are rules (below), and a friendly word first usually works better.")],
        serious=None,
        help=("In many places (including the UK and most US states), you're allowed to **cut branches that overhang your property, up to the boundary line**, without permission, as long as:\n\n"
              "- you **don't go onto their land** or lean over the fence to do it;\n- you **don't damage or kill the tree** (cutting too much can make you liable);\n"
              "- you **offer the cut branches back** (in the UK they belong to the tree's owner), or agree how to dispose of them;\n"
              "- the tree isn't **protected** (in the UK, check with the council for a Tree Preservation Order or conservation area first).\n\n"
              "Rules vary by country and state, so check your local council's guidance. Best first step: talk to your neighbour; they may share the cost of a tree surgeon or do it themselves. "
              "You don't have a general right to light from a tree being cut down entirely, only to trim what overhangs."),
        decide_uses_help=True,
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 5: stains, everyday health questions
PROBLEMS += [
    dict(
        name='stain',
        stmt=r"\b(?:get|remove|clean|lift|shift) (?:a |the |some )?(?:red wine|wine|coffee|tea|blood|grease|oil|ink|mud|grass|chocolate|sweat|make-?up|curry|tomato|pen) (?:stains? )?(?:out of|off|from)\b|\b(?:red wine|wine|coffee|tea|blood|grease|oil|ink|grass|chocolate|curry) (?:stain|spill)\b|\bspilled (?:red wine|wine|coffee|tea|ink) on\b",
        react=("The golden rules for any stain: act quickly, blot rather than rub, and work from the outside in. Is it still wet, or has it already dried?"),
        causes=[(r"\b(?:already )?dry|dried|old|set in|yesterday|last (?:night|week)|days? ago|been there",
                 "A dried stain is harder but usually still fixable. For a carpet or fabric:\n\n"
                 "1. **Rehydrate it**: dampen the stain with cool water (never hot, which sets it) and let it sit 5 minutes.\n"
                 "2. **Apply a cleaner**: a teaspoon of washing-up liquid and a tablespoon of white vinegar in two cups of warm (not hot) water, or a carpet stain remover. For red wine on light carpets, "
                 "a mix of one part washing-up liquid to two parts 3 percent hydrogen peroxide works well (test a hidden spot first, as peroxide can lighten colours).\n"
                 "3. **Blot from the outside in** with a clean white cloth; repeat until no more colour transfers.\n"
                 "4. **Rinse** with a little cool water, blot dry, and put a stack of paper towels on top with something heavy for a few hours.\n\n"
                 "Old stains often need two or three rounds. If it's a valuable rug, a professional carpet cleaner is the safest choice.")],
        serious=None,
        help=None,
    ),
    dict(
        name='coffee_empty',
        stmt=r"\b(?:is it (?:bad|ok|okay|fine|safe|unhealthy)|should i not|can i) (?:to )?(?:drink|have) coffee (?:on an empty stomach|before (?:breakfast|eating)|first thing)\b|\bcoffee on an empty stomach\b",
        react=("For most people it's fine. Coffee on an empty stomach doesn't damage your stomach, but it can make some people feel jittery, a bit sick, or give them heartburn, "
               "because it stimulates stomach acid and hits faster without food. If you feel fine, there's no need to change anything; if you get heartburn, shakiness or a sinking feeling, "
               "having it with or after breakfast usually solves it."),
        causes=[(r"every (?:morning|day)|daily|always|routine|habit",
                 "If you've been doing it every morning and feel fine, there's no reason to stop. Just keep an eye on heartburn, jitters or an upset stomach; if any of those show up, try having it with breakfast. "
                 "And keep it to a sensible amount overall: up to about 400 mg of caffeine a day (around three or four regular mugs) is considered fine for most adults, less in pregnancy.")],
        serious=None,
        help=None,
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 6: weight, family boundaries, pets, big decisions
PROBLEMS += [
    dict(
        name='lose_weight',
        stmt=r"\b(?:i )?(?:need|want|have|'d like|would like|am trying|'m trying) to (?:lose|shed|drop) (?:some |a bit of |a little |a lot of |)(?:weight|kilos|kg|pounds|lbs|stone|belly fat)\b|\b(?:i'?m|i am) (?:about |around |)\d+ ?(?:kilos?|kg|pounds|lbs) overweight\b|\blose weight\b",
        react=("Good goal, and very doable with a steady approach. The basics that work: a modest calorie deficit you can live with, more protein and vegetables, fewer sugary drinks and snacks, "
               "and moving more every day. About 0.5 to 1 kg (1 to 2 lb) a week is a healthy pace. Do you have a rough target and a date in mind?"),
        causes=[(r"\b(?:1[0-9]|2[0-9]|[5-9]) ?(?:kilos?|kg)\b|\b(?:2[0-9]|3[0-9]|4[0-9]) ?(?:pounds|lbs)\b",
                 "That's a realistic target. At a healthy pace of 0.5 to 1 kg a week, it usually takes three to six months, and that kind of steady loss is much more likely to stay off than a crash diet.")],
        serious=("For most people gradual weight loss is safe. Talk to a doctor first if you have diabetes, heart problems or another condition, take regular medication, are pregnant, or want to lose a lot quickly."),
        help=("A simple way to start:\n\n1. **Track for a week** without changing anything: what you eat and drink, honestly. It shows the easy wins.\n"
              "2. **Swap, don't ban**: water or diet drinks instead of sugary ones, fruit or yoghurt instead of biscuits, smaller portions of rice and pasta, more vegetables.\n"
              "3. **Protein at every meal** (eggs, fish, chicken, beans, Greek yoghurt): it keeps you full.\n4. **Walk more**: aim for 7,000 to 10,000 steps, and add two short strength sessions a week to keep muscle.\n"
              "5. **Sleep and stress** matter more than people think: tired people eat more.\n6. **Weigh in once a week**, same day and time, and judge the trend over a month.\n\n"
              "A deficit of about 500 calories a day gives roughly 0.5 kg a week. Pick changes you could keep for a year, not just until summer."),
    ),
    dict(
        name='too_much_contact',
        stmt=r"\b(?:my )?(?:mum|mom|mother|dad|father|parents|mother-in-law|sister|brother|friend|ex)(?: keeps?| is always| always| constantly|) (?:calling|ringing|phoning|texting|messaging|calls|texts|rings|messages|turns up|dropping by|drops by)(?: me)?(?: every day| all the time| constantly| several times a day|)\b",
        react=("That's tiring, even when it comes from love. Is it the number of calls, the timing, or what the calls are about that gets to you?"),
        causes=[(r"love (?:her|him|them)|she means well|he means well|they mean well|lonely|on her own|on his own|retired|widowed",
                 "That's the hard part: you don't want to hurt someone you love. Often frequent calls come from loneliness or worry rather than a wish to intrude, so the kindest fix is to offer a rhythm, not just ask for less.")],
        serious=None,
        help=("A kind way to say it:\n\n1. **Lead with the love**: \"I love talking to you, and I don't want you to think otherwise.\"\n"
              "2. **Be honest about you, not her**: \"With work and everything, daily calls are hard for me to keep up with, and I end up not enjoying them.\"\n"
              "3. **Offer a rhythm instead**: \"How about a proper catch-up on Sunday and Wednesday evenings? And message me any time if something's up.\"\n"
              "4. **Then stick to it gently**: let other calls go to voicemail and send a quick \"Can't talk now, speak Sunday ❤\".\n\n"
              "If she might be lonely, suggesting something else to fill the gap (a club, a class, calls with another relative) helps a lot."),
    ),
    dict(
        name='pet_biting',
        stmt=r"\b(?:won'?t stop|keeps?|always|constantly) (?:biting|nipping|mouthing|chewing|scratching)(?: (?:our|my|his|her) (?:hands|fingers|feet|ankles)| us| me| everything|)\b|\b(?:kitten|puppy) (?:bites|nips|is biting|keeps biting)\b",
        react=("Very normal for a kitten or puppy: they explore and play with their mouths, and they're learning how hard is too hard. It can be redirected. Would you like the tips that work best?"),
        causes=[],
        serious=None,
        help=("Yes, it's completely normal for kittens and puppies: it's play and teething, and it usually eases by about six months with consistent handling. What helps:\n\n"
              "1. **Never use hands as toys**: no wrestling with fingers. Use wand toys, kickers and balls so the biting goes onto toys.\n"
              "2. **When she bites, stop playing**: go still, say \"ouch\" calmly, and withdraw your hand or walk away for a minute. The fun ends when teeth touch skin.\n"
              "3. **Redirect** straight away to a toy she's allowed to bite.\n4. **Tire her out** with two or three short play sessions a day.\n"
              "5. **Don't punish** (no tapping her nose or shouting): it makes biting worse.\n\nEveryone in the house should do the same thing every time."),
    ),
    dict(
        name='quit_to_travel',
        stmt=r"\b(?:quit|quitting|leave|leaving|resign|resigning) (?:my )?(?:job|work) to (?:travel|go travelling|go traveling|backpack|see the world)\b|\b(?:career break|gap year|sabbatical) to travel\b|\btravel (?:for|around the world for) a year\b",
        react=("That's a big, exciting idea. Lots of people do it and never regret it, but it works best with a plan. How long have you been thinking about it, and roughly where would you go?"),
        causes=[(r"savings|saved|money put aside|enough money|budget",
                 "Savings make it far more realistic. A useful check: your travel budget plus three to six months of living costs for when you're back, so you're not job-hunting in a panic.")],
        serious=None,
        help=("It isn't crazy: lots of people take a year out, and most say it's one of the best things they did. It's a good idea if:\n\n"
              "1. **The money works**: travel costs (many regions are doable for 1,000 to 2,000 a month) plus a three-to-six-month cushion for when you return.\n"
              "2. **You've checked the alternatives**: a sabbatical or unpaid leave from your current job gives you the trip and a job to come back to. It's worth asking.\n"
              "3. **Your career can absorb it**: in most fields a year of travel is easy to explain, especially if you learned something or did some volunteering or freelancing.\n"
              "4. **The practical bits are covered**: travel insurance, renting out or giving up your home, and pensions or ongoing bills.\n\n"
              "If the main reason is escaping a job you dislike, it's still fine, but plan what you'd like to come back to."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 7: exams, fines, breakups, money, meditation
PROBLEMS += [
    dict(
        name='exams',
        stmt=r"\b(?:my )?(?:exams?|finals|tests?|gcses|a-?levels|boards) (?:start|are|is|begin|begins|starts)\b.{0,40}\b(?:panick|stress|worried|nervous|scared|freaking|anxious|not ready)|\b(?:panicking|stressed|worried|freaking out|nervous) about (?:my )?(?:exams?|finals|tests?|revision)\b|\bhaven'?t (?:revised|studied) (?:enough|at all|much)\b",
        react=("That panicky feeling before exams is really common, and the good news is a week is enough time to make a real difference if you use it well. How many exams do you have, and which one worries you most?"),
        causes=[(r"haven'?t (?:revised|studied)|behind|not (?:revised|studied)|left it too late|wasted",
                 "Lots of people feel they've left it too late, and most have more time than it feels like. The trick now is triage, not trying to cover everything: focus on what's most likely to come up and what earns the most marks.")],
        serious=("If the panic is stopping you sleeping or eating for days, or you feel overwhelmed, talk to a teacher, tutor or student support service: they deal with it every exam season and can help, including with extensions if something has gone wrong."),
        help=("How to catch up in a week:\n\n1. **Triage**: list the topics for each exam and mark them green (know it), amber (shaky), red (don't know). Spend most time on amber: quickest gains.\n"
              "2. **Past papers first**: they show what actually comes up and how marks are given. Do them, mark them, and revise the gaps they show.\n"
              "3. **Active revision**: test yourself, make flashcards, explain topics out loud. Re-reading notes feels productive but sticks poorly.\n"
              "4. **A simple timetable**: 45-minute blocks with 10-minute breaks, the hardest subject when you're freshest.\n"
              "5. **Sleep**: seven to eight hours. Memory is consolidated during sleep, so all-nighters cost marks.\n"
              "6. **Night before**: light review only, pack your things, early night.\n\nYou don't need to know everything to do well; you need to bank the marks you can."),
    ),
    dict(
        name='parking_ticket',
        stmt=r"\b(?:parking (?:ticket|fine|charge|notice)|penalty charge notice|pcn)\b",
        react=("Annoying! Many parking tickets are cancelled on appeal, especially when the signs or markings weren't clear. What makes you think it's unfair?"),
        causes=[(r"sign (?:was |were )?(?:hidden|covered|missing|unclear|blocked|obscured|faded|behind)|no sign|couldn'?t see the sign|markings? (?:were |was )?(?:faded|unclear|missing)|lines? (?:were |was )?faded",
                 "That's one of the strongest grounds for an appeal: restrictions have to be clearly signed. Go back and **take photos straight away** of the hidden sign (showing the tree), "
                 "where you parked, and the view from your car, before anything gets trimmed or repaired.")],
        serious=None,
        help=("Yes, you can appeal, and with a hidden sign you have a good case:\n\n1. **Photos** of the obscured sign, the spot, and the view a driver would have had, with the date.\n"
              "2. **Check who issued it**: a council ticket (penalty charge notice) and a private car-park charge have different appeal routes; the ticket says which.\n"
              "3. **Appeal in writing within the deadline** (often 14 to 28 days; in many places, paying within 14 days gets a discount, and if your first appeal is made in that window, the discount is often held open).\n"
              "4. **Keep it factual**: \"The restriction sign was obscured by a tree, so the restriction wasn't adequately signed\", with the photos attached.\n"
              "5. **If refused**, there's usually an independent appeal stage (for council tickets, a traffic tribunal; for private ones, an independent appeals service).\n\n"
              "Rules and deadlines vary by country and city, so check the back of the ticket for the exact steps."),
    ),
    dict(
        name='ex_checking',
        stmt=r"\b(?:keep|can'?t stop|always) (?:checking|looking at|stalking|scrolling through|refreshing) (?:her|his|their|my ex'?s?|the ex'?s?) (?:instagram|insta|facebook|profile|social media|stories|tiktok|page|feed|phone|whatsapp)\b",
        react=("That's so common after a breakup, and it keeps the wound open: every check is a small hit of hope or hurt. Is it mostly at certain times, like late at night?"),
        causes=[(r"night|bed|evening|bored|alone|drunk|weekend",
                 "That's when it's hardest: tired, alone or bored is when the urge is strongest. Planning something for those moments helps more than willpower.")],
        serious=None,
        help=("What actually helps:\n\n1. **Remove the easy access**: mute or unfollow her (muting is invisible), or block for a while if you need to. It isn't childish; it's protecting your recovery.\n"
              "2. **Make it harder to check**: log out of the app, move it off your home screen, or delete it for a few weeks.\n"
              "3. **Notice the moment**: when the urge hits, wait ten minutes and do something else (message a friend, walk, shower). Urges peak and pass.\n"
              "4. **Fill the gaps**: plan evenings and weekends, see people, start something new.\n5. **Expect slips**: if you check, don't beat yourself up; just start again.\n\n"
              "Most people find the urge fades a lot within a few weeks of not looking."),
    ),
    dict(
        name='debt_vs_save',
        stmt=r"\b(?:pay off|pay down|clear) (?:my |the )?(?:credit card|card|debt|loan|overdraft)s? (?:or|vs|versus|before|first or) (?:save|saving|invest|investing)\b|\b(?:save|saving) (?:or|vs|versus) (?:pay|paying) (?:off|down) (?:my |the )?(?:credit card|card|debt|loan)\b",
        react=("Usually the answer is: pay off high-interest debt first, after keeping a small emergency buffer. What interest rate is the card charging?"),
        causes=[(r"\d{1,2}(?:\.\d+)? ?(?:%|percent|per ?cent)|apr",
                 "At that rate, paying off the card wins clearly. Savings accounts pay much less than a credit card charges, so every pound or dollar you put against the card 'earns' the card's full interest rate, tax-free and guaranteed. "
                 "The usual plan: keep a small emergency buffer (say one month of essentials) so a surprise bill doesn't go back on the card, put everything else at the card until it's cleared, "
                 "then redirect that monthly amount into savings. Also check for a 0 percent balance transfer card, which can stop the interest while you pay it down.")],
        serious=None,
        help=("Pay off high-interest debt first, in most cases:\n\n1. **Keep a small emergency buffer** (around a month of essentials).\n2. **Throw everything else at the card**, paying more than the minimum every month.\n"
              "3. **Consider a 0 percent balance transfer** to stop the interest (watch the fee and the date it ends).\n4. **Then save**: once it's cleared, keep paying the same amount, into savings instead.\n\n"
              "Exceptions: if your employer matches pension contributions, take the match first, since it's free money; and very low-interest debt (like some student loans) is less urgent than a credit card."),
    ),
    dict(
        name='meditation',
        stmt=r"\b(?:start|starting|get into|begin|try|trying|learn) (?:to )?(?:meditat(?:e|ing|ion)|mindfulness)\b",
        react=("Good idea: even a few minutes a day helps most people feel calmer and more focused. Have you tried it before?"),
        causes=[(r"can'?t sit still|fidget|restless|mind (?:races|wanders)|can'?t stop thinking|too busy|adhd|bored",
                 "That's very common, and it doesn't mean meditation isn't for you: there are ways that suit a restless body or busy mind.")],
        serious=None,
        help=("Easy ways in, especially if sitting still is hard:\n\n1. **Start tiny**: two or three minutes, not twenty. Build up when it feels easy.\n"
              "2. **Walking meditation**: walk slowly and notice each step, your feet and the ground. Movement makes it much easier for restless people.\n"
              "3. **Lie down for a body scan**: move your attention slowly from toes to head.\n4. **Guided audio**: free apps or videos talk you through it, so you're never just sitting in silence.\n"
              "5. **Count breaths** from one to ten, then start again; when you lose count (you will), just restart. That noticing is the practice.\n"
              "6. **Attach it to a habit**: after brushing your teeth, or with your morning coffee.\n\nA wandering mind isn't failing: noticing it and coming back is the whole exercise."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 8: home life, choices, comparisons, babies, teeth
PROBLEMS += [
    dict(
        name='chores',
        stmt=r"\b(?:arguing|argue|fighting|fight|bickering|rowing) (?:about|over) (?:the )?(?:dishes|washing up|chores|housework|cleaning|laundry|whose turn)\b|"
             r"\b(?:my )?(?:partner|husband|wife|boyfriend|girlfriend|flatmate|roommate|housemate|kids|teenagers?)(?: never| doesn'?t| don'?t| won'?t| hardly ever| rarely)? (?:help|helps|do|does|pull (?:his|her|their) weight)(?: (?:with|around))? (?:the |any )?(?:housework|chores|cleaning|washing up|dishes|laundry|cooking|house)\b",
        react=("That's one of the most common sources of resentment in a shared home, and it builds quietly. Have you talked about it before, or has it mostly been simmering?"),
        causes=[(r"both work|work full.time|both have jobs|i work too|equal hours",
                 "Then it's fair to expect a fair split. When both of you work full time, an uneven load at home is really a second unpaid job for one person, and naming it that way (calmly) often lands better than listing what they don't do.")],
        serious=None,
        help=("How to raise it without a fight:\n\n1. **Pick a calm time**, not mid-argument or as they walk in: \"Can we talk about how we split the house stuff? It's been on my mind.\"\n"
              "2. **Use \"I\", not \"you never\"**: \"I'm feeling worn out doing most of the cleaning on top of work\" lands better than a list of failures.\n"
              "3. **Make the work visible**: write down everything that needs doing in a week (cooking, laundry, bins, bills, cleaning, shopping). Often the other person genuinely doesn't see it all.\n"
              "4. **Split by ownership, not by helping**: each person fully owns some jobs, so nobody has to remind or manage the other.\n"
              "5. **Agree a check-in** after two or three weeks to adjust.\n\nIf you can afford it, a cleaner for a couple of hours a fortnight takes a surprising amount of heat out of it."),
    ),
    dict(
        name='phone_choice',
        stmt=r"\b(?:should i (?:get|buy)|iphone or (?:an )?android|android or (?:an )?iphone|which (?:phone|smartphone) should i (?:get|buy))\b.{0,30}\b(?:iphone|android|samsung|pixel|phone)\b|\biphone (?:or|vs|versus) (?:an )?(?:android|samsung|pixel)\b",
        react=("Both are good these days. It mostly comes down to what you already use (Mac, Windows, other Apple devices), your budget, and what matters most: camera, battery, simplicity. What do you mostly use your phone for?"),
        causes=[],
        serious=None,
        help=None,
        compute='phone',
    ),
    dict(
        name='oven_clean',
        stmt=r"\bclean (?:a |my |the |our )?(?:really |very |super )?(?:dirty |greasy |filthy |grimy |burnt )?oven\b|\boven is (?:really |so )?(?:dirty|greasy|filthy|disgusting)\b",
        react=("The easiest effective method: a paste of bicarbonate of soda and water spread inside the cold oven, left overnight, then wiped off and sprayed with white vinegar. Do you want a gentle, chemical-free way, or the fastest way?"),
        causes=[(r"harsh|chemical|natural|non.toxic|eco|fumes|kids|pets",
                 "Good news: the bicarbonate method is chemical-free and works well even on heavy grime:\n\n"
                 "1. **Take out the racks** and soak them in the bath or sink with hot water, washing-up liquid and a cup of bicarbonate of soda.\n"
                 "2. **Make a paste**: about half a cup of bicarbonate of soda with a few tablespoons of water.\n3. **Spread it** over the inside of the cold oven, thicker on the burnt bits (avoid the heating elements). Leave overnight.\n"
                 "4. **Wipe it off** with a damp cloth; use a plastic scraper on stubborn spots.\n5. **Spray with white vinegar** where any white residue remains: it fizzes and lifts the rest. Wipe clean.\n"
                 "6. **For the glass door**: the same paste, left 20 minutes, then wiped.\n\nTo keep it easier next time, put a baking tray on the shelf below anything that might drip.")],
        serious=None,
        help=None,
    ),
    dict(
        name='energy_bill',
        stmt=r"\b(?:electric(?:ity)?|energy|heating|gas|power) bills? (?:is|are|has been|have been|has|have|has just|just|went|keeps|is so|are so)? ?(?:huge|massive|enormous|so high|really high|very high|too high|through the roof|crazy|insane|expensive|gone up|doubled)\b",
        react=("Winter bills can be brutal. Heating is usually the biggest part, so that's where the savings are. How do you heat your home: gas central heating, a heat pump, or electric heaters?"),
        causes=[(r"electric (?:heaters?|radiators?|fires?|heating)|plug.in heaters?|storage heaters?|oil.filled|fan heaters?",
                 "That's likely the main cost: plug-in electric heaters turn electricity into heat one-for-one, and electricity per unit usually costs much more than gas, so heating whole rooms with them is expensive. "
                 "The biggest savings come from heating people rather than rooms: an electric blanket or heated throw uses a tiny fraction of a heater's power, and a heater on a timer and thermostat "
                 "in just the room you're in, with the door closed, beats several running all evening. Draught-proofing (door strips, a draught excluder, thick curtains) keeps the heat you pay for.")],
        serious=None,
        help=("Ways to cut a winter energy bill, biggest first:\n\n1. **Heat the people, not the house**: electric blankets, heated throws, warm layers and slippers cost pennies per hour.\n"
              "2. **Heat only the rooms you use**, doors closed, with a thermostat and timer.\n3. **Turn the thermostat down 1 degree**: it can save around 10 percent of heating costs.\n"
              "4. **Stop draughts**: strips on doors and windows, a draught excluder, thick curtains closed at dusk, a chimney balloon in unused fireplaces.\n"
              "5. **Check your tariff**: a cheaper unit rate or a time-of-use tariff (if you can run things at night) can help.\n"
              "6. **Ask about support**: many energy companies and governments have winter help schemes or grants for insulation.\n7. **Longer term**: insulation, or a heat pump, which is two to four times more efficient than plug-in heaters."),
    ),
    dict(
        name='comparison',
        stmt=r"\b(?:all|most|every one of) my friends (?:have|are|own|got|bought)\b|\beveryone (?:else )?(?:my age )?(?:has|is|seems to have)\b.{0,40}\b(?:except me|but me|and i)\b|\bi(?:'m| am) (?:so |really |)behind (?:everyone|my friends|in life)\b|\b(?:i(?:'m| am)) \d{2} and (?:still )?(?:renting|single|living with my parents|at home|no kids|haven'?t (?:achieved|done|got|found|met|bought|settled))\b",
        react=("That comparison is so painful, and so common, especially in your late twenties and thirties, when everyone's milestones seem to arrive at once and social media shows only the highlights. What feels hardest about it?"),
        causes=[(r"\d{2} and (?:still )?renting|still renting|can'?t afford (?:a house|to buy)|no house|don'?t own",
                 "Renting at 32 is completely normal now: in many countries the average age of first-time buyers is well into the thirties, and lots of people never buy. It isn't a measure of whether you're doing well. "
                 "If owning matters to you, it's a plan to make (a savings target and a timeline), not a verdict on you."),
                (r"single|no partner|not married|no kids|no children",
                 "There's no deadline for relationships or children, and people's lives move at very different speeds: lots of people meet partners and start families later, and many choose not to. "
                 "The timeline in your head is borrowed from other people's lives.")],
        serious=("If feeling like a failure has been going on for weeks, is affecting your sleep or appetite, or comes with feeling hopeless, please talk to a doctor or someone you trust: that can be low mood, and it's very treatable."),
        help=("A few things that genuinely help with comparison:\n\n1. **Remember you're comparing your inside to their outside**: friends with houses and kids have struggles you don't see.\n"
              "2. **Write down your own progress** over the last five years: things learned, hard times survived, people helped. It's usually more than it feels like.\n"
              "3. **Decide what you actually want**, not what everyone else is doing. If it's a home, make a plan; if it's not, let it go.\n"
              "4. **Mute or limit social media** for a while if it's the main trigger.\n5. **Talk to a friend about it**: you may find they feel behind in other ways."),
    ),
    dict(
        name='baby_sleep',
        stmt=r"\b(?:baby|newborn|infant|little one)(?: still)? (?:won'?t|doesn'?t|isn'?t|is not|never|can'?t|keeps) (?:sleep(?:ing)?|settle|settling|waking|wake)(?: through the night| at night| well|)\b|\bbaby (?:keeps )?waking (?:up )?(?:at night|every)",
        react=("That's exhausting, and so common. Lots of babies don't sleep through the night for the whole first year. How old is she, and how many times is she waking?"),
        causes=[(r"\b(?:[4-9]|1[0-2]|four|five|six|seven|eight|nine|ten|eleven|twelve) months?\b",
                 "Yes, that's normal. At that age many babies still wake once or twice a night, and around 8 to 10 months there's often a 'sleep regression' as they learn to crawl, pull up and notice when you leave the room. "
                 "It usually settles in a few weeks. A consistent bedtime routine, putting her down drowsy but awake, and keeping night feeds or settling quiet and dark help her learn to link sleep cycles."),
                (r"\b(?:[0-3]|one|two|three) months?|weeks old|newborn",
                 "Completely normal: young babies need to feed every few hours, day and night. Sleeping through usually comes later.")],
        serious=("Talk to your health visitor or doctor if she seems unwell, isn't feeding well, has a fever, snores loudly or pauses in breathing, or if the lack of sleep is leaving you struggling to cope. "
                 "Support for exhausted parents is part of their job."),
        help=("What helps babies sleep longer stretches:\n\n1. **A short, same-every-night routine**: bath, feed, story or song, bed.\n2. **Down drowsy but awake**, so she learns to fall asleep in the cot.\n"
              "3. **Dark, quiet and boring at night**: low light and few words for night feeds and changes.\n4. **Enough daytime naps**: overtired babies sleep worse, not better.\n"
              "5. **Pause briefly** before going in: some babies resettle on their own.\n\nAnd look after yourself: take turns with a partner if you can, and nap when she naps."),
    ),
    dict(
        name='prices_rising',
        stmt=r"\bwhy (?:are|do|have) (?:prices|things|groceries|food prices|rents?|costs)(?: still)? (?:going up|rising|so high|increasing|keep going up|gone up)\b|\bwhy is (?:everything|food|inflation) (?:so expensive|still high|rising)\b",
        react=("Mostly because inflation slowing down isn't the same as prices falling. When inflation drops from, say, 8 percent to 3 percent, prices are still rising, just more slowly, and they don't go back to where they were. "
               "On top of that, wages, rents, energy and shipping costs feed through into prices with a delay, and once businesses raise prices they rarely cut them. "
               "Central banks aim for about 2 percent a year, so some rise is normal; what changed recently was the big jump, which is now built into the price level."),
        causes=[],
        serious=None,
        help=None,
    ),
    dict(
        name='tooth_sensitive',
        stmt=r"\btooth(?:ache)? (?:hurts|aches|is sensitive|is painful|twinges|zings)\b.{0,40}\b(?:cold|hot|sweet|ice|drink|eat|bite|chew)\b|\bsensitive (?:teeth|tooth)\b|\btoothache\b",
        react=("A quick sharp pain with cold is usually tooth sensitivity: the softer layer under the enamel (dentine) is exposed, often from gum recession, brushing too hard, worn enamel or grinding. "
               "It can also be a small cavity or a cracked filling. Does it hurt only for a second with cold, or does the pain linger, throb, or come on by itself?"),
        causes=[(r"few days|recently|started|new|this week|yesterday",
                 "If it's new and only a short twinge with cold, try a sensitivity toothpaste (rub a little on the spot too) and a soft brush for a couple of weeks. If it lingers, keeps getting worse, "
                 "or you notice a hole, swelling or pain when biting, it's worth seeing a dentist."),
                (r"linger|throb|keeps hurting|by itself|at night|wakes? me|swell|hot",
                 "Pain that lingers, throbs or comes on by itself suggests the nerve is irritated, often by decay or a crack. That needs a dentist soon.")],
        serious=("Yes, if it lasts more than a week or two despite sensitivity toothpaste, the pain lingers after the cold is gone, it throbs or wakes you at night, hurts when you bite, or there's swelling. "
                 "**Get seen urgently** for facial swelling, fever, or swelling spreading to your eye or neck. A short twinge only with cold that improves with sensitivity toothpaste can usually wait for a routine check-up."),
        help=("For sensitivity: use a sensitivity toothpaste twice a day (don't rinse after brushing, just spit), a soft brush with gentle strokes, limit acidic drinks, and see a dentist if it doesn't improve in a couple of weeks."),
    ),
    dict(
        name='read_more',
        stmt=r"\b(?:want|need|wish|would like) to read more\b|\bnever have time to read\b|\bcan'?t find time to read\b",
        react=("Great goal. The trick is mostly making reading easier than the alternatives. When do you usually have a bit of free time?"),
        causes=[(r"scroll|phone|instagram|tiktok|social media|youtube|netflix",
                 "That's the time to reclaim: bedtime scrolling is often 30 to 60 minutes a night, which is a book a fortnight. Swap the phone for a book at bed: charge the phone outside the bedroom "
                 "(or across the room), keep a book on the pillow, and read even two pages. Reading paper before bed also helps sleep, unlike a bright screen.")],
        serious=None,
        help=("Ways to read more:\n\n- **Phone out of the bedroom**, book on the pillow.\n- **Ten pages a day** adds up to about 15 books a year.\n- **Audiobooks count**: commutes, walks, chores.\n"
              "- **Always carry a book or an e-reader app** for queues and waiting rooms.\n- **Quit books you don't enjoy**: reading should be the treat, not the chore."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 11
PROBLEMS += [
    dict(
        name='runner_knee',
        stmt=r"\bknees? (?:hurts?|aches?|is sore|pain|twinges?)\b.{0,40}\b(?:stairs|down ?hill|running|after (?:a )?runs?|squat|kneel)|\b(?:runner'?s knee|knee pain (?:from|after|when) running)\b",
        react=("Knee pain going down stairs is very common, especially in people who've recently started running or upped their mileage. It's often 'runner's knee': irritation behind or around the kneecap, "
               "usually from doing too much too soon or weak hip and thigh muscles. Did it start after you began running or increased your distance?"),
        causes=[(r"start(?:ed)? running|new to running|began running|increased|more miles|longer runs|couch to 5k|recently",
                 "That fits the classic pattern: the knee gets more load than the muscles around it are ready for. It usually settles with a few changes rather than stopping completely.")],
        serious=("Get it checked by a doctor or physio if: the knee is swollen, locks or gives way, you can't straighten it, it hurts at night or at rest, it followed a twist or fall, "
                 "or it isn't improving after two or three weeks of easing off."),
        help=("You usually don't need to stop completely, just ease off and build strength:\n\n1. **Cut back** to shorter, easier runs on flat ground for a week or two, and skip downhills; stop if the pain gets worse during a run.\n"
              "2. **Strengthen hips and thighs** three times a week: squats to a chair, step-ups, glute bridges, side-lying leg raises. This is what fixes it long term.\n"
              "3. **Build up slowly**: no more than about 10 percent more running per week.\n4. **Check your shoes**: running shoes wear out after roughly 500 to 800 km.\n"
              "5. **Ice for 15 minutes** after runs if it's sore.\n\nIf it isn't improving in two or three weeks, a physiotherapist can check your running and give you a plan."),
    ),
    dict(
        name='food_poisoning',
        stmt=r"\b(?:i think i (?:have|'ve got|got)|i(?:'ve| have) got|i have|might have|probably have) food poisoning\b|\bfood poisoning\b",
        react=("Sorry, that's miserable. Most food poisoning clears up on its own within a few days. The main thing is to stay hydrated. When did the symptoms start, and are you managing to keep fluids down?"),
        causes=[(r"chicken|barbecue|bbq|undercooked|reheated rice|seafood|takeaway|eggs|leftovers",
                 "That's a common source: undercooked chicken (barbecues are classic, because the outside chars before the middle cooks) can carry bacteria like campylobacter or salmonella. "
                 "Symptoms usually start within a day or two and settle in a few days.")],
        serious=("Most cases don't need a doctor. **Get medical help** if you: can't keep any fluids down, show signs of dehydration (very little or dark urine, dizziness, a dry mouth), "
                 "have blood in your stool or vomit, have a high fever, have severe stomach pain, symptoms last more than a few days, or you're pregnant, elderly or have a weak immune system."),
        help=("What to do:\n\n1. **Drink little and often**: water, or oral rehydration sachets from a pharmacy, which replace salts better than water alone.\n2. **Rest**, and eat when you feel like it: plain foods like toast, rice, bananas or soup.\n"
              "3. **Avoid alcohol, caffeine and fatty food** for a day or two.\n4. **Wash your hands well** and don't cook for others until 48 hours after symptoms stop.\n"
              "5. **Watch for the warning signs** (can't keep fluids down, blood, high fever, dizziness): those need a doctor."),
    ),
    dict(
        name='head_lice',
        stmt=r"\b(?:has|have|got|caught|keeps getting|has got) (?:nits|head lice|lice)\b|\bnits\b|\bhead lice\b",
        react=("Very common, especially in primary school, and nothing to do with cleanliness. The most reliable treatment is careful wet-combing with a fine nit comb, or a pharmacy lice treatment, then checking again. "
               "Have you treated it before?"),
        causes=[(r"second time|again|keeps coming back|came back|third time|won'?t go|every few weeks",
                 "Lice coming back is usually either eggs that survived the first treatment and hatched a week later, or catching them again from friends at school. "
                 "The fix is a second round seven to ten days later, plus checking everyone at home, and letting the school know so other families check too.")],
        serious=None,
        help=("To get rid of them for good:\n\n1. **Wet-comb thoroughly**: wash the hair, put on lots of conditioner, and comb section by section from roots to ends with a fine-toothed nit comb, wiping the comb on tissue each time.\n"
              "2. **Or use a pharmacy lice treatment** (ask the pharmacist which suits your child), and follow the instructions exactly.\n"
              "3. **Repeat after 7 to 10 days**, whatever you use: this kills newly hatched lice before they can lay eggs.\n"
              "4. **Check everyone in the house** and treat only those with live lice.\n5. **Tell the school or nursery**, so classmates get checked; otherwise they'll keep passing back.\n"
              "6. **Wet-comb once a week** for a few weeks to catch any return early.\n\nNo need to deep-clean the house: lice don't live long off the head."),
    ),
    dict(
        name='friend_hard_time',
        stmt=r"\b(?:my )?(?:best )?(?:friend|sister|brother|mum|mom|dad|colleague|cousin|neighbou?r)(?: is| has been| has| just)? (?:getting divorced|going through (?:a |her |his )?(?:divorce|breakup|break-?up|hard time|rough time|tough time)|separating|split(?: up)? (?:with|from)|lost (?:her|his) (?:job|mum|mom|dad|husband|wife|baby)|been diagnosed with)\b",
        react=("That's a lot for them, and it's kind of you to want to help. How close are you, and how are they coping so far?"),
        causes=[(r"struggling|not coping|really down|crying|can'?t cope|falling apart|not sleeping|not eating",
                 "Then just being there consistently matters most. People often stop checking in after the first week or two, exactly when it gets hardest.")],
        serious=("If they talk about not wanting to live, or you're worried about their safety, encourage them to contact their doctor or a crisis line, and don't leave it to them alone."),
        help=("How to support her:\n\n1. **Check in regularly**, especially after the first few weeks when others drift away: a quick message, \"Thinking of you, no need to reply\", means a lot.\n"
              "2. **Listen more than you advise**: let her vent without judging her ex or pushing solutions, unless she asks.\n"
              "3. **Offer specific help**, not \"let me know if you need anything\": \"Can I bring dinner on Thursday?\", \"Shall I take the kids on Saturday?\", \"Want company for the lawyer appointment?\"\n"
              "4. **Invite her out** to normal things, a walk, a film, coffee, and don't mind if she says no.\n5. **Help with practical overwhelm**: paperwork, moving, finding a family lawyer or mediator.\n"
              "6. **Look after yourself too**: supporting someone through a divorce takes energy.\n\nIf she seems stuck in very low mood for weeks, gently encourage her to see her doctor or a counsellor."),
    ),
    dict(
        name='eye_strain',
        stmt=r"\beyes? (?:are |is |get |feel )?(?:always |so |really )?(?:tired|strained|sore|dry|burning|aching|itchy|watery)\b|\beye strain\b",
        react=("Tired eyes after screen work are very common: we blink much less when focusing on a screen, so eyes dry out, and focusing at one distance for hours tires the eye muscles. "
               "Do you spend most of the day on a computer?"),
        causes=[(r"computer|screen|laptop|monitor|desk|phone",
                 "That's almost certainly the cause. Screen eye strain doesn't damage your eyes, but it's uncomfortable, and a few habits make a big difference.")],
        serious=("See an optician if it doesn't improve with the changes, you get headaches, blurred or double vision, or it's been a couple of years since your last eye test: "
                 "a small prescription or glasses for screen distance often fix it. See a doctor urgently for sudden vision changes, a painful red eye, or flashes and floaters."),
        help=("What helps tired eyes:\n\n1. **The 20-20-20 rule**: every 20 minutes, look at something about 20 feet (6 metres) away for 20 seconds.\n"
              "2. **Blink**, and use lubricating eye drops (artificial tears) if they feel dry.\n3. **Set up the screen**: an arm's length away, the top at or just below eye level, brightness matched to the room, text big enough to read comfortably.\n"
              "4. **Reduce glare**: no bright window behind or directly in front of the screen.\n5. **Get an eye test**: many people need a mild prescription or screen glasses, and some employers pay for it.\n"
              "6. **Breaks away from screens**, including the phone in the evening."),
    ),
    dict(
        name='grow_tomatoes',
        stmt=r"\b(?:want to|going to|like to|plan to|trying to|how (?:do|to)) (?:grow|plant|start) (?:some |my own |)tomato(?:es| plants)?\b|\bgrowing tomatoes\b",
        react=("Great choice: tomatoes are one of the most rewarding things to grow. Will you start from seed or buy young plants, and how much sun does your spot get?"),
        causes=[(r"balcony|patio|pots?|containers?|small (?:garden|space)|window ?sill|flat",
                 "A balcony works well for tomatoes if it gets at least six hours of sun. Choose compact or bush varieties (like 'Tumbling Tom' or 'Balconi Red', or any cherry tomato labelled for containers), "
                 "in a large pot (20 litres or more) or a grow bag, with a sturdy support.")],
        serious=None,
        help=("Timing (for a temperate climate; adjust for where you live):\n\n- **From seed**: sow indoors on a warm, sunny windowsill **6 to 8 weeks before the last frost**: in the UK and northern Europe that's around **late February to early April**.\n"
              "- **Young plants**: buy them in **May** from a garden centre.\n- **Move them outside** only after the last frost and when nights stay above about 10 C: usually **mid-May to early June**.\n"
              "  Harden them off first by putting them out during the day for a week.\n- **Harvest** from about July to September.\n\n"
              "On a balcony: big pots, good compost, water daily in hot weather, and tomato feed once a week after the first flowers appear."),
    ),
    dict(
        name='fridge_noise',
        stmt=r"\b(?:fridge|freezer|refrigerator)(?: is| keeps)? (?:making|makes) (?:a |this |)(?:buzzing|humming|clicking|knocking|rattling|loud|strange|weird|gurgling)\b|\b(?:fridge|freezer) (?:is |keeps )?(?:buzzing|humming|clicking|rattling|noisy|loud)\b",
        react=("Some humming and the odd click are normal: that's the compressor starting and stopping, and gurgling is coolant moving. A new, loud or constant buzz is worth a look. How old is it, and is it still keeping things cold?"),
        causes=[(r"\b(?:8|9|10|11|12|13|14|15|eight|nine|ten|eleven|twelve|fifteen) years",
                 "At that age a fridge is getting towards the end of a typical 10 to 15 year life, and a louder buzz is often the compressor or the fan wearing. It may keep going for a while yet, "
                 "but keep an eye on the temperature (the fridge should be below 5 C, the freezer around minus 18 C).")],
        serious=("It isn't dangerous on its own. Signs it's actually failing: food not staying cold, the compressor running non-stop or clicking on and off every few minutes, frost building up fast, or a burning smell (unplug it). "
                 "A repair is often worth it for the fan or a thermostat; a failing compressor on an old fridge usually isn't, and a new efficient fridge also costs less to run."),
        help=("Things to try: make sure it's level and not touching the wall or cupboards (vibration buzzes), leave a few centimetres of space behind it, clean the dust off the coils at the back or underneath, "
              "and check the freezer fan isn't blocked by ice or food. If it's still loud and getting worse, get a repair quote, and compare it with the cost of a new energy-efficient model."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 12: good news, parties, embarrassment, coding, flowers, couples, pets
PROBLEMS += [
    dict(
        name='passed_test',
        stmt=r"\b(?:i|we) (?:just |finally |actually )?passed (?:my |our |the )?(?:driving test|driving exam|test|exam|exams|theory test|finals|bar exam|interview|probation)\b",
        react=("Congratulations, that's brilliant news! All that practice paid off. How are you going to celebrate?"),
        causes=[(r"first (?:try|time|go|attempt)|first-time",
                 "First time, even better! Lots of people need two or three goes, so that's a real achievement. Enjoy the moment."),
                (r"(?:second|third|fourth|2nd|3rd) (?:try|time|go|attempt)",
                 "And sticking with it after a setback makes it even more of an achievement. Well done for not giving up!")],
        serious=None,
        help=("Ideas for a new driver: a short drive somewhere nice with a friend, then build up to motorways and night driving with an experienced passenger at first. "
              "Look into new-driver insurance (some cover is cheaper with a black box), and consider a post-test course on motorway or night driving."),
    ),
    dict(
        name='milestone_party',
        stmt=r"\b(?:my )?(?:grandad|granddad|grandpa|grandfather|grandma|gran|nan|nana|grandmother|mum|mom|dad|mother|father|aunt|uncle|great[- ]?\w+)(?:'s)? (?:turns|is turning|will be|'ll be|is going to be) (?:70|75|80|85|90|95|100|seventy|eighty|ninety|a hundred)\b|\b(?:70th|80th|90th|100th|seventieth|eightieth|ninetieth|hundredth) birthday\b",
        react=("What a milestone! That's a wonderful thing to celebrate. Is he up for a big gathering, or would something quieter suit him better?"),
        causes=[(r"party|celebrat|gathering|do something|surprise",
                 "Lovely idea. For a big birthday at that age, the best parties are about people and memories rather than anything elaborate, and planned around his energy: an afternoon works better than a late night.")],
        serious=None,
        help=("Ideas for a 90th:\n\n1. **An afternoon tea or lunch party** at home, a favourite restaurant or a village hall: easy on energy, easy for all ages.\n"
              "2. **A memory table or photo wall** with pictures from every decade of his life; guests love it.\n3. **A memory book**: ask family and friends to send a message, a photo or a favourite story beforehand.\n"
              "4. **Music from his era**, and maybe his favourite song for a toast.\n5. **A short slideshow** or a few people sharing a quick story about him.\n"
              "6. **A card from the monarch or head of state**: in the UK, you can request a card from the King for a 100th; for a 90th, a local mayor or councillor sometimes visits or sends a card if you ask.\n"
              "7. **Practical touches**: comfortable seating, a quiet room to rest, accessible toilets, and an early finish.\n\nInvite old friends and family he hasn't seen in a while: that's usually the best present."),
    ),
    dict(
        name='embarrassed',
        stmt=r"\b(?:something (?:really )?embarrassing|so embarrassed|really embarrassed|mortified|humiliated|made a fool of myself|said something (?:stupid|dumb|awkward|embarrassing)|cringe|cringing)\b",
        react=("Oh, that horrible replaying feeling. It's so common, and it almost always feels much bigger to us than to anyone else. What happened?"),
        causes=[(r"everyone (?:heard|saw|was there)|in front of|whole (?:office|team|room)|meeting|all saw",
                 "Even so, most people forget other people's awkward moments within a day or two: they're busy worrying about their own. Psychologists call it the spotlight effect: we hugely overestimate how much others notice and remember.")],
        serious=None,
        help=("How to move on:\n\n1. **Remember the spotlight effect**: people notice and remember far less than it feels like.\n2. **If it hurt or offended someone**, a short, light apology clears the air: \"Sorry about that comment yesterday, it came out wrong.\" "
              "If it was just awkward, you don't need to mention it again; a joke about yourself works too.\n3. **Catch the replay**: when it pops into your head, name it (\"there's that memory again\") and turn to something that needs your attention.\n"
              "4. **Ask what you'd tell a friend** who did the same thing: probably \"nobody cares as much as you think\".\n5. **Give it time**: the sting fades a lot within a week or two.\n\nEveryone has a cringe memory like this; it's part of being human."),
    ),
    dict(
        name='learn_code',
        stmt=r"\b(?:learn(?:ing)? (?:to code|coding|programming|python|javascript|web development|sql)|become a (?:developer|programmer|software engineer)|get into (?:tech|coding|programming))\b",
        react=("It's very doable, and lots of people start at 40 or later. Whether it's worth it depends on what you want from it: a career change, automating parts of your current job, or a hobby. Which is it for you?"),
        causes=[(r"account|finance|bookkeep|excel|spreadsheet|analyst|data|admin",
                 "That's a great starting point. In accounting and finance, coding is valuable even without changing career: **Python** and **SQL** let you automate spreadsheets, clean data and build reports, and they're in high demand in finance roles. "
                 "Your domain knowledge is an advantage many younger developers don't have, and moving into finance analytics or data roles is a well-trodden path.")],
        serious=None,
        help=("Yes, it's worth it, especially if you have a clear use for it. How to start:\n\n1. **Pick one language**: Python is the friendliest and most useful outside pure software work.\n"
              "2. **Learn with a real problem from your own work**, such as automating a report or tidying a spreadsheet: it sticks much better than abstract exercises.\n"
              "3. **Free courses**: CS50's Introduction to Programming with Python, freeCodeCamp, or 'Automate the Boring Stuff with Python' (free online).\n"
              "4. **30 to 60 minutes most days** beats long weekend sessions.\n5. **Build small projects** and keep them on GitHub, which doubles as a portfolio.\n\n"
              "Age is rarely the barrier; consistency is. Career changers in their forties are common, and combining coding with your accounting experience is especially valuable."),
    ),
    dict(
        name='cut_flowers',
        stmt=r"\b(?:keep|make) (?:cut )?(?:flowers|roses|tulips|a bouquet|bouquets|peonies|lilies|sunflowers) (?:fresh|last|alive)\b|\bcut flowers\b",
        react=("Clean vase, fresh water every two days, and a fresh angled cut on the stems: those three make the biggest difference. Which flowers are they?"),
        causes=[(r"roses?",
                 "For roses: cut the stems at an angle under water if you can (it stops air bubbles blocking them), remove any leaves below the water line, and use flower food. "
                 "If a head starts to droop, re-cut the stem and stand the rose in hot (not boiling) water for an hour, then back into cool water: it often revives them. "
                 "Keep them out of sunlight, away from radiators and away from fruit bowls (ripening fruit gives off ethylene, which ages flowers)."),
                (r"tulips?",
                 "Tulips keep growing in the vase and bend towards light. Use cold water, trim them, and turn the vase daily. Don't mix them with daffodils unless the daffodils have stood alone for a day: their sap harms other flowers."),
                (r"lil(?:y|ies)",
                 "For lilies: remove the orange pollen anthers as the flowers open (they stain, and they're toxic to cats), and pull off each flower as it fades so the buds keep opening.")],
        serious=None,
        help=None,
    ),
    dict(
        name='money_couple',
        stmt=r"\b(?:my )?(?:partner|husband|wife|boyfriend|girlfriend) and i (?:keep |always |constantly )?(?:argue|arguing|fight|fighting|disagree|clash|bicker)\w* (?:about|over) (?:money|spending|finances|bills|budget|saving)\b|\bargu\w* about money\b",
        react=("Money is one of the most common things couples argue about, usually because it's tied to deeper things like security, freedom and fairness. What's at the heart of it for you two?"),
        causes=[(r"save|saver|spend|spender|spends|splurge|frugal|careful",
                 "A saver and a spender is one of the most common combinations, and it can work really well once you stop treating it as right versus wrong: the saver brings security, the spender brings enjoyment. "
                 "The fix is usually a system you both agree on, so you don't have to negotiate every purchase.")],
        serious=None,
        help=("A system that works for many couples:\n\n1. **Have the conversation calmly, not mid-argument**: talk about what money means to each of you (safety, freedom, treats, the future).\n"
              "2. **Agree shared goals and a budget together**: bills, savings and a joint pot for shared things.\n3. **Automate the savings** on payday, so the saver feels safe.\n"
              "4. **Give each person a personal 'fun money' amount** each month, spent with no questions asked, so the spender feels free.\n"
              "5. **Set a threshold for big purchases**: anything over an agreed amount gets discussed first.\n6. **A short monthly money check-in** keeps small worries from becoming fights.\n\n"
              "If it keeps escalating, a couples counsellor or a free money-guidance session can help you find a middle ground."),
    ),
    dict(
        name='cat_wakes',
        stmt=r"\b(?:cat|kitten)s? (?:keeps |always |)(?:waking|wakes|wake) (?:us|me) up\b|\b(?:cat|kitten) (?:meows|cries|yowls|scratches) (?:at night|in the morning|outside (?:the |our |my )?(?:bedroom )?door)\b",
        react=("Early-morning cats are a classic! Usually she's hungry, bored, or has learned that meowing gets you up. Does she get fed as soon as you get up?"),
        causes=[(r"meows?|cries|yowls|scratch\w* (?:at )?(?:the )?door|outside (?:the )?(?:bedroom )?door",
                 "The meowing at the door works because, sooner or later, someone gets up, so she's learned it pays. The key is to stop rewarding it completely: no getting up, no talking to her, no feeding straight after."),
                (r"fed|feed|breakfast|food",
                 "If breakfast comes as soon as you get up, she's learned that waking you means food. Breaking that link is the fix.")],
        serious=("If an older cat suddenly starts crying at night, see the vet: thyroid problems, high blood pressure or confusion can cause it."),
        help=("How to stop the 5am wake-up:\n\n1. **Play hard before bed**: 10 to 15 minutes of chasing a wand toy until she's tired, then a meal: cats naturally hunt, eat, groom, then sleep.\n"
              "2. **Use an automatic feeder** set for 5am or earlier, so food comes from the machine, not you.\n3. **Never respond to the meowing**: no getting up, no talking, no shushing. Wear earplugs; it usually gets worse for a few days before it stops.\n"
              "4. **Wait before feeding** in the morning: get up, do something else for 15 minutes, then feed, so waking you isn't linked to food.\n"
              "5. **Give her daytime entertainment**: a window perch, puzzle feeders, toys to stop her saving all her energy for dawn.\n\nConsistency for two or three weeks usually fixes it."),
    ),
    dict(
        name='new_puppy',
        stmt=r"\b(?:i(?:'m| am)|we(?:'re| are)) (?:getting|bringing home|collecting|picking up|adopting) (?:a |our |my )?(?:new )?(?:puppy|dog|pup|kitten)\b",
        react=("How exciting! The first few weeks with a puppy are tiring but so much fun. What breed is it, and have you had a dog before?"),
        causes=[(r"border collie|collie|husky|working|spaniel|vizsla|malinois|shepherd",
                 "A border collie is a wonderful choice, but they're one of the most energetic and intelligent breeds: they need lots of mental stimulation as well as exercise, or they invent their own jobs (like herding the children). "
                 "Puzzle toys, training sessions and, later, activities like agility suit them really well.")],
        serious=None,
        help=("A puppy shopping list:\n\n- **Crate** (sized for adult size, with a divider) and a **bed** with washable covers\n- **Food and water bowls**, and the **same food** the breeder or shelter used, to start with\n"
              "- **Collar, ID tag and lead**; a **harness** for walks\n- **Chew toys** (lots: teething lasts months), plus a puzzle toy or snuffle mat\n- **Training treats** (small and soft) and a treat pouch\n"
              "- **Poo bags**, **puppy pads** for the first nights, and **enzyme cleaner** for accidents\n- **Puppy shampoo, brush** and nail clippers\n- **Baby gates** to block off rooms and stairs\n\n"
              "Also book a vet check in the first week, sort pet insurance before you collect, and check vaccinations and microchip details."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 13: plans and projects
PROBLEMS += [
    dict(
        name='redecorate',
        stmt=r"\b(?:redecorat\w+|repaint\w*|painting|doing up|renovating|decorating) (?:the |my |our )?(?:living room|lounge|bedroom|kitchen|bathroom|hallway|hall|nursery|office|study|flat|house|room)\b",
        react=("Fun project! What's the room like at the moment: how much natural light does it get, and what feel are you after, cosy, calm, bright?"),
        causes=[(r"dark|small|tiny|little light|north.facing|no light|gloomy|cramped",
                 "For a small, dark room, counter-intuitively, very pale colours can look grey and flat without much light. Warm off-whites and soft warm neutrals work better than stark white or cool greys.")],
        serious=None,
        help=("Colours that work in a small, dark room:\n\n- **Warm whites and creams** (with a hint of yellow or pink): they glow rather than going grey.\n"
              "- **Soft warm neutrals**: mushroom, warm beige, pale clay or blush.\n- **Or embrace the dark**: a deep green, navy or terracotta on all walls makes a small room feel cosy and intentional rather than gloomy.\n\n"
              "Tricks that help either way: paint the ceiling the same or a shade lighter, use mirrors opposite the window, choose an eggshell or satin finish to bounce light, "
              "layer lamps at different heights, and keep floors and big furniture lighter. Always test sample pots on two walls and look at them morning and evening before committing."),
    ),
    dict(
        name='job_fair',
        stmt=r"\b(?:job|careers?|graduate|recruitment) (?:fair|event|expo|day)\b",
        react=("Good move: job fairs are a great way to meet people who actually hire. What field are you in, and what kind of role are you hoping for?"),
        causes=[(r"graduate|student|degree|just finished|biology|science|engineering|business|first job",
                 "As a graduate, employers at fairs mostly want to see curiosity and how you'd fit, not years of experience. A short, confident introduction and good questions will set you apart.")],
        serious=None,
        help=("How to prepare for a job fair:\n\n1. **Check the list of employers** and pick your top five to ten; read a little about each (what they do, graduate schemes, recent news).\n"
              "2. **Prepare a 30-second introduction**: name, degree, what you're interested in, and one thing you've done that shows it (a project, lab work, a placement).\n"
              "3. **Bring printed CVs** (10 to 20 copies), tailored slightly to your field, and a pen and notebook.\n4. **Have two or three good questions** per employer: what a typical first year looks like, what skills they value, how to stand out in applications.\n"
              "5. **Dress smart-casual to business**, and comfortable shoes.\n6. **Collect names and contact details**, take notes straight after each chat, and follow up within a day or two by email or LinkedIn, mentioning what you talked about."),
    ),
    dict(
        name='first_instrument',
        stmt=r"\b(?:son|daughter|kid|child|boy|girl)(?: wants| would like| is keen| asked)? to (?:learn|play|start) (?:an |a )?(?:instrument|music)\b|\b(?:first|best) instrument (?:for|to start)\b",
        react=("Lovely! Learning an instrument is a wonderful thing at any age. How old is she, and what kind of music does she love?"),
        causes=[(r"\b(?:[4-9]|four|five|six|seven|eight|nine)\b",
                 "At that age, the best first instruments are ones she can make a nice sound on quickly and that fit her hands: piano or keyboard is the classic all-round start, "
                 "and recorder, ukulele or a small violin (they come in child sizes) are great too.")],
        serious=None,
        help=("Good first instruments for a young child:\n\n- **Piano or keyboard**: easy to get a pleasant sound, teaches reading music and harmony, and a cheap keyboard with full-size keys is fine to start.\n"
              "- **Ukulele**: small, cheap, soft nylon strings, and she can strum songs within weeks.\n- **Recorder**: very cheap, often taught at school, a good taste of reading music.\n"
              "- **Violin**: available in child sizes, but harder to make a nice sound early, so it needs patience.\n- **Drums**: great for rhythm-loving kids; electronic kits with headphones save your ears.\n\n"
              "The best choice is usually the one she's excited about. Try a few at a music shop or a taster lesson, keep practice short (10 to 15 minutes a day), and find a teacher who makes it fun."),
    ),
    dict(
        name='hospital_visit',
        stmt=r"\b(?:visiting|visit|going to see|seeing) (?:my |a |our )?(?:\w+ )?(?:friend|mum|mom|dad|gran|grandma|grandad|grandpa|sister|brother|aunt|uncle|colleague|neighbou?r|partner)\b.{0,20}\b(?:in|at the) hospital\b|\b(?:in|at the) hospital\b.{0,30}\bvisit",
        react=("That's kind of you; visits mean a lot in hospital, where days are long. Do you know how long she'll be in, and how she's feeling?"),
        causes=[(r"surgery|operation|op\b|procedure",
                 "After surgery she may be tired and sore, so a shorter visit (30 to 60 minutes) and calm company are perfect. Check visiting hours, and whether there are any restrictions on food or flowers on her ward.")],
        serious=None,
        help=("Thoughtful things to bring to someone in hospital:\n\n- **A phone charger with a long cable** (often the most useful gift of all)\n- **Lip balm, hand cream, dry shampoo or face wipes**: hospital air is very dry\n"
              "- **An eye mask and earplugs** for noisy wards\n- **Something to pass the time**: magazines, a puzzle book, a light novel, or downloaded films or podcasts\n"
              "- **Cosy socks** with grips, or comfortable pyjamas\n- **Snacks or drinks**, but check first if she's allowed to eat normally after surgery\n\n"
              "Many wards don't allow flowers anymore, so check first. Most of all, bring yourself: a cheerful chat and letting her rest when she's tired is what she'll remember."),
    ),
    dict(
        name='first_flat',
        stmt=r"\b(?:just |recently )?(?:moved into|moving into|got|bought|rented) (?:my |our )?(?:first |new )?(?:flat|apartment|home|house|place)\b",
        react=("Congratulations on your own place! That's a big step. Is it furnished, and what's your budget like for setting up?"),
        causes=[(r"unfurnished|empty|nothing in it|no furniture|bare",
                 "Unfurnished means you get to make it yours, but it helps to prioritise: sleep, cook, and sit first, and everything else can come gradually.")],
        serious=None,
        help=("What you need first, in order:\n\n1. **A bed** (or at least a good mattress) and bedding: sleep comes first.\n2. **Kitchen basics**: a pan, a saucepan, a baking tray, a knife and chopping board, two plates, bowls, mugs, cutlery, a kettle, tea towels.\n"
              "3. **Cleaning kit**: bin and bags, cloths, washing-up liquid, all-purpose spray, a mop or vacuum, toilet roll.\n4. **Something to sit on**: a sofa or chairs (second-hand is great value).\n"
              "5. **Practical bits**: a toolkit, light bulbs, extension leads, a shower curtain if needed, curtains or blinds for the bedroom, a first-aid kit.\n\n"
              "Also on day one: take meter readings, set up energy, water, internet and council tax, and get contents insurance. Facebook Marketplace, Freecycle and charity furniture shops are great for the rest."),
    ),
    dict(
        name='keto',
        stmt=r"\b(?:keto|ketogenic|low.carb|intermittent fasting|carnivore diet|paleo|atkins)\b",
        react=("That's a big change. Keto means cutting carbohydrates very low (usually under 20 to 50 g a day), so the body burns fat for fuel. What's your main goal with it: weight loss, blood sugar, or energy?"),
        causes=[],
        serious=("For most healthy adults it's safe in the short term, and it can help weight loss. But talk to your doctor first if you have diabetes (especially on insulin or tablets that lower blood sugar), "
                 "kidney or liver problems, heart disease or high cholesterol, are pregnant or breastfeeding, or have a history of eating disorders.\n\n"
                 "Expect the 'keto flu' in the first week (headache, tiredness, irritability): plenty of water, salt and electrolytes help. Other common issues: constipation (eat lots of non-starchy vegetables), "
                 "and it's hard to stick to long term. Many people do well with a less extreme lower-carb approach that's easier to keep up."),
        help=("For a good start on keto: plan meals around protein, non-starchy vegetables and healthy fats (eggs, fish, chicken, olive oil, avocado, nuts), drink plenty of water and get enough salt, "
              "and check your progress after a few weeks. If you take medication for blood sugar or blood pressure, see your doctor first, as doses may need changing."),
    ),
    dict(
        name='baby_shower',
        stmt=r"\b(?:baby shower|gender reveal|sip and see)\b",
        react=("How lovely! Are you hosting it, and what kind of feel are you after: games and fun, or more relaxed and chatty?"),
        causes=[],
        serious=None,
        help=("Baby shower games that work well for about 20 guests:\n\n1. **Guess the baby photo**: everyone brings a baby picture; guests match them to people.\n"
              "2. **Baby bingo**: guests fill bingo cards with gifts they think will be opened; mark them off as the mum-to-be unwraps.\n"
              "3. **Measure the bump**: guests cut a ribbon to the length they think goes round the bump; closest wins.\n"
              "4. **Advice and predictions cards**: guests write advice for the parents and guess the birth date, weight and hair colour.\n"
              "5. **Nappy (diaper) chocolate game**: melted chocolate bars in nappies; guess the bar by sight and smell.\n6. **Baby name race**: list a baby name for each letter of the alphabet in two minutes.\n"
              "7. **Don't say 'baby'**: everyone gets a clothes peg; say 'baby' and someone can steal it.\n\nKeep it to three or four games, with small prizes, and check with your sister which she'd enjoy."),
    ),
    dict(
        name='eulogy',
        stmt=r"\b(?:give|giving|write|writing|do|deliver|read|say) (?:a |the )?(?:eulogy|speech at (?:the |his |her )?funeral|tribute at (?:the |his |her )?funeral)\b",
        react=("I'm sorry about your loss, and it's an honour to be asked, even if it feels daunting. You don't have to be a great speaker: the people there just want to hear about the person they loved."),
        causes=[],
        serious=None,
        help=("A simple way to write it:\n\n1. **Start by jotting memories**: ask family for stories too. What was he like? What did he love? What did he always say? What will you miss?\n"
              "2. **Pick three or four themes or stories** that show who he was: a funny moment, how he treated people, something he was passionate about.\n"
              "3. **A simple structure** (3 to 5 minutes, about 400 to 700 words):\n   - who you are and how you knew him;\n   - a few stories that capture him;\n   - what he meant to you and others;\n   - a short goodbye or a line he'd have liked.\n"
              "4. **It's fine to include gentle humour**: it often brings real comfort.\n5. **Write it out in full**, in large print, and read it aloud a few times beforehand.\n"
              "6. **On the day**, take your time, pause if you need to, and have a backup person who can finish it for you if emotion takes over: that's completely okay."),
    ),
    dict(
        name='used_car',
        stmt=r"\b(?:bought|buying|getting|got|looking at|thinking of buying) (?:a |an )?(?:second.hand|used|pre.owned|old) (?:car|van|motorbike|vehicle)\b",
        react=("Good luck with it! A bit of checking now saves money later. How many miles has it done, and do you have its service history?"),
        causes=[(r"\b(?:1\d\d|2\d\d)[,.]?\d{3}\b|\b1\d\d ?k\b|high mileage|lots of miles",
                 "That's high mileage, but how it was looked after matters more than the number: a well-serviced car at 120,000 miles can be better than a neglected one at 60,000. "
                 "At that mileage, some parts are often due (cambelt, clutch, suspension), so it's worth knowing what's already been done.")],
        serious=None,
        help=("What to check on a used car (especially a high-mileage one):\n\n1. **Service history**: regular servicing, and whether the **cambelt (timing belt)** has been changed if the car has one; it's often due around 60,000 to 100,000 miles, and an expensive engine repair if it snaps.\n"
              "2. **History check**: the registration number on the government MOT or inspection site, plus a paid history check for outstanding finance, write-offs or theft.\n"
              "3. **Fluids and leaks**: oil level and colour, coolant, and drips under the car.\n4. **Tyres and brakes**: even tread, no grinding or pulling.\n"
              "5. **Clutch and gearbox**: smooth changes, no slipping or crunching.\n6. **Warning lights** that come on at start and go off.\n7. **Rust**, especially sills and wheel arches, and signs of accident repair (uneven gaps, mismatched paint).\n\n"
              "If you've already bought it: book a full service and a mechanic's once-over now, and budget for the parts due at that mileage."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 14: hobbies and outings
PROBLEMS += [
    dict(
        name='knit_tension',
        stmt=r"\b(?:stitches|knitting|tension) (?:keep |keeps |are |is )?(?:getting |too |so |really |)(?:tight|tighter|loose|looser|uneven|wonky)\b",
        react=("Very common for beginners: tension creeps tighter as you concentrate. The good news is it evens out with practice."),
        causes=[],
        serious=None,
        help=("How to loosen tight stitches:\n\n1. **Relax your hands**: tension tightens when you grip; pause, shake out your hands, and breathe.\n"
              "2. **Knit on the thick part of the needle**: push each new stitch onto the full width of the needle, not the tip, so it forms at the right size.\n"
              "3. **Don't pull the yarn after each stitch**: let the needle size the stitch, not your tug.\n4. **Hold the yarn more loosely**: wrap it once round a finger instead of several times.\n"
              "5. **Go up a needle size** if it's still tight, at least while you learn.\n\nAnd don't worry about a slightly wonky first scarf: everyone's has one, and it washes and blocks out a lot."),
    ),
    dict(
        name='keep_chickens',
        stmt=r"\b(?:getting|get|keep|keeping|thinking (?:about|of) getting|want(?:ing)? to get|buy|buying) (?:some |a few |backyard |)(?:chickens|hens|ducks|quail)\b",
        react=("Lovely idea: fresh eggs and surprisingly characterful pets. How much space do you have, and do you know if your area allows them?"),
        causes=[(r"garden|yard|space|lawn|plot",
                 "A medium garden is plenty for three or four hens: they need about a square metre each in the coop run, more if they free-range part of the day. Expect them to dig up lawns and flower beds if they roam.")],
        serious=None,
        help=("They're not hard, but they do need daily care:\n\n- **Every day**: let them out in the morning and shut them in at dusk (foxes are the biggest danger), fresh water, layers' pellets, and collect eggs.\n"
              "- **Weekly**: clean out the coop and change the bedding.\n- **Regularly**: check for red mite and lice, and worm them a couple of times a year.\n"
              "- **Start with three or four hens** (they're social, never keep one alone); point-of-lay hens or rescued ex-battery hens are easy starters.\n"
              "- **A secure coop and run** with wire buried or skirted against digging predators.\n- **Holidays**: you'll need a neighbour to help.\n\n"
              "Check local rules (and your tenancy or deeds) first, and register your flock if your country requires it. Roosters are noisy and not needed for eggs."),
    ),
    dict(
        name='multi_day_hike',
        stmt=r"\b(?:multi.day|long.distance|backpacking|thru.?hike|overnight) (?:hike|hiking|trek|walk|trip)\b|\bhike (?:for|over) (?:a few|several|\d+) days\b",
        react=("Exciting step up! Multi-day hikes are amazing. Do you want to carry a tent and camp, or stay in huts, hostels or B&Bs along the way?"),
        causes=[],
        serious=None,
        help=("How to start with multi-day hiking:\n\n1. **Pick a well-marked, popular route with accommodation**: two or three days, with places to stay, food and the option to bail out. "
              "Examples: in the UK, the Cotswold Way in sections, Hadrian's Wall Path or the West Highland Way; in Europe, hut-to-hut routes in the Alps; many countries have national trails.\n"
              "2. **Build up first**: a couple of long day hikes (15 to 20 km) with the pack you'll carry.\n3. **Go light**: aim for under 8 to 10 kg if you're not camping; every gram counts by day three.\n"
              "4. **Key kit**: broken-in boots, blister plasters, waterproof jacket and trousers, layers, a map plus offline map app, head torch, first aid kit, water and snacks.\n"
              "5. **Plan daily distances** you can enjoy (15 to 20 km), and book accommodation ahead in summer.\n6. **Tell someone your route** and check the forecast.\n\n"
              "Baggage-transfer services on popular trails let you carry only a day pack, which is a great first step."),
    ),
    dict(
        name='journaling',
        stmt=r"\b(?:start|starting|get into|try|begin) (?:a )?(?:journal\w*|diary|writing a diary|keeping a diary)\b",
        react=("Lovely habit to start: even a few lines a day helps you notice patterns and clear your head. What's drawing you to it?"),
        causes=[(r"(?:don'?t|never|can'?t) know what to write|no idea what to write|blank page|what (?:do|should) i write",
                 "That's the most common block, and prompts solve it. Some that work well:\n\n- Three things that happened today, and how I felt about them.\n- One thing I'm grateful for, and why.\n"
                 "- What's taking up most space in my head right now?\n- What would make tomorrow good?\n- Something I learned or noticed today.\n- A conversation I keep replaying, and what I wish I'd said.\n\n"
                 "Keep it short (five minutes, or one page), write badly on purpose, and do it at the same time each day: with your morning coffee or before bed.")],
        serious=None,
        help=("Easy ways to start: five minutes a day, at the same time; a notebook you like; no rules about grammar or neatness; and a prompt when you're stuck, like 'Three things from today'. "
              "Bullet journaling or a one-line-a-day diary are great if you prefer short entries."),
    ),
    dict(
        name='road_trip',
        stmt=r"\broad ?trip (?:across|around|through|in|to|round) (?P<where>[A-Z][a-z]+(?: [A-Z][a-z]+)?)\b|\b(?:drive|driving) (?:around|across|through|round) (?:the )?(?P<where2>[A-Z][a-z]+(?: [A-Z][a-z]+)?)\b",
        react=("That sounds amazing! How many days do you have, and do you prefer packing in sights or slower days with long stops?"),
        causes=[(r"\b(?:a|one) week|seven days|7 days|\d+ days|weekend|fortnight|two weeks",
                 "That's a good amount of time: plan for about 3 to 4 hours' driving a day, so there's time to stop, walk and explore rather than just drive.")],
        serious=None,
        help=None,
        compute='route',
    ),
    dict(
        name='learn_swim',
        stmt=r"\b(?:learning|learn|learnt|started) (?:to swim|swimming)\b|\bcan'?t swim\b",
        react=("That's brilliant: lots of adults learn, and it's never too late. Are you having lessons, or practising on your own?"),
        causes=[(r"scared|afraid|fear|panic|nervous|anxious",
                 "Fear of putting your face in the water is the most common hurdle for adult learners, and it's very workable with small, gradual steps.")],
        serious=None,
        help=("How to get comfortable putting your face in:\n\n1. **Start in the shallow end**, standing, holding the side.\n2. **Practise blowing bubbles**: hum or blow out through your nose and mouth with just your mouth in the water, then nose too.\n"
              "3. **Then lower your face for a second**, blowing out the whole time; breathing out stops water going up your nose.\n4. **Goggles help a lot**: seeing underwater makes it far less scary. A nose clip helps too.\n"
              "5. **Build up slowly**: a few seconds longer each session, and pick up something from the bottom with your hands.\n"
              "6. **Adult beginner lessons** are made for exactly this, and instructors are used to fear of water.\n\nGo at your pace: small, repeated steps beat forcing it."),
    ),
    dict(
        name='sourdough_starter',
        stmt=r"\b(?:sourdough )?starter (?:isn'?t|is not|won'?t|doesn'?t|didn'?t|stopped|has stopped|not) (?:bubbl\w*|ris\w*|doubl\w*|active|working|growing)\b|\bstarter (?:is )?(?:dead|flat|sluggish|smells)\b",
        react=("Don't give up on it yet: starters are often slow at first. How old is it, what flour are you using, and how warm is your kitchen?"),
        causes=[(r"\b(?:[1-7]|one|two|three|four|five|six|seven) days?\b|few days|this week",
                 "It's almost certainly not dead, just young. Many starters bubble on days one or two (from bacteria, not yeast), then go quiet around days three to five before the wild yeast takes over. "
                 "Most need one to two weeks to become reliably active.")],
        serious=("It's very hard to kill a starter. It's only truly dead if it has pink or orange streaks (throw it away) or fuzzy mould. Grey liquid on top ('hooch') just means it's hungry: pour it off and feed it."),
        help=("To wake it up:\n\n1. **Keep feeding daily**: discard all but about 50 g, then add 50 g flour and 50 g water.\n2. **Use some wholemeal or rye flour**: it has more wild yeast and nutrients than white flour.\n"
              "3. **Keep it warm**: around 24 to 27 C is ideal; near (not on) a radiator, or in the oven with just the light on.\n4. **Use filtered or boiled-and-cooled water** if your tap water is heavily chlorinated.\n"
              "5. **Be patient**: it's ready when it reliably doubles within 4 to 8 hours of feeding."),
    ),
    dict(
        name='volunteer',
        stmt=r"\b(?:want|like|would like|thinking about|looking) to (?:do some )?volunteer\w*\b|\bvolunteer(?:ing)? (?:somewhere|opportunities|work)\b|\bdo some volunteering\b",
        react=("That's a lovely thing to do. What do you enjoy, and how much time could you give: a few hours a week, or the odd day here and there?"),
        causes=[(r"animals?|dogs?|cats?|pets?|horses?|wildlife",
                 "Animal charities always need help, and there's something for every schedule.")],
        serious=None,
        help=("Where to volunteer with animals:\n\n- **Local animal shelters and rescues** (dog and cat rescues, RSPCA or SPCA branches, Humane Societies): dog walking, socialising cats, cleaning, fundraising.\n"
              "- **Wildlife rescue centres and hedgehog or bird hospitals**: feeding, cleaning, sometimes transport.\n- **Horse and donkey sanctuaries**: grooming, mucking out, visitor days.\n"
              "- **City farms and nature reserves**: animal care plus outdoor work.\n- **Guide-dog or assistance-dog charities**: puppy socialising or fostering.\n- **Dog-borrowing schemes** that match you with elderly owners who need walks for their dogs.\n\n"
              "Search your area plus 'animal volunteering', or use a volunteering website; most shelters ask for a short induction and a regular weekly slot."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 16 (after fresh round 9; round 9 is test-informed from here on)
PROBLEMS += [
    dict(
        name='expecting',
        stmt=r"\b(?:my )?(?:wife|partner|girlfriend|fianc[eé]e) is (?:pregnant|expecting)\b|\bwe(?:'re| are) (?:pregnant|expecting(?!\s+(?:about|around|roughly|maybe|up\s+to|over|nearly|some)?\s*\d))\b|\bi(?:'m| am) going to be a (?:dad|father|mum|mom|mother|parent)\b",
        react=("Congratulations, that's wonderful news! How are you feeling about it: mostly excited, or a mix of everything?"),
        causes=[(r"terrified|scared|worried|nervous|bad (?:dad|father|parent|mum|mom)|not ready|anxious",
                 "That fear is completely normal, and honestly a sign you'll care a lot, which is most of what makes a good parent. Nobody knows how to do it before they start; you learn on the job, together.")],
        serious=None,
        help=("Good ways to prepare as a first-time dad:\n\n1. **Go to the appointments and scans** you can, and antenatal or parenting classes together: you'll learn the practical basics and meet other parents.\n"
              "2. **Learn the hands-on stuff**: nappies, bathing, swaddling, safe sleep. Practise with a doll or a friend's baby; YouTube helps.\n"
              "3. **Plan the practical side**: paternity leave, the hospital bag, the car seat fitted properly, a cot or Moses basket, and a few weeks of easy meals in the freezer.\n"
              "4. **Talk with your partner** about how you'll share night feeds, chores and visitors in the first weeks.\n5. **Line up support**: family, friends, and other new dads to talk to.\n"
              "6. **Look after yourself**: sleep while you can, and know that feeling overwhelmed at times is normal for dads too; it's worth talking about.\n\n"
              "The most important thing is just showing up: being there, holding the baby, and learning together."),
    ),
    dict(
        name='care_home',
        stmt=r"\b(?:moving|going|move|go|moved|put) (?:in ?to|into) (?:a |the )?(?:care home|nursing home|residential home|assisted living|retirement home)\b",
        react=("That's a big and emotional change for everyone. How is she feeling about it, and how are you?"),
        causes=[(r"doesn'?t want|won'?t go|refuses|upset|angry|scared|not happy|against it",
                 "That reluctance is very common: it's a huge loss of independence and familiar surroundings. Her feelings deserve to be heard, even if the move is the right decision.")],
        serious=None,
        help=("Ways to make the move easier for her:\n\n1. **Acknowledge her feelings** honestly: \"I know you don't want this, and I understand.\" Don't try to argue her out of them.\n"
              "2. **Involve her in choices**: which room, what to bring, how it's arranged, so she keeps some control.\n"
              "3. **Make the room hers**: her own chair, bedding, photos, favourite ornaments and music.\n4. **Visit together beforehand** if you can, and share her routines, likes and history with the staff.\n"
              "5. **Visit often in the first weeks**: short, frequent visits, and calls in between. Settling in usually takes one to three months.\n"
              "6. **Look after yourself**: guilt and grief are very common for families, even when it's the right decision."),
    ),
    dict(
        name='student_cooking',
        stmt=r"\b(?:worried|nervous|scared|anxious) about cooking (?:for myself|on my own)\b|\bcan'?t cook\b|\bcook(?:ing)? for myself\b|\beasy (?:student|cheap|quick) meals\b",
        react=("That's a really common worry, and the good news is a handful of easy, cheap meals is all you need to start. Do you cook at all at the moment?"),
        causes=[],
        serious=None,
        help=("Easy meals to start with (each 15 to 30 minutes, cheap, and most freeze well):\n\n1. **Pasta with tomato sauce**: tinned tomatoes, garlic, onion; add tuna, sausage or veg.\n"
              "2. **Stir-fry with rice or noodles**: chicken, tofu or egg, frozen veg, soy sauce.\n3. **Chilli or bolognese** in a big batch: mince or lentils, tinned tomatoes, kidney beans; freeze portions.\n"
              "4. **Omelette or scrambled eggs** with toast and whatever veg you have.\n5. **Curry with a jar or paste**, chickpeas or chicken, and rice.\n6. **Jacket potatoes** with beans, cheese or tuna mayo.\n"
              "7. **Tray bake**: sausages or chicken thighs with chopped potatoes and veg, all in one tin in the oven.\n\n"
              "Kit you need: one big pan, one saucepan, a baking tray, a sharp knife, a chopping board and some plastic tubs for leftovers. Batch-cooking on a Sunday saves time and money all week."),
    ),
    dict(
        name='child_left_out',
        stmt=r"\b(?:son|daughter|kid|child|boy|girl)(?:'s| is)? being (?:left out|excluded|ignored|bullied|picked on)\b(?! online| on (?:social media|instagram|snapchat|tiktok|whatsapp)| by text| over text)",
        react=("That's so hard to see. Being left out is one of the most painful parts of school. How long has it been going on, and does she have anyone she gets on with?"),
        causes=[],
        serious=("Talk to the school straight away if it involves physical bullying, threats, online abuse, or she's scared to go in, isn't sleeping or eating, or seems very low."),
        help=("Yes, talking to the teacher is usually a good idea:\n\n1. **Ask for a short, calm meeting**, framed as working together: \"I wanted to let you know what she's been telling me, and see what you notice.\"\n"
              "2. **Share specifics**: when it happens (break, lunch, group work), names if she's mentioned them, and how it's affecting her.\n"
              "3. **Ask what they can do**: buddy systems, seating, structured lunch clubs, or quietly encouraging inclusion.\n4. **Agree to follow up** in two or three weeks.\n\n"
              "At home, keep listening without rushing to fix it, help her build one or two friendships outside the group (a club, inviting a classmate round), and remind her it says nothing about her worth."),
    ),
    dict(
        name='houseplants_dying',
        stmt=r"\b(?:house ?plants?|indoor plants?|my plants?) (?:keep|keeps|always|are|is) (?:dying|die|wilting|struggling)\b|\bkill (?:every|all my|my) (?:house ?)?plants?\b",
        react=("Very common, and it's usually fixable. The number one killer of houseplants is too much water, then too little light. How often do you water them, and how much light do they get?"),
        causes=[(r"every day|daily|twice a day|every morning|every evening|a lot",
                 "That's very likely the problem: watering every day drowns most houseplants. The roots sit in wet soil, can't breathe, and rot, and the plant wilts and yellows as if it were thirsty, so people water even more.")],
        serious=None,
        help=("What to do instead:\n\n1. **Water only when the top 2 to 3 cm of soil is dry**: push a finger in. For most plants that's about once a week in summer and every two or three weeks in winter.\n"
              "2. **Water thoroughly, then let it drain**: pots must have drainage holes, and don't leave them standing in water.\n3. **Check the light**: most houseplants want bright light but not hot direct sun; dark corners slowly starve them.\n"
              "4. **Rescue the soggy ones**: let them dry out; if the roots are brown and mushy, trim them and repot in fresh, dry-ish compost.\n"
              "5. **Start with tough plants**: snake plant, pothos, ZZ plant, spider plant and peace lily forgive mistakes."),
    ),
    dict(
        name='firing',
        stmt=r"\b(?:fire|firing|let (?:someone|him|her|them) go|dismiss|make (?:someone|him|her) redundant|lay off) (?:someone|an employee|a member of (?:my )?staff|him|her|them|a colleague)?\b.{0,30}\b(?:first time|never done|have to|need to)\b|\bhave to (?:fire|let go|dismiss) (?:someone|him|her|an employee)\b",
        react=("That's one of the hardest parts of managing, and it's good that you want to do it well. Has the problem been raised with them before, and have you checked the process with HR?"),
        causes=[(r"\blate\b|lateness|timekeeping|absence|missed|performance|warnings?",
                 "For lateness, a fair process usually means the issue was raised clearly before, with warnings and a chance to improve, all documented. Check with HR that this has happened before the final meeting.")],
        serious=None,
        help=("How to do it kindly and properly:\n\n1. **Check the process with HR first**: previous warnings, documentation, notice and pay, so it's fair and legally sound.\n"
              "2. **Do it privately, early in the day and early in the week**, not on a Friday afternoon, and have HR or another manager present.\n"
              "3. **Be clear and brief in the first minute**: \"I'm sorry, but we've decided to end your employment, because of the ongoing lateness we've discussed.\" Don't soften it until the message is lost.\n"
              "4. **Don't argue the case again**: listen, acknowledge their feelings, and stay calm and respectful.\n5. **Explain what happens next**: final pay, notice, returning equipment, references, and any support.\n"
              "6. **Protect their dignity**: let them leave without an audience, and keep the details confidential with the team."),
    ),
    dict(
        name='fear_flying',
        stmt=r"\b(?:anxious|scared|afraid|terrified|nervous|panic\w*) (?:about|of|before) (?:flying|planes?|my flight|the flight|airplanes?|aeroplanes?)\b|\bfear of flying\b|\bhate flying\b",
        react=("Flight anxiety is really common, even among frequent flyers, and there's a lot that helps. Is it mostly turbulence, take-off, feeling trapped, or the fear of something going wrong?"),
        causes=[(r"next week|tomorrow|soon|in a few days|this weekend",
                 "That gives you time to prepare. Knowing what to expect and having a plan for the anxious moments makes a big difference.")],
        serious=("If the fear is severe or stops you flying altogether, a doctor can help, and fear-of-flying courses (many run by airlines) have very high success rates."),
        help=("What helps with fear of flying:\n\n1. **Know the facts**: commercial flying is one of the safest ways to travel, and turbulence is uncomfortable but almost never dangerous: planes are built to handle far more.\n"
              "2. **Learn what's normal**: engine noise changes, bumps, the 'clunk' of landing gear. Knowing these in advance stops them feeling like warnings.\n"
              "3. **Slow breathing**: breathe in for 4, out for 6 to 8, for a few minutes. It calms the body quickly.\n4. **Choose a seat over the wing** (the smoothest) and near the front if you can.\n"
              "5. **Plan distractions**: downloaded films, music, a podcast or a puzzle book.\n6. **Tell the cabin crew** you're nervous: they're very good with anxious flyers.\n"
              "7. **Avoid too much caffeine or alcohol**, which make anxiety worse.\n\nFree fear-of-flying apps and airline courses are worth a look before your trip."),
    ),
    dict(
        name='cafetiere',
        stmt=r"\b(?:cafeti[eè]re|french press|plunger pot|press pot)\b",
        react=("A cafetiere makes great coffee. The keys are a coarse grind, water just off the boil, and four minutes. Here's the method:"),
        causes=[],
        serious=None,
        help=("How to make cafetiere coffee:\n\n1. **Coarse ground coffee**, like breadcrumbs (fine coffee makes it muddy and bitter): about 1 rounded tablespoon (7 g) per 125 ml of water, so roughly 30 g for a 500 ml pot.\n"
              "2. **Warm the pot** with hot water, then tip it out.\n3. **Water just off the boil** (leave the kettle 30 seconds, about 93 to 96 C): pour a little to wet the grounds, wait 30 seconds, then add the rest.\n"
              "4. **Stir gently, lid on, wait 4 minutes.**\n5. **Press slowly** and steadily.\n6. **Pour it all straight away**, or into a jug: left on the grounds it keeps brewing and goes bitter.\n\n"
              "Too bitter: grind coarser or brew a little shorter. Too weak or sour: more coffee, or a bit longer."),
    ),
    dict(
        name='teen_tattoo',
        stmt=r"\b(?:son|daughter|teen|teenager|kid|child)(?: is| keeps)? (?:wants|wanting|asking for|desperate for|begging for) (?:a |to get a )?(?:tattoo|piercing|nose piercing|tattoos)\b",
        react=("A very common teenage request! How old is she, and does she have a particular design in mind?"),
        causes=[(r"\b(?:1[3-7]|thirteen|fourteen|fifteen|sixteen|seventeen)\b",
                 "At that age, the law usually decides part of it: in the UK it's illegal to tattoo anyone under 18, even with parental consent, and in many US states and other countries it's 18 too, or needs parental consent. Reputable studios check ID.")],
        serious=None,
        help=("What you could say:\n\n1. **Take her seriously**: \"I can see it matters to you. Tell me about it: what would you get, and why?\" Curiosity keeps the conversation open.\n"
              "2. **Be honest about the law and your view**: where you live it may not be legal until 18, and reputable studios won't do it; ones that would are a safety risk.\n"
              "3. **Talk about permanence**, without mocking: tastes change a lot between 16 and 25, and removal is expensive and painful.\n"
              "4. **Offer a path**: \"If you still want it at 18, let's find a good artist together.\" Meanwhile, temporary tattoos or henna let her try the idea.\n"
              "5. **Keep it calm**: a flat no often makes it more appealing; a 'not yet, and here's why' tends to land better."),
    ),
    dict(
        name='lost_passport',
        stmt=r"\b(?:lost|can'?t find|stolen|misplaced) (?:my |our |his |her )?passports?\b|\bpassports? (?:was |has been |got )?(?:lost|stolen)\b",
        react=("Stressful, but very fixable. First: are you at home, or abroad right now? And when are you next travelling?"),
        causes=[(r"\b(?:three|two|four|3|2|4|few|couple of) weeks|next month|soon|in \d+ days",
                 "That's tight but usually doable: most passport offices have a fast-track or urgent service for travel within a few weeks. The key is to report it lost and apply straight away.")],
        serious=None,
        help=("What to do now:\n\n1. **Report it lost or stolen straight away** through your government's passport website: this cancels it, so nobody else can use it, and it's required before you apply. If stolen, report it to the police too.\n"
              "2. **Apply for a replacement immediately**, using the **urgent or fast-track service** if you travel within a few weeks: in many countries, including the UK, there are one-week or one-day appointment services for an extra fee.\n"
              "3. **Have ready**: new passport photos, proof of identity, and your travel booking to show urgency.\n4. **If you're abroad**, contact your country's embassy or consulate for an emergency travel document.\n"
              "5. **Tell your airline or travel company** if dates might be affected, and check your travel insurance.\n\nIf it turns up after you've reported it, it can't be used: keep it, but you'll still need the new one."),
    ),
    dict(
        name='stiff_neck',
        stmt=r"\b(?:wake|waking|woke) up with a (?:stiff|sore|painful) neck\b|\bstiff neck\b|\bcrick in my neck\b",
        react=("Waking with a stiff neck is very common, and the usual suspects are your pillow and sleeping position. How many pillows do you use, and do you sleep on your front, side or back?"),
        causes=[(r"two pillows|2 pillows|three pillows|lots of pillows|stacked|high pillow|thick pillow",
                 "Yes, that could well be it: two pillows often push your head too far forward or to the side, so the neck spends hours bent. Your head should stay in line with your spine: "
                 "one supportive pillow is usually better. Side sleepers need one that fills the gap between ear and shoulder; back sleepers a lower one that supports the curve of the neck."),
                (r"front|stomach|tummy",
                 "Sleeping on your front is a common cause: your head is twisted to one side for hours. Try training yourself onto your side with a pillow behind your back.")],
        serious=("See a doctor if it comes with fever and headache, numbness or weakness in the arms, it followed an injury, or it doesn't improve within a couple of weeks."),
        help=("Gentle stretches and heat help in the meantime: chin tucks, slow side tilts and turns, a warm shower or heat pack, and keep moving rather than holding it still."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 17
PROBLEMS += [
    dict(
        name='mattress',
        stmt=r"\b(?:buy|buying|get|getting|need|choose|choosing|new) (?:a )?(?:new )?mattress\b|\bfirm or soft mattress\b",
        react=("A good mattress makes a big difference. Do you sleep on your back, side or front, and do you have any aches or a budget in mind?"),
        causes=[(r"back pain|bad back|backache|sore back|neck pain|hips?",
                 "With back pain, the research points to **medium-firm** as the best bet for most people: supportive enough to keep your spine straight, soft enough to ease pressure on hips and shoulders. "
                 "Very hard mattresses aren't better for backs, despite the old advice.")],
        serious=None,
        help=("Firm or soft mostly depends on how you sleep:\n\n- **Side sleepers**: medium to medium-soft, so shoulders and hips can sink in a little.\n- **Back sleepers**: medium-firm.\n"
              "- **Front sleepers**: firmer, so your hips don't sink and arch your back.\n- **Heavier people**: firmer and thicker; lighter people often prefer softer.\n- **With back pain**: medium-firm is the usual recommendation.\n\n"
              "Tips: try before you buy, or choose a brand with a 100-night trial (most online ones offer it); give any new mattress two or three weeks to adjust; and check the return conditions."),
    ),
    dict(
        name='propose',
        stmt=r"\b(?:planning|going|want|want(?:ing)?|thinking about|about) (?:to )?propos(?:e|ing)\b|\bpop the question\b",
        react=("How exciting! Do you have an idea of the setting yet: something big and planned, or quiet and private? And have you thought about a ring?"),
        causes=[(r"together (?:for )?(?:\w+ )?(?:years?|months?)|(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten) years",
                 "After that long together, you'll know a lot about what she'd love, which is the best guide: think about whether she'd enjoy something public or private, and places that mean something to you both.")],
        serious=None,
        help=("Where to start with a proposal:\n\n1. **Think about what she'd love**: private or public, simple or grand, at home, in nature, or somewhere meaningful to you both.\n"
              "2. **The ring**: borrow one of her rings to get the size (or ask a close friend), notice whether she wears gold, silver or rose gold, and set a budget you're comfortable with. "
              "Some people propose with a placeholder ring and choose the real one together.\n3. **Consider asking for blessing** from her family if that matters to her or her culture.\n"
              "4. **Plan the moment and the after**: what you'll say (a few heartfelt sentences is enough), a backup plan for weather, and maybe a dinner or friends waiting afterwards.\n"
              "5. **Keep it secret** from people who might let it slip; a photographer hidden nearby is a lovely extra if she'd enjoy that."),
    ),
    dict(
        name='small_business',
        # the speaker's own business ("My son wants to drop out to start a business" is about him)
        stmt=r"^(?!.*\b(?:son|daughter|friend|husband|wife|partner|brother|sister|dad|mum|mom|boyfriend|girlfriend|he|she|they)\b).*\b(?:start|starting|open|opening|launch|launching|set up|setting up|run|running) (?:a |my own |our own |an )?(?:small |online |side |little )?(?:business|shop|etsy shop|company|side hustle)\b",
        react=("Exciting! What will you be selling or offering, and is it a side project to start with or full time?"),
        causes=[(r"\b(?:handmade|crafts?|candles|jewellery|jewelry|cakes|baking|art|prints|soaps?|knitted)\b",
                 "Handmade products are a great small business to start: low start-up costs, and you can test demand at markets and online before scaling up.")],
        serious=None,
        help=("How to prepare:\n\n1. **Test demand first**: make a small batch and sell to friends, at a local market or online, and listen to feedback.\n"
              "2. **Work out your prices properly**: materials, packaging, your time, platform fees and postage, plus a profit. Underpricing is the most common mistake.\n"
              "3. **Check the rules**: register as self-employed or a business, keep records for tax, and check product safety rules (candles, cosmetics and food all have labelling and safety requirements) and insurance.\n"
              "4. **Choose where to sell**: Etsy, your own simple website, Instagram, local markets and shops.\n5. **Build a simple brand**: a name, good photos and a consistent look.\n"
              "6. **Keep it small at first**: start alongside your job, reinvest the early profits, and grow as orders come in."),
    ),
    dict(
        name='nail_biting',
        stmt=r"\b(?:stop|quit|give up|keep|can'?t stop) (?:biting|picking|chewing) (?:my )?(?:nails|fingernails|skin|cuticles|lips)\b|\bnail.biting\b|\bbite my nails\b",
        react=("Very common, and very breakable with the right approach. Do you notice it mostly at particular times: stress, boredom, screens, concentrating?"),
        causes=[(r"stress|stressed|anxious|nervous|bored|concentrat|tv|reading|driving",
                 "That's typical: nail biting is usually an automatic response to stress or boredom. The fix is to make it harder to do on autopilot and give your hands something else to do in those moments.")],
        serious=None,
        help=("What works for nail biting:\n\n1. **Bitter nail polish**: the taste interrupts the automatic habit.\n2. **Keep nails short and filed**, so there's nothing to bite; a manicure or nail treatment can help too.\n"
              "3. **Notice your triggers** and plan a replacement: a stress ball, fidget toy, chewing gum, or holding something in stressful moments.\n"
              "4. **Cover up**: plasters on the fingers you bite most, or gloves while watching TV.\n5. **Try one finger at a time**: stop on one nail, then add more.\n"
              "6. **Tackle the stress itself**: breathing, exercise, breaks.\n\nIf you slip, don't beat yourself up; it usually takes a few weeks to break."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 19
PROBLEMS += [
    dict(
        name='retirement',
        stmt=r"\b(?:sav(?:e|ing)|start saving|put(?:ting)? (?:money )?away|invest(?:ing)?) (?:for|towards) (?:my |our )?(?:retirement|pension|old age)\b|\bpension\b.{0,20}\b(?:start|nothing|behind|haven'?t)\b",
        react=("Good move, and starting now matters more than anything else: time does a lot of the work through compounding. Do you have a workplace pension, and does your employer add to it?"),
        causes=[(r"\b(?:3\d|4\d|5\d)\b.{0,30}\b(?:haven'?t|nothing|not saved|no savings|zero)\b|haven'?t saved|nothing saved",
                 "Starting at that age with nothing saved is very common, and you still have decades for it to grow. The key is to start now, put in a meaningful percentage, and increase it over time.")],
        serious=None,
        help=("How much to put away (a rough guide; a financial adviser can tailor it):\n\n1. **A common rule of thumb**: start with about **half your age as a percentage of salary**, counting what your employer adds. Starting at 35, that's around **15 to 18 percent** in total.\n"
              "2. **Always take the full employer match**: if your employer matches contributions, contribute at least enough to get all of it; it's free money.\n"
              "3. **Use tax-advantaged accounts first**: workplace pensions and personal pensions or retirement accounts usually get tax relief.\n"
              "4. **Keep it simple**: low-cost, diversified index funds are the usual default for long-term savings.\n5. **Increase it when you get a raise**, by 1 to 2 percent each year, so you barely notice.\n"
              "6. **Keep an emergency fund** (three to six months of costs) separately, so you don't need to dip into retirement money.\n\nIf 15 percent isn't possible yet, start with what you can and build up: starting matters more than the exact number."),
    ),
    dict(
        name='buy_house',
        stmt=r"\b(?:buying|buy|purchasing|about to buy|looking to buy) (?:our |my |a )?(?:first )?(?:house|home|flat|apartment|property)\b",
        react=("Exciting, and a big step! How far along are you: still looking, or have you found one and made an offer?"),
        causes=[(r"found one|made an offer|offer (?:was )?accepted|we like|viewing",
                 "Now's the time for careful checks before you commit: a few hundred spent on the right checks can save tens of thousands.")],
        serious=None,
        help=("What to check before buying:\n\n1. **A proper survey**: a full building survey for older or unusual houses, or at least a homebuyer report: it finds damp, roof, structural and wiring problems.\n"
              "2. **Your solicitor's or conveyancer's searches**: boundaries, planning permission for any extensions, flood risk, local development plans, and leasehold terms if it's a flat (ground rent, service charges, years left on the lease).\n"
              "3. **Visit more than once**, at different times: evening and weekend noise, parking, mobile signal, and the neighbours.\n4. **Ask the sellers**: why they're moving, what's included, the age of the boiler and roof, and recent bills.\n"
              "5. **Check costs beyond the price**: stamp duty or transfer taxes, fees, insurance, council tax, and any repairs the survey finds (you can renegotiate the price).\n6. **Get your mortgage offer confirmed** before exchanging contracts."),
    ),
    dict(
        name='cv',
        stmt=r"\b(?:write|writing|update|updating|redo|rewrite|improve) (?:my |a )?(?:cv|résumé|resume|curriculum vitae)\b",
        react=("Happy to help. What kind of job are you applying for, and when did you last update it?"),
        causes=[(r"(?:ten|10|five|5|several|many|\d+) years|years ago|long time|out of date|old",
                 "After that long, it's worth rebuilding rather than patching: modern CVs are shorter, results-focused, and tailored to each job, and older roles can be summarised in a line or two.")],
        serious=None,
        help=("What to include on a CV:\n\n1. **Contact details**: name, phone, email, town, and a LinkedIn link (no photo, date of birth or marital status in the UK and US).\n"
              "2. **A short profile** (three or four lines): who you are, your key skills, and what you're looking for.\n"
              "3. **Work experience**, most recent first: job title, employer, dates, and three to five bullet points each, focused on **results** with numbers where you can (\"cut processing time by 20 percent\").\n"
              "4. **Skills**: the ones the job advert asks for, including software and languages.\n5. **Education and qualifications**: the highest first; older details can be brief.\n"
              "6. **Optional**: volunteering, certifications, or interests if they're relevant.\n\nKeep it to two pages, tailor it to each job using words from the advert, and summarise roles from more than ten to fifteen years ago in a line each."),
    ),
    dict(
        name='flexible_working',
        stmt=r"\b(?:ask(?:ing)? for|request(?:ing)?|want|apply(?:ing)? for) (?:flexible|part-?time|hybrid|remote|compressed) (?:working|work|hours|days)\b|\bwork from home (?:more|some days)\b",
        react=("That's a very reasonable thing to ask for, and many employers say yes. What kind of arrangement would suit you best: different hours, fewer days, working from home, or compressed hours?"),
        causes=[(r"kids|children|childcare|school run|caring|carer|baby",
                 "Childcare is one of the most common reasons, and in many countries (including the UK, from day one of employment) you have a legal right to request flexible working and get a reasoned reply.")],
        serious=None,
        help=("How to ask:\n\n1. **Be specific about what you want**: for example, \"8am to 4pm, and working from home on Wednesdays\".\n"
              "2. **Lead with the business case**: how the work will still get done, how you'll stay reachable, and how it could even help (focus time, coverage).\n"
              "3. **Anticipate concerns**: meetings, handovers, team cover, and suggest solutions.\n4. **Offer a trial period**, such as three months with a review: it makes yes much easier.\n"
              "5. **Make a formal written request** if your country has a legal process (in the UK, a statutory flexible working request), and keep a copy.\n\n"
              "Have a quick informal chat with your manager first, then follow up in writing."),
    ),
    dict(
        name='child_school_struggle',
        stmt=r"\b(?:son|daughter|kid|child|boy|girl)(?:'s| is)? (?:struggl\w+|having trouble|finding it hard|falling behind|behind|bad at|not good at) (?:with |in |at )?(?:maths|math|reading|spelling|writing|english|science|homework|school)\b",
        react=("That's worrying for a parent, and also very common. Do you know what part he finds hardest, and what the teacher has said?"),
        causes=[(r"\b(?:[5-9]|1[0-6]|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b",
                 "At that age, gaps often come from one earlier topic that never quite clicked (in maths, often fractions, times tables or place value), and everything built on it then feels hard. Finding and fixing that gap usually helps a lot.")],
        serious=None,
        help=("How to help:\n\n1. **Talk to the teacher**: ask exactly where the gaps are and how you can support it at home.\n2. **Short, regular practice**: 10 to 15 minutes most days beats a long weekend session.\n"
              "3. **Go back to the basics he's missing** without making it feel babyish: times tables, fractions or number sense often unlock a lot.\n"
              "4. **Use free tools**: BBC Bitesize, Khan Academy and maths games or apps make practice less of a battle.\n5. **Watch your own language**: avoid \"I was rubbish at maths too\"; praise effort and strategy, not being clever.\n"
              "6. **Consider a tutor** for a few weeks if the gap is big, or ask the school about extra help.\n\nIf he struggles in several subjects or with reading too, ask the school whether an assessment for something like dyscalculia or dyslexia might help."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 20
PROBLEMS += [
    dict(
        name='mot_fail',
        stmt=r"\b(?:car|van) (?:failed|has failed|didn'?t pass) (?:its |the |it'?s )?(?:mot|inspection|safety check|roadworthy|service)\b|\bfailed (?:its |the )?mot\b",
        react=("Annoying, but very common: lots of cars fail on wear-and-tear items that are routine to fix. What did it fail on?"),
        causes=[(r"brake discs?|brake pads?|brakes|tyres?|tires?|bulbs?|wipers?|suspension|exhaust",
                 "That's a routine repair. Brake discs and pads are wear items that every car needs eventually; replacing a pair usually costs a few hundred at an independent garage, less if just pads.")],
        serious=("Don't drive it on the road with brake faults marked dangerous: in the UK a 'dangerous' fail means it can't be driven until fixed, and a 'major' fail needs fixing before it can pass. Get quotes from two or three garages."),
        help=("It's usually worth fixing if the repair is a small fraction of the car's value and the rest of it is sound. Brake discs and pads are routine: worth doing on almost any car you plan to keep for another year or more. "
              "It's worth thinking twice if the repair costs more than about half the car's value, or the MOT also listed serious rust, gearbox or engine problems. "
              "Get two or three quotes (independent garages are often cheaper than dealers), and ask for the advisories too: those are the next things likely to need work."),
    ),
    dict(
        name='public_speaking',
        stmt=r"\b(?:better at|good at|improve (?:my )?|nervous about|scared of|fear of|hate) public speaking\b|\b(?:freeze|blank|panic) (?:up )?when (?:i(?:'m| am)? )?(?:speak|talking|presenting|everyone looks)\b",
        react=("That's one of the most common fears there is, and it's very trainable. Is it presentations at work, speeches, or speaking up in meetings?"),
        causes=[(r"freez|blank|mind goes|panic|everyone looks|all eyes",
                 "Freezing is your body's stress response, and it eases with exposure and a few techniques: knowing your opening by heart, notes you can glance at, and slow breathing before you start.")],
        serious=None,
        help=("Exercises that work:\n\n1. **Practise out loud**, standing up, three or four times, and record yourself on your phone once.\n2. **Memorise just the first 30 seconds**: once you're past the opening, nerves drop.\n"
              "3. **Slow breathing before you start**: in for 4, out for 6, for a minute.\n4. **Look at friendly faces**, one at a time, rather than the whole room.\n"
              "5. **Pause on purpose**: if you freeze, a pause looks thoughtful, not lost. Glance at your notes and carry on.\n6. **Build up gradually**: speak up once in every meeting, then a short update, then a longer talk.\n"
              "7. **Join a group like Toastmasters**: regular, friendly practice is the fastest way to get comfortable."),
    ),
    dict(
        name='elderly_falls',
        stmt=r"\b(?:my )?(?:elderly |old |)(?:dad|father|mum|mom|mother|grandma|grandad|grandpa|grandmother|grandfather|nan|parents?)(?: keeps?| has been| is| has)? (?:falling|fallen|had a fall|had falls|falls over|keeps falling|unsteady)\b",
        react=("That's worrying, and it's good to act on it: repeated falls are a sign something needs looking at. Has he hurt himself, and has he seen his doctor about them?"),
        causes=[(r"lives alone|on his own|on her own|by himself|by herself|alone",
                 "Living alone makes a plan more important: falls are much more dangerous if no one knows. A personal alarm and a few changes at home make a big difference.")],
        serious=("If he hits his head, can't get up, is in pain, seems confused, or is on blood thinners, get medical help the same day. Repeated falls should always be checked by a doctor: medicines, blood pressure, eyesight, heart rhythm and muscle weakness are common causes."),
        help=("What helps keep him safe:\n\n1. **A doctor's falls check**: a review of medicines (some cause dizziness), blood pressure, eyesight and balance. Many areas have a free falls clinic.\n"
              "2. **A personal alarm** (pendant or watch with fall detection) that calls for help, or a smart speaker he can call out to.\n"
              "3. **Make the home safer**: remove loose rugs and clutter, good lighting (night lights on the way to the bathroom), grab rails by the toilet and bath, and a second stair rail.\n"
              "4. **Strength and balance exercises**: falls-prevention classes or a physio can cut falls significantly.\n5. **Good footwear**: well-fitting shoes or slippers with grip, not loose slippers.\n"
              "6. **A daily check-in routine**: a call each morning, or a key safe so help can get in.\n\nIn the UK, an occupational therapist from social services can assess the home for free."),
    ),
    dict(
        name='budget_wedding',
        stmt=r"\bwedding (?:on a|with a) (?:tight |small |low |limited )?budget\b|\b(?:cheap|budget|affordable|low.cost) wedding\b|\bplanning (?:our|my|a) wedding\b",
        react=("Exciting! A budget wedding can be every bit as lovely. Roughly how many guests, and what matters most to you both: the venue, the food, the photos, the party?"),
        causes=[(r"\b\d{2,3} guests|\bguests\b",
                 "The guest count is the biggest lever on cost: almost everything scales with it, from food and drink to venue size and invitations.")],
        serious=None,
        help=("Where to save money:\n\n1. **Day and season**: a weekday or Sunday, or outside summer, can cut venue costs a lot.\n2. **The guest list**: each person cut saves food, drink and space.\n"
              "3. **Venue**: village halls, a family garden, a restaurant's private room, or a venue that includes catering and furniture.\n"
              "4. **Food**: a buffet, food trucks, a hog roast or afternoon tea instead of a sit-down meal; and limit the free bar to a welcome drink and a toast.\n"
              "5. **Ceremony**: a short registry office ceremony is far cheaper than a separate ceremony venue.\n6. **Dress and suit**: pre-loved, sample sales or high-street.\n"
              "7. **Flowers**: seasonal, supermarket or wholesale flowers arranged by friends; reuse ceremony flowers at the reception.\n8. **Photos**: a newer photographer building a portfolio, or coverage only for the key hours.\n\n"
              "Decide your top two priorities and spend there; trim everything else."),
    ),
    dict(
        name='period_pain',
        stmt=r"\b(?:bad|really bad|terrible|severe|awful|heavy|painful) (?:period pain|periods|cramps|menstrual pain)\b|\bperiod pain\b",
        react=("Sorry, that's miserable. Painful periods are common, but pain bad enough that painkillers barely help isn't something you just have to put up with. How long has it been like this?"),
        causes=[(r"painkillers? (?:barely|don'?t|doesn'?t|hardly|not)|nothing helps|miss(?:ing)? work|off work|can'?t get out of bed|vomit",
                 "That's worth seeing a doctor about. When normal painkillers don't touch it, there are better treatments available, and it's important to check for conditions like endometriosis or fibroids, which are common and treatable.")],
        serious=("Yes, see a doctor if painkillers don't help, the pain stops you working or doing normal things, your periods are very heavy, or the pain has changed or got worse. "
                 "Get urgent help for sudden severe pain, fever, or pain with a possible pregnancy. Treatments include anti-inflammatory painkillers taken correctly, hormonal options, and investigating causes like endometriosis."),
        help=("Things that often help: ibuprofen or naproxen taken at the first sign of pain and regularly through the worst days (if suitable for you), a heat pad on the tummy or back, gentle exercise, and rest. "
              "If they barely help, see a doctor: there are stronger and hormonal treatments, and it's worth checking for an underlying cause."),
    ),
    dict(
        name='dog_barking',
        stmt=r"\b(?:dog|puppy)(?: keeps| always| constantly)? barks? (?:at|every time|whenever|when|all|non.?stop|constantly)\b|\bbarking (?:dog|problem)\b",
        react=("Very common, especially in alert breeds. Barking at passers-by is usually guarding or excitement, and it can be reduced. Does he bark from a window or at the door?"),
        causes=[(r"terrier|collie|chihuahua|beagle|husky|spitz|schnauzer|dachshund|pomeranian",
                 "Terriers were bred to be alert and vocal, so this is very natural for him. The aim is to reduce it, not to stop all barking, and to give him less to watch and more to do.")],
        serious=None,
        help=("How to reduce barking at passers-by:\n\n1. **Block the view**: frosted window film on the lower part of the window, or move the sofa so he can't keep watch.\n"
              "2. **Teach a 'quiet' cue**: when he barks, wait for a pause, say 'quiet', and reward the silence immediately; repeat many times.\n3. **Don't shout**: it sounds like you're joining in.\n"
              "4. **Turn passers-by into a cue for treats**: as soon as he notices someone, before barking, give a treat, so people walking past start to mean good things.\n"
              "5. **More exercise and brain games**: a tired, busy terrier barks less. Sniffy walks, puzzle feeders and short training sessions help a lot.\n6. **White noise or radio** to mask outside sounds when you're out."),
    ),
    dict(
        name='declutter',
        stmt=r"\bdeclutter(?:ing)?\b|\b(?:too much|so much) (?:stuff|clutter)\b|\b(?:clear|sort) out (?:my |the |our )?(?:house|home|flat|wardrobe|loft|garage|spare room)\b",
        react=("Great project: a clearer home really does feel lighter. Is it the whole house, or one area that's driving you mad?"),
        causes=[(r"hard to (?:throw|let go|get rid)|sentimental|might need it|attached|can'?t let go|guilt",
                 "That's the most common block. It helps to remember that keeping something you never use doesn't honour it or the person who gave it; passing it on to someone who will use it often feels better than you expect.")],
        serious=None,
        help=("Where to start:\n\n1. **Start small and easy**: one drawer, one shelf, or the bathroom cabinet, not the sentimental boxes. Quick wins build momentum.\n"
              "2. **Use four boxes**: keep, donate, sell, rubbish, and decide each item once.\n3. **Ask simple questions**: have I used it in the last year? Would I buy it again today? Do I have another that does the same job?\n"
              "4. **Set a timer** for 15 to 20 minutes a day rather than a huge weekend.\n5. **Get it out of the house the same day**: donate bags straight to the car.\n"
              "6. **For sentimental things**: keep the best few, photograph the rest, and give yourself permission to go slowly.\n\nLeave the hardest category (photos, letters, children's things) until last."),
    ),
    dict(
        name='teen_homework',
        stmt=r"\b(?:teen|teenager|son|daughter|kid|child)(?:'s| is)? (?:won'?t|doesn'?t|refuses to|never) (?:do|does) (?:any |his |her |their )?(?:homework|schoolwork|revision|studying)\b",
        react=("A very common battle at that age. Is it all subjects, or mostly one, and is he behind at school, or just leaving it all to the last minute?"),
        causes=[(r"games?|gaming|xbox|playstation|phone|tiktok|youtube|screens?",
                 "Gaming pulls hard at that age: it's designed to be more rewarding than homework. The answer is usually structure and order (homework first, then games), agreed calmly, rather than a ban.")],
        serious=("If he's suddenly stopped caring about everything, seems low, is withdrawing from friends, or something has happened at school (like bullying), talk to him and to the school: it may be more than homework."),
        help=("What usually helps:\n\n1. **Agree a routine together**: a set homework time, homework before games, and a place without the console or phone.\n"
              "2. **Use the game time as the reward**, not the battleground: done homework unlocks gaming, with clear times.\n3. **Break it down**: 25 minutes on, 5 off; starting is the hardest part.\n"
              "4. **Talk to the school**: teachers can tell you what's missing and sometimes offer homework clubs, which take the battle out of home.\n"
              "5. **Show interest in what he's learning**, and praise effort, not just results.\n6. **Stay calm and consistent**: shouting tends to make it a power struggle.\n\nAt 14, giving him some say in the plan makes him much more likely to stick to it."),
    ),
    dict(
        name='work_motivation',
        stmt=r"\b(?:unmotivated|demotivated|no motivation|lost (?:my )?motivation|bored|uninspired|stuck in a rut|going through the motions|lost (?:my )?spark) (?:at|in|with) (?:work|my job)\b|\b(?:feeling|felt|been feeling) (?:really |so |)(?:unmotivated|demotivated) at work\b",
        react=("That's really common, especially a few years into a role. Is it the work itself that's become boring, the people or the place, or more that you feel tired generally?"),
        causes=[(r"(?:five|four|six|seven|eight|ten|\d+) years|same (?:job|role)|long time",
                 "After a few years in one role, the learning curve flattens, and motivation usually drops with it. New challenge, not more willpower, is what tends to bring the spark back.")],
        serious=("If it's spreading to everything (no enjoyment outside work either, poor sleep, feeling low or empty for weeks), it may be burnout or low mood, and it's worth talking to your doctor."),
        help=("Ways to get your spark back:\n\n1. **Find something new to learn**: a new project, skill, responsibility or training course in your current role.\n"
              "2. **Talk to your manager** about development: a stretch project, a change of focus, mentoring someone, or a path to promotion.\n"
              "3. **Notice what still energises you** at work, even small parts, and ask for more of that.\n4. **Fix the basics**: proper breaks, holidays actually taken, and a cut-off time in the evening.\n"
              "5. **Set a small goal** each week you can finish and feel good about.\n6. **Explore outside**: a side project or course can show whether you need a change of role or company.\n\n"
              "If none of that helps after a few months, it may be time to look at a new job, which is a normal thing to do after five years."),
    ),
    dict(
        name='toddler_holiday',
        stmt=r"\b(?:holiday|vacation|trip|travel\w*|go away) with (?:a |our |my )?(?:toddler|baby|little one|one.year.old|two.year.old|young kids|small children)\b",
        react=("Lovely! Holidays with a toddler are different, but very doable with the right place. How old is she, and are you happy to fly, or would you rather drive?"),
        causes=[(r"\b(?:\d{1,2}|one|two|eighteen|twenty) months?\b|\b(?:she|he)(?:'s| is) (?:one|two|1|2)\b",
                 "At that age, the best trips are short travel, a slow pace, and a base with space for naps and a kitchen.")],
        serious=None,
        help=("Good options with a toddler:\n\n1. **A short flight or a drive**: under three or four hours keeps everyone sane; travelling at nap time helps.\n"
              "2. **Self-catering or a family-friendly hotel** with a separate bedroom, cot, high chair and a kitchenette.\n"
              "3. **Beach resorts with shallow water**, like Mediterranean spots in Spain, Portugal, Greece or Cyprus in May, June or September (not peak heat).\n"
              "4. **Holiday parks or lodges** with soft play, pools and farm animals, close to home.\n5. **A quiet countryside cottage** with a garden, if you want a calm break.\n\n"
              "Keep the plan loose: one outing a day around naps, and pack familiar things (her blanket, cup, snacks)."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 21
PROBLEMS += [
    dict(
        name='move_in',
        stmt=r"\b(?:wants? to|want to|thinking (?:of|about)|talking about|planning to|going to|asked me to) (?:move|moving) in (?:together|with (?:me|him|her|them|my (?:boyfriend|girlfriend|partner)))\b|\bmov(?:e|ing) in together\b",
        react=("That's a big and exciting step. How do you feel about it: ready, nervous, or not sure yet?"),
        causes=[(r"(?:a|one|two|six|\d+) (?:year|years|months?)|dating for",
                 "There's no magic timeline. Lots of couples move in after about a year, some sooner, some later. What matters more is how well you know how each other lives and handles money and conflict.")],
        serious=None,
        help=("It's not too soon if you can say yes to most of these:\n\n1. **You both want it for the right reasons**: wanting to share a life, not mainly to save rent or fix problems.\n"
              "2. **You've spent long stretches together**: holidays, weekends at each other's places, a stressful week. You know their habits.\n"
              "3. **You've talked about money**: how you'll split rent, bills and food, and each other's attitude to saving and debt.\n"
              "4. **You've discussed the practical side**: cleanliness, chores, guests, alone time, pets.\n5. **You can disagree well**, and make up.\n"
              "6. **You've thought about the 'what if'**: whose name is on the lease, and what happens if it doesn't work out.\n\n"
              "If some of those are still open questions, talking them through first is a great way to get ready, and a good sign if it goes well."),
    ),
    dict(
        name='underpaid',
        stmt=r"\b(?:being |i'?m |am )?underpaid\b|\b(?:earns?|gets? paid|paid) (?:more|less) than me\b|\bpaid less than (?:my )?(?:colleagues?|others|everyone)\b",
        react=("That's frustrating, and worth acting on: pay gaps for the same work are common, and often fixable when raised well. Do you know roughly what the market rate is for your role?"),
        causes=[(r"colleague|coworker|co-worker|new (?:starter|hire|person)|same (?:job|role)",
                 "A new hire earning more for the same job is a common situation: companies often pay more to recruit than to retain. It's a strong, fair basis for asking for a review, without needing to mention the colleague by name.")],
        serious=("If you think the gap is linked to sex, race, age, disability or another protected characteristic, that may be unlawful discrimination: keep notes and get advice from HR, a union or an employment advice service."),
        help=("What to do:\n\n1. **Check the market rate**: job adverts for the same role, salary surveys, and sites with salary data.\n2. **List your results**: what you've delivered, extra responsibilities, and feedback.\n"
              "3. **Ask your manager for a pay review**, in a scheduled meeting: \"I've done some research, and I believe my pay is below the market rate for my role and results. I'd like to discuss bringing it in line.\" You don't need to name the colleague.\n"
              "4. **Name a specific figure** based on your research.\n5. **If the answer is no**, ask what you'd need to do and by when, and get it in writing.\n6. **Know your options**: if nothing changes, being paid fairly elsewhere is a reasonable next step."),
    ),
    dict(
        name='baby_cold',
        stmt=r"\b(?:baby|newborn|infant|little one)(?: has| has got|'s got| has caught| caught)? (?:a )?(?:cold|cough|runny nose|blocked nose|stuffy nose|sniffles)\b",
        react=("Poor little thing, and poor you. Most colds in babies are mild and clear up in a week to ten days. Saline drops and gentle suction help a blocked nose, and keeping up with feeds is the main thing. How old is she?"),
        causes=[(r"\b(?:[0-9]|1[0-2]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) months?\b|weeks? old",
                 "At that age colds are very common (babies can have eight or more a year), and most are nothing to worry about. Under three months is different: any fever needs a doctor straight away.")],
        serious=("**Call a doctor or emergency services straight away** if she: is under 3 months with a temperature of 38 C or more (or 39 C or more at 3 to 6 months); "
                 "has trouble breathing (fast breathing, sucking in under the ribs, grunting, flaring nostrils); has blue or grey lips; is unusually floppy, drowsy or hard to wake; "
                 "has fewer wet nappies or isn't feeding; has a rash that doesn't fade under a glass; or you're worried. Trust your instincts. "
                 "Also see a doctor if the cold isn't improving after a week or two, there's an ear-pulling with fever, or the cough is getting worse."),
        help=("Saline drops, gentle nasal suction before feeds, a slightly raised mattress (put something under the mattress, never pillows in the cot), plenty of feeds, and infant paracetamol if she's over two months and uncomfortable (check the dose for her age). Keep an eye on breathing and wet nappies."),
    ),
    dict(
        name='train_10k',
        stmt=r"\b(?:train(?:ing)? for|run(?:ning)?|do(?:ing)?|signed up for|entered) (?:a |my |the )?(?:first )?(?:10k|10 ?km|5k|5 ?km|half marathon|half|parkrun|fun run)\b",
        react=("Great goal! How much running are you doing at the moment, and when is the race?"),
        causes=[(r"\b(?:six|seven|eight|nine|ten|twelve|6|7|8|9|10|12) weeks\b",
                 "Eight weeks is a good amount of time to get ready for a 10k if you can already run for about 20 to 30 minutes. Starting from zero, it's tighter but doable with a run-walk approach.")],
        serious=None,
        help=("A simple 8-week 10k plan (three runs a week, all at a comfortable, chatty pace unless noted):\n\n"
              "- **Weeks 1 to 2**: 3 runs of 20 to 30 minutes; one can include walk breaks.\n- **Weeks 3 to 4**: two easy 30-minute runs, plus one longer run of 40 to 45 minutes.\n"
              "- **Weeks 5 to 6**: add 6 to 8 x 1 minute faster, 2 minutes easy, to one run; long run up to 50 to 60 minutes (about 8 to 9 km).\n"
              "- **Week 7**: long run around 10 km, easy.\n- **Week 8 (race week)**: two short easy runs, rest two days before.\n\n"
              "Also: one or two strength sessions a week (squats, lunges, planks), rest days between runs, and increase total running by no more than about 10 percent a week. On race day, start slower than you think."),
    ),
    dict(
        name='flatmate_bills',
        stmt=r"\b(?:flatmate|roommate|housemate)s? (?:never|doesn'?t|won'?t|is always late|always pays late|keeps forgetting to) (?:pay|pays|paying)\b.{0,40}\b(?:bills|rent|share)\b|\b(?:flatmate|roommate|housemate) owes (?:me|us)\b",
        react=("That's really stressful, especially when it puts the bills on you. Has it been going on for a while, and have you mentioned it to her?"),
        causes=[(r"(?:three|two|four|six|\d+) months|months|weeks|ages|always",
                 "After that long it's completely fair to raise it directly, and best to agree a clear system rather than chasing each month.")],
        serious=None,
        help=("How to bring it up:\n\n1. **Pick a calm moment** (not when a bill has just arrived): \"Can we have a quick chat about the bills?\"\n"
              "2. **Be factual, not personal**: \"The last three months, the bills have been paid late from your side, and I've had to cover them. It's putting me in a tight spot.\"\n"
              "3. **Ask what's going on**: there may be a money problem you don't know about.\n4. **Agree a system**: a shared bills account with a standing order on payday, or splitting bills with an app like Splitwise, so it's automatic.\n"
              "5. **Agree what she owes now** and when she'll pay it back.\n6. **Put it in writing** in a friendly message afterwards.\n\nIf it keeps happening, check what your tenancy says about who is liable for what before it escalates."),
    ),
    dict(
        name='deleted_photos',
        stmt=r"\b(?:accidentally |just |)(?:deleted|lost|wiped|erased) (?:all )?(?:my |some |the )?(?:photos|pictures|videos|pics|files|messages)\b",
        react=("Don't panic: deleted photos are very often recoverable, especially if you act soon. Is it an iPhone or an Android?"),
        causes=[(r"kids|children|family|baby|wedding|important",
                 "Those are the ones that matter most. Avoid taking lots of new photos or installing big apps until you've checked the steps below, so nothing overwrites them.")],
        serious=None,
        help=("Ways to get them back:\n\n1. **'Recently Deleted' first**: on iPhone (Photos > Albums > Recently Deleted) and Android Google Photos (Library > Bin), deleted photos stay for about 30 days. Select them and tap Recover.\n"
              "2. **Check cloud backups**: iCloud Photos, Google Photos, OneDrive or Dropbox on the web or another device; sign in at icloud.com or photos.google.com.\n"
              "3. **Check other places**: WhatsApp or Messenger chats where you sent them, a computer you synced to, or family members' phones.\n"
              "4. **Restore from a backup**: an iCloud or computer backup made before the deletion (note this restores the whole phone to that point, so back up the current state first).\n"
              "5. **Recovery software or a repair shop** is a last resort, especially for Android SD cards; avoid using the phone heavily in the meantime.\n\n"
              "Afterwards, turn on automatic cloud backup so it can't happen again."),
    ),
    dict(
        name='hair_loss',
        stmt=r"\bhair (?:is )?(?:falling out|thinning|shedding|coming out)\b|\blosing (?:my |a lot of )?hair\b|\bhair loss\b",
        react=("That's unsettling. Shedding more than usual is common and often temporary. Has anything happened in the last few months: stress, illness, a big change in diet, a new medicine, or having a baby?"),
        causes=[(r"stress|stressed|anxious|illness|ill|covid|flu|surgery|baby|pregnan|diet|weight loss",
                 "That fits a very common pattern called telogen effluvium: a stressful event or illness pushes many hairs into the shedding phase, and the extra shedding starts two to three months later. "
                 "It usually settles by itself within about six months, and the hair grows back.")],
        serious=("See a doctor if: it comes out in patches or clumps; there's itching, scaling or soreness on the scalp; it's lasted more than about six months; you have other symptoms like tiredness, weight change or feeling cold (thyroid and low iron are common, treatable causes); or it's sudden and dramatic. "
                 "Often a simple blood test (iron, thyroid, vitamin D, B12) is the first step."),
        help=("Gentle steps while it settles: eat enough protein and iron (lean meat, beans, leafy greens), be gentle with hair (avoid tight styles, harsh treatments and very hot styling), "
              "work on the stress where you can, and give it a few months. If it doesn't settle, or comes out in patches, see a doctor."),
    ),
    dict(
        name='kid_bike',
        stmt=r"\b(?:bike|bicycle) for (?:my|our|his|her) (?:son|daughter|kid|child|boy|girl)\b|\b(?:son|daughter|kid|child|boy|girl) (?:a |his first |her first )?(?:bike|bicycle)\b|\bkids'? bike\b|\bwhat size bike\b",
        react=("A bike is a lovely present! How old is he, and can he ride already, or is he moving up from a balance bike or stabilisers?"),
        causes=[(r"\b(?:turning |is |he'?s |she'?s )?(?:four|five|4|5)\b",
                 "At around five, most children ride a **14 to 16 inch wheel** bike: 14 inch for smaller or newer riders, 16 inch for taller or confident ones."),
                (r"\b(?:six|seven|6|7)\b",
                 "At six or seven, most children ride a **16 to 20 inch wheel** bike, depending on height."),
                (r"\b(?:eight|nine|ten|8|9|10)\b",
                 "At eight to ten, most children ride a **20 to 24 inch wheel** bike.")],
        serious=None,
        help=("Kids' bikes are sized by wheel, and height matters more than age. Rough guide:\n\n- **3 to 5 years** (95 to 110 cm): 12 to 14 inch wheels\n- **4 to 6 years** (105 to 120 cm): 14 to 16 inch\n"
              "- **5 to 8 years** (115 to 130 cm): 16 to 20 inch\n- **8 to 11 years** (125 to 145 cm): 20 to 24 inch\n\n"
              "The best check: he should be able to sit on the saddle with the balls of both feet on the ground. Choose a light bike (a heavy one is much harder to learn on), with hand brakes he can reach and squeeze, and get a helmet too."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 22
PROBLEMS += [
    dict(
        name='family_rift',
        stmt=r"\b(?:my )?(?:sister|brother|mum|mom|dad|mother|father|son|daughter|cousin|aunt|uncle|best friend) and i (?:haven'?t|have not|don'?t|do not|no longer|stopped|aren'?t|are not) (?:spoken|talked|been speaking|been talking|speak|talk|speaking|talking|in touch)\b",
        react=("I'm sorry, that's a painful kind of distance, especially when it started around a loss. Grief makes everyone rawer, and arguments at those times often say more about the grief than about the relationship. How long has it been?"),
        causes=[(r"argu\w* (?:about|over) (?:his |her |their |the )?(?:house|money|will|estate|inheritance|belongings|things|funeral|care)|inheritance|the will|estate",
                 "Arguments over a parent's house or estate are one of the most common reasons siblings fall out, and they're often about grief, fairness and old family roles as much as the property itself. "
                 "That's actually hopeful: the relationship underneath is usually still there.")],
        serious=None,
        help=("Ways to start repairing it:\n\n1. **Reach out simply, without reopening the argument**: \"I've been thinking about you and about Dad, and I miss you. Could we meet for a coffee?\"\n"
              "2. **Separate the relationship from the dispute**: you can agree to sort the house out properly (with a solicitor or mediator if needed) and still be sisters.\n"
              "3. **Acknowledge your part, if there was one**: \"I said things in a hard moment that I regret.\" It often opens the door for the other person.\n"
              "4. **Listen to her side** of what happened; she may have felt unheard too.\n5. **Consider a family mediator** if money or the property is still unresolved: they're good at taking the heat out.\n"
              "6. **Be patient**: one message may not fix it, but it starts the thaw.\n\nIf she doesn't respond at first, you've still left the door open, and that matters."),
    ),
    dict(
        name='new_manager',
        stmt=r"\b(?:i'?m|i am|just became|recently became|promoted to|new) (?:a )?(?:new |first-time |first time )?(?:manager|team leader|team lead|supervisor|boss)\b.{0,60}\b(?:respect|listen|take me seriously|ignore|undermine|push back)\b|\bmanaging (?:my )?(?:former |old )?(?:peers|friends|colleagues)\b",
        react=("That's one of the hardest transitions at work, and very common. Respect usually follows clarity and consistency, not authority. What's happening day to day: being ignored, pushback in meetings, or something else?"),
        causes=[(r"peers|friends|colleagues before|used to work with|were my|same level",
                 "Managing former peers is the trickiest version: the relationships have to change, and everyone, including you, is adjusting. Naming that openly helps a lot.")],
        serious=None,
        help=("What helps a new manager earn respect:\n\n1. **Have one-to-ones with each person**: ask what they enjoy, what frustrates them, and what they need from you. Listen far more than you talk.\n"
              "2. **Name the change with former peers**: \"This is a bit strange for both of us. I value working with you, and I'll need to make some calls you might not agree with.\"\n"
              "3. **Be clear about expectations** and goals, and consistent in how you apply them to everyone.\n4. **Deliver early wins for them**: remove a blocker, fix an annoying process, back them up.\n"
              "5. **Address problems privately and early**, calmly and specifically; don't let small things slide for months.\n6. **Don't try to be one of the gang or overcorrect into strictness.**\n"
              "7. **Get support**: a mentor, your own manager, or a new-manager course.\n\nRespect usually builds within a few months as people see you're fair and on their side."),
    ),
    dict(
        name='palpitations',
        stmt=r"\b(?:heart )?palpitations\b|\bheart (?:races|is racing|pounds|flutters|skips a beat|skipping beats|beats fast)\b|\bracing heart\b",
        react=("Palpitations are very common and most of the time harmless. Caffeine, stress, anxiety, alcohol, poor sleep and dehydration are the usual triggers. How long do they last, and do you get any other symptoms with them?"),
        causes=[(r"coffee|caffeine|energy drink|tea|cola|alcohol|after drinking",
                 "That's a very common trigger: caffeine stimulates the heart and can cause extra or fluttering beats, especially in sensitive people. Cutting down (gradually, to avoid headaches) often makes them much less frequent.")],
        serious=("Usually not dangerous, especially if they're brief and linked to coffee or stress. **Get urgent help (emergency services)** if palpitations come with chest pain, fainting or nearly fainting, severe breathlessness, or dizziness. "
                 "See a doctor soon if they're frequent, last a long time, feel very irregular, happen with exercise, or there's a family history of heart problems or sudden death: a simple ECG or a heart monitor can check the rhythm."),
        help=("Cut back on caffeine and energy drinks, go easy on alcohol, keep hydrated, get enough sleep, and manage stress. Keep a short diary of when they happen, and see a doctor if they're frequent or come with other symptoms."),
    ),
    dict(
        name='boiler_pressure',
        stmt=r"\bboiler (?:keeps |is )?(?:losing|dropping|lost|low) (?:pressure)?\b|\bboiler pressure\b",
        react=("Very common. A boiler that keeps losing pressure almost always has a small leak somewhere in the system, or a faulty valve. How often do you have to top it up?"),
        causes=[(r"topped (?:it )?up|top it up|repressuri|every (?:week|few days|month)|again",
                 "Needing to top it up every week or so means water is escaping somewhere. Topping up keeps it running for now, but the leak won't fix itself and can get worse.")],
        serious=("A slow pressure drop isn't an emergency, but get it looked at. **If you smell gas, turn off the gas supply, open windows, don't use switches, and call the gas emergency number.** "
                 "Call an engineer soon if you see water leaking from the boiler itself or near electrics."),
        help=("Why it keeps happening, and what to check:\n\n1. **A leak in the system**: look for drips or damp patches under radiators, around radiator valves, along visible pipes, and under the boiler. Small leaks at valves can often be tightened.\n"
              "2. **The pressure relief valve**: a pipe usually runs from the boiler to outside; if it drips, the valve may be faulty or the pressure set too high.\n"
              "3. **The expansion vessel**: if it has lost its charge, pressure swings and drops; an engineer can recharge it.\n4. **Recent radiator bleeding**: bleeding radiators lowers the pressure, so top up afterwards.\n\n"
              "If you can't see an obvious leak, book a Gas Safe (or local registered) heating engineer: it's usually a quick fix once found."),
    ),
    dict(
        name='cyberbullying',
        stmt=r"\b(?:being )?(?:bullied|harassed|picked on|targeted|threatened) (?:online|on (?:social media|instagram|snapchat|tiktok|whatsapp|discord|games?))\b|\bcyber ?bull\w*\b",
        react=("I'm so sorry, that's really upsetting for both of you, and it's good he's told you. How bad is it, and does he know who's doing it?"),
        causes=[(r"\b(?:1[0-7]|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b|teen",
                 "At that age, so much of social life happens on phones that online bullying can feel like it follows them everywhere, including home. That's why it hits so hard, and why it's worth acting on quickly.")],
        serious=("Contact the police straight away if there are threats of violence, sexual messages or images, blackmail, or anything that makes you fear for his safety. "
                 "If he's very distressed, withdrawn, or talks about harming himself, get help urgently (his doctor, or a crisis line)."),
        help=("What to do:\n\n1. **Stay calm and thank him for telling you**; make clear it's not his fault and you won't take his phone away as punishment (fear of that stops kids telling).\n"
              "2. **Don't reply to the bullies**, but **save the evidence**: screenshots with names, dates and times.\n3. **Block and report** the accounts on the app; most platforms remove bullying content.\n"
              "4. **Tell the school**, even if it happens outside school hours: most have a policy and can act if it involves pupils.\n5. **Tighten privacy settings** together, and review who can contact him.\n"
              "6. **Keep checking in** about how he's feeling, and keep doing things together offline.\n\nIf it's severe or involves threats, report it to the police."),
    ),
    dict(
        name='job_offers',
        stmt=r"\b(?:two|2|both) job offers\b|\b(?:can'?t|cannot) (?:decide|choose) between (?:two|the) (?:jobs|offers|job offers|roles)\b",
        react=("Good problem to have, though it doesn't feel like it! What are the main differences: money, the work itself, people, location, growth?"),
        causes=[(r"pays more|more money|salary|interesting|exciting|enjoy|boring",
                 "Money versus interest is the classic trade-off. A useful test: if the gap in pay doesn't change how you live (rent, savings, stress), the more interesting job usually wins over time, because enjoyment and learning compound too.")],
        serious=None,
        help=("How to choose between two offers:\n\n1. **Put numbers on the money**: what does the pay gap mean per month after tax, and does it change anything important?\n"
              "2. **Imagine a normal Tuesday** in each job a year from now: who you're working with, what you're doing, how you feel at 5pm.\n"
              "3. **Look at the next step**: which one gives you skills and a story that open more doors in three to five years?\n"
              "4. **Check the people**: your manager and team matter more than almost anything. Ask to talk to someone in the team if you can.\n"
              "5. **The coin test**: flip a coin for one of them, and notice which side you're hoping for while it's in the air.\n\n"
              "You can also try negotiating: tell the more interesting employer you have a higher offer and ask if they can close some of the gap."),
    ),
    dict(
        name='used_phone',
        stmt=r"\b(?:buy|buying|get|getting) (?:a )?(?:used|second.hand|refurbished|pre.owned) (?:iphone|phone|samsung|android|ipad|laptop|macbook)\b",
        react=("Good way to save money. The main risks are stolen or locked phones, hidden damage and a tired battery, and they're all checkable. Are you buying from a person or a shop?"),
        causes=[(r"scam|fake|stolen|ripped off|worried",
                 "Sensible to be careful. Buying refurbished from a reputable seller with a warranty removes most of the risk; with private sellers, meet in person and check everything before paying.")],
        serious=None,
        help=("What to check before buying a used iPhone:\n\n1. **Activation Lock**: Settings must show no Apple ID signed in, and it should be reset in front of you. A phone still linked to someone's account is useless.\n"
              "2. **The IMEI**: check it's not reported lost or stolen or blacklisted (free IMEI checkers online), and that it matches the box and Settings.\n"
              "3. **Battery health**: Settings > Battery > Battery Health; below about 80 percent means a replacement soon.\n4. **Test everything**: screen (no dead spots or burn-in), Face ID or Touch ID, cameras, speakers, mic, buttons, charging, Wi-Fi and a SIM card.\n"
              "5. **Genuine parts**: Settings > General > About shows if parts have been replaced with non-genuine ones.\n6. **Pay safely**: meet in a public place, pay by bank transfer only after checking, never upfront by gift card or crypto; refurbished sellers with a 12-month warranty are safest."),
    ),
    dict(
        name='shy_rescue_cat',
        stmt=r"\b(?:adopting|adopted|getting|got|bringing home|rescued) (?:a |our |my )?(?:rescue |new |shy |)(?:cat|kitten)\b",
        react=("How lovely! Rescue cats often take a little time to trust a new home. Do you know anything about her background, and is she shy or confident so far?"),
        causes=[(r"shy|scared|nervous|hiding|hides|timid|fearful|skittish",
                 "Shy rescue cats usually come round beautifully with time and patience. The key is letting her set the pace: safe spaces, routine, and no forcing.")],
        serious=("If she hasn't eaten for more than a day or two, isn't using the litter tray, or seems unwell, call the vet: cats can get ill from not eating."),
        help=("How to help a shy cat settle:\n\n1. **Start with one quiet room**: food, water, litter tray (away from the food), a bed, a scratching post, and hiding places (a covered bed or a box on its side).\n"
              "2. **Let her come to you**: sit on the floor, read or talk softly, and let her approach. Don't pull her out of hiding.\n3. **Keep a routine**: meals at the same times, and the same calm voice.\n"
              "4. **Use food and play**: treats, and wand toys from a distance, build confidence.\n5. **A pheromone diffuser** in her room can help her relax.\n"
              "6. **Expand slowly**: once she's eating, using the tray and exploring the room, open the door to more of the house.\n\nMost shy cats settle in two to six weeks; some take a few months. Patience pays off."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 23
PROBLEMS += [
    dict(
        name='phd',
        stmt=r"\b(?:doing|do|start|starting|apply(?:ing)? for|thinking (?:about|of) (?:doing|a)) (?:a )?(?:phd|doctorate|master'?s|masters degree|mba)\b",
        react=("A big decision: a PhD is three to five years of deep, often lonely work. What's drawing you to it: a love of the subject, a research career, or a change of direction?"),
        causes=[(r"good job|well paid|career|salary|mortgage|28|29|3\d",
                 "Leaving a good job means a real cost: three to five years of much lower income (a stipend, if funded) and time out of your current career. It's very much worth it for some people, and not for others.")],
        serious=None,
        help=("A PhD is usually worth it if:\n\n1. **You love the subject enough** to spend years on one narrow question, including the frustrating parts.\n"
              "2. **Your goal needs it**: academia, research labs, some industry R&D and specialist roles. For many other careers, experience counts more.\n"
              "3. **It's funded**: never self-fund a PhD if you can avoid it; look for fully funded studentships or industry-sponsored projects.\n"
              "4. **You've found a good supervisor**: the single biggest factor in how it goes. Talk to their current students.\n\n"
              "Before deciding: talk to people a few years after their PhD, consider a part-time or industry-sponsored PhD so you keep earning, and work out the money for three to four years on a stipend."),
    ),
    dict(
        name='laptop_no_power',
        stmt=r"\b(?:laptop|computer|pc|macbook|chromebook) (?:won'?t|doesn'?t|will not|isn'?t) (?:turn on|switch on|boot|start|power on)\b|\b(?:laptop|computer) (?:is )?dead\b",
        react=("Stressful! Let's try the usual fixes. Does anything happen at all when you press the power button: lights, fan noise, a click?"),
        causes=[(r"charging light|light comes on|light is on|led|charger light",
                 "A charging light means power is reaching it, which is a good sign: it's often a frozen state, a drained battery that needs a while, or a screen problem rather than a dead laptop.")],
        serious=None,
        help=("Things to try, in order:\n\n1. **Leave it charging for 30 minutes**, then try again: a very flat battery may not start straight away.\n"
              "2. **Hard reset**: unplug it, hold the power button for 15 to 30 seconds, plug back in, and press power normally.\n"
              "3. **Check the screen**: it may be on with a black screen. Listen for the fan, try brightness keys, or connect an external monitor.\n"
              "4. **Try another charger and socket** if you can.\n5. **Remove everything plugged in** (USB drives, docks).\n"
              "6. **On a Mac**, try an SMC reset (search the steps for your model); on many Windows laptops there's a tiny reset hole on the bottom.\n\n"
              "If none of that works, a repair shop can test the battery, charger and motherboard. Your files are usually safe on the drive even if the laptop is dead."),
    ),
    dict(
        name='dog_kennels',
        stmt=r"\b(?:dog|puppy|cat)\b.{0,30}\b(?:kennels?|cattery|boarding|dog sitter|pet sitter)\b|\b(?:kennels?|boarding) (?:for|while)\b",
        react=("Lots of owners feel that guilt, which says a lot about how much you care. Has he stayed anywhere like that before?"),
        causes=[(r"week|few days|weekend|fortnight|two weeks",
                 "A week is very manageable for most dogs. They usually settle within a day or two, especially at a good kennels with walks, routine and attention.")],
        serious=None,
        help=("He'll very likely be fine: most dogs settle into a kennel routine quickly. To make it easier:\n\n1. **Choose well**: visit beforehand, check it's licensed, clean and calm, and ask about walks and play.\n"
              "2. **A short trial stay** (a night or two) before longer trips helps him learn you come back.\n3. **Pack familiar things**: his bed or a blanket that smells of home, his usual food.\n"
              "4. **Keep drop-off short and cheerful**: long, emotional goodbyes make dogs more anxious.\n5. **Make sure vaccinations (including kennel cough) are up to date.**\n\n"
              "Some dogs eat a little less for the first day; that's normal. Enjoy your trip!"),
    ),
    dict(
        name='baby_decision',
        stmt=r"\b(?:partner|husband|wife|boyfriend|girlfriend) wants (?:a baby|kids|children|to have (?:a baby|kids|children)|to start a family)\b.{0,40}\b(?:not sure|don'?t|unsure|i'?m not)\b|\b(?:not sure|unsure) (?:if|whether) i want (?:kids|children|a baby)\b",
        react=("That's one of the biggest conversations a couple can have, and it's completely okay to be unsure. Is it 'not now' for you, or 'not sure at all'?"),
        causes=[(r"\b3[0-9]\b|\b4[0-4]\b|thirties|age|biological clock|time",
                 "At your ages, time is a real factor, but not an emergency: it's worth giving this proper thought and talk over the next months rather than rushing, or putting it off for years.")],
        serious=None,
        help=("How to talk about it:\n\n1. **Pick a calm, unhurried time**, not mid-argument or late at night.\n2. **Start with feelings, not conclusions**: what excites you, what worries you (money, career, freedom, health, your own childhood).\n"
              "3. **Listen to why it matters to your partner**: is it a lifelong wish, or about timing?\n4. **Separate 'whether' from 'when'**: sometimes the answer is yes, just not yet.\n"
              "5. **Take your time**: it doesn't have to be decided in one talk. Agree to come back to it.\n6. **Consider a couples counsellor** if you're stuck: it's a common, very valid reason to see one.\n\n"
              "Being honest now, even if it's 'I'm not sure', is much kinder than going along with it."),
    ),
    dict(
        name='milestone_speech',
        stmt=r"\b(?:speech|toast) (?:at|for) (?:my |our |his |her )?(?:dad|father|mum|mom|mother|grandad|grandma|nan|parents|husband|wife|brother|sister|friend)'?s? (?:\d{2}(?:th|st|nd|rd)|birthday|retirement|anniversary)\b",
        react=("What a lovely thing to do. Roughly how long would you like it to be, and do you have a few favourite stories about him?"),
        causes=[(r"funny|touching|heartfelt|emotional|moving|serious",
                 "Funny and touching is the perfect mix for a birthday speech: a couple of light stories, then one sincere moment at the end.")],
        serious=None,
        help=("A simple structure for a 3 to 5 minute speech:\n\n1. **Open warmly**: thank everyone for coming and say who you are (\"For anyone who doesn't know me, I'm the one Dad still calls when the Wi-Fi breaks\").\n"
              "2. **Two or three short stories** that show who he is: a funny habit, a classic Dad saying, a moment that sums him up. Keep each to 30 to 60 seconds.\n"
              "3. **Turn to the heartfelt part**: what he's taught you, what you admire, a moment you're grateful for.\n4. **Bring in the room**: mention family or friends who matter to him.\n"
              "5. **Finish with a toast**: \"Please raise your glasses to Dad: 70 years young.\"\n\nGentle teasing works; embarrassing secrets don't. Practise it out loud a few times, and print it in large text."),
    ),
    dict(
        name='shade_garden',
        stmt=r"\b(?:shady|shaded|north.facing|dark|no sun|doesn'?t get (?:much )?sun|little sun)\b.{0,30}\b(?:garden|yard|border|bed|patio|balcony)\b|\b(?:garden|yard|border|balcony) (?:is|gets) (?:very |really |quite )?(?:shady|shaded|north.facing|dark)\b|^\s*it(?:'s| is) (?:very |really |quite |mostly )?(?:shady|shaded|north.facing)\b",
        react=("Shady gardens can be beautiful: lush, green and calm. Is it full shade all day, or does it get some morning or evening sun? And is the soil dry or damp?"),
        causes=[],
        serious=None,
        help=("Plants that do well in shade:\n\n- **Ferns**: hart's tongue, soft shield fern, Japanese painted fern.\n- **Hostas** and **heucheras** for leaf colour (watch for slugs on hostas).\n"
              "- **Flowers**: hellebores (winter), foxgloves, astrantia, Japanese anemones, bleeding heart, cyclamen, and lily of the valley.\n"
              "- **Ground cover**: periwinkle (vinca), ajuga, lamium, and epimedium for dry shade.\n- **Shrubs**: hydrangeas, camellias, skimmia, fatsia, and sarcococca (sweet box, scented in winter).\n"
              "- **Climbers**: climbing hydrangea, ivy, and some clematis.\n\nPale or variegated leaves and white flowers brighten shady corners. Enrich the soil with compost, especially under trees where it's dry."),
    ),
    dict(
        name='cold_sores',
        stmt=r"\bcold sores?\b|\bfever blisters?\b",
        react=("Cold sores are very common: they're caused by the herpes simplex virus, which stays dormant and flares up with triggers. What seems to set them off for you?"),
        causes=[(r"run down|tired|stress|\bill\b|a cold|colds\b|flu|sun|period|exhausted",
                 "Being run down is one of the classic triggers, along with stress, colds, strong sunlight and hormonal changes. Looking after yourself when you feel low helps reduce outbreaks.")],
        serious=("See a doctor if you get them very often (more than a few times a year), they're very large or don't heal within about 10 days, you have a weakened immune system, "
                 "or one is near your eye. Antiviral tablets can be prescribed for frequent outbreaks."),
        help=("How to reduce and treat them:\n\n1. **Act at the first tingle**: antiviral cream (aciclovir) works best started at the tingling stage; cold sore patches also help healing and hide them.\n"
              "2. **Protect from triggers**: SPF lip balm in sun and wind, rest and look after yourself when run down.\n"
              "3. **Don't touch, pick or share** cups, towels or lip products while you have one, and avoid kissing (especially babies).\n4. **Wash your hands** after applying cream.\n\n"
              "If you get them often, a doctor can prescribe antiviral tablets to take at the first sign, or daily to prevent them."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 24
PROBLEMS += [
    dict(
        name='panic_attacks',
        stmt=r"\bpanic attacks?\b|\b(?:having|getting|had|started having) (?:an? )?(?:anxiety attacks?|panic)\b",
        react=("I'm sorry, panic attacks are frightening, especially when they come out of nowhere. They feel dangerous but aren't: your body's alarm system is firing when there's no danger, and it always passes, usually within 10 to 20 minutes."),
        causes=[(r"out of nowhere|no reason|randomly|at night|in my sleep|for no reason",
                 "Attacks that seem to come from nowhere are common: often the trigger is a build-up of stress, poor sleep, caffeine or a body sensation (like a racing heart) that the mind reads as danger. "
                 "They're very treatable, especially with CBT.")],
        serious=("See a doctor, especially for the first attacks, to rule out physical causes (heart rhythm, thyroid) and to talk about treatment: CBT is very effective, and medication can help too. "
                 "**Get urgent help** if you have chest pain with sweating, pain spreading to your arm or jaw, or you're not sure it's panic; and if you ever feel unsafe or have thoughts of harming yourself, contact a crisis line or emergency services."),
        help=("When one starts:\n\n1. **Name it**: \"This is a panic attack. It's uncomfortable but not dangerous, and it will pass.\"\n"
              "2. **Slow your breathing**, especially the out-breath: in through the nose for 4, out through the mouth for 6 to 8. Repeat for a few minutes.\n"
              "3. **Ground yourself**: name 5 things you can see, 4 you can feel, 3 you can hear, 2 you can smell, 1 you can taste.\n"
              "4. **Don't fight it or flee**: let the wave rise and fall. Fighting it tends to make it bigger.\n5. **Feel your feet on the floor**, or hold something cold.\n\n"
              "Afterwards, go easy on caffeine and alcohol, keep moving your body regularly, and see your doctor about CBT: it teaches your brain the alarm is false, and attacks usually become much rarer."),
    ),
    dict(
        name='first_tattoo',
        stmt=r"\b(?:get|getting|want|thinking (?:of|about) getting) (?:my first |a |a first )?tattoo\b",
        react=("Exciting! Do you know what design and where on your body? Placement makes a big difference to how much it hurts and how it ages."),
        causes=[(r"first",
                 "For a first tattoo, many people choose a smaller design somewhere less sensitive, like the outer arm, thigh or calf, to see how they find it.")],
        serious=None,
        help=("Yes, it hurts, but most people find it very manageable: more like a hot scratch or a vibrating sting than sharp pain.\n\n- **Less painful**: outer arm, forearm, outer thigh, calf, shoulder.\n"
              "- **More painful**: ribs, spine, feet, hands, inner arm, behind the knee, anywhere bony or thin-skinned.\n\nTo make it easier: eat a proper meal beforehand, drink water, get a good night's sleep, "
              "avoid alcohol for 24 hours (it thins the blood), wear comfortable clothes, and breathe slowly. Choose a reputable, licensed artist and look at their healed work."),
    ),
    dict(
        name='inlaw_criticism',
        stmt=r"\b(?:mother|father|sister|brother)-in-law (?:keeps |always |constantly )?(?:criticis|criticiz|judges|undermines|comments on|questions|interferes with)\w*\b",
        react=("That's really hard, especially about something as personal as parenting. How does your partner see it?"),
        causes=[(r"in front of (?:the )?(?:kids|children|my son|my daughter)|in front of everyone",
                 "Doing it in front of the children makes it more important to address: they need to see that the parents are the ones in charge, and that you're united.")],
        serious=None,
        help=("How to handle it:\n\n1. **Get your partner on side first**: ideally they speak to their own parent, or you do it together. A united front matters most.\n"
              "2. **In the moment, stay calm and short**: \"Thanks, we've got it\" or \"We do it differently, and that's OK\", then move on. No debate in front of the kids.\n"
              "3. **Have the real conversation privately**: \"I know you care about the kids. When you comment on our parenting in front of them, it undermines us. We'd like you to talk to us privately instead.\"\n"
              "4. **Acknowledge her experience** where you can: \"I know you raised three kids\"; people soften when they feel respected.\n5. **Set consequences calmly** if it continues, like shorter visits.\n\n"
              "Most of the time, criticism comes from wanting to be involved and valued; finding a positive role for her (a regular day with the kids) can help."),
    ),
    dict(
        name='burnout',
        # only burnout tied to work: a bare "I'm burned out." is a feeling, answered by the emotional reflection
        stmt=r"\bburn(?:t|ed)[ -]out (?:at|from|by|with) (?:work|my job|the job|work stress)\b|\b(?:work|job)(?:-related)? burnout\b|\bburn(?:t|ed)[ -]out\b.{0,40}\b\d{2} hours\b",
        react=("I'm sorry, burnout is exhausting in a way that rest at the weekend doesn't fix. How long have you been feeling like this, and is it mostly work?"),
        causes=[(r"\b(?:50|55|60|65|70|80) hours|long hours|overtime|no breaks|weekends|every evening",
                 "That's a lot, and it's a classic route to burnout: there's no recovery time built in, so exhaustion accumulates. The workload itself has to change, not just how you cope with it.")],
        serious=("Please talk to your doctor if you're struggling to function, sleeping badly for weeks, feeling hopeless, or using alcohol to cope: burnout often overlaps with depression and anxiety, and time off (signed off sick if needed) may be the right call."),
        help=("What helps with burnout:\n\n1. **Cut the hours**: set a hard finish time and protect it, and talk to your manager about the load: be specific about what can't continue.\n"
              "2. **Take real time off**: a proper break, with notifications off.\n3. **Recover the basics**: sleep, regular meals, some daily movement and time outside.\n"
              "4. **Say no to extras** for a while, and drop or delegate what you can.\n5. **Reconnect with something that's just for you**, outside work.\n"
              "6. **Talk to someone**: your doctor, an employee assistance line, or a counsellor.\n\nIf the job can't become sustainable, it's reasonable to start thinking about a change; your health comes first."),
    ),
    dict(
        name='start_investing',
        stmt=r"\b(?:start|starting|begin|get into|getting into|want to|learn(?:ing)? (?:about|to)) invest(?:ing|ment)?\b|\binvest (?:my|some|the) (?:savings|money)\b",
        react=("Good move. Investing is one of the best ways to grow money over the long term. Before anything else: do you have an emergency fund, and any expensive debt?"),
        causes=[(r"\b\d{3,6}\b|savings|saved",
                 "That's a solid amount to start with. The usual order is: emergency fund first, then pay off expensive debt, then invest what you won't need for at least five years.")],
        serious=None,
        help=("Where to start (general information, not personal financial advice):\n\n1. **Emergency fund first**: three to six months of essential costs in easy-access savings.\n"
              "2. **Clear high-interest debt** (credit cards) before investing.\n3. **Use tax-free or tax-advantaged accounts** first: in the UK a Stocks and Shares ISA or pension; elsewhere the local equivalents.\n"
              "4. **Keep it simple and cheap**: a low-cost global index fund or ETF spreads your money across thousands of companies. Fees matter a lot over time.\n"
              "5. **Invest for the long term** (five years or more), and don't panic-sell when markets drop: they will at some point.\n"
              "6. **Add regularly**: a monthly amount on payday smooths out the ups and downs.\n\nAvoid tips, hype, crypto speculation and anyone promising guaranteed returns. A regulated financial adviser can help if your situation is complex."),
    ),
    dict(
        name='child_dropout',
        stmt=r"\b(?:son|daughter|kid|child)(?:'s| is)? (?:wants to|wanting to|going to|planning to|thinking of|about to) (?:drop out|quit|leave) (?:of )?(?:college|university|uni|school|sixth form)\b",
        react=("That's a big moment for both of you. Do you know what's behind it: a real plan he's excited about, or unhappiness with the course?"),
        causes=[(r"business|start(?:up)?|company|idea|app|job|work|music|travel",
                 "Having a concrete plan he's excited about is a better sign than drifting away, and many successful people left education for a business. The key is whether the plan is realistic, and whether he can keep the door to education open.")],
        serious=None,
        help=("Supporting him without just saying yes or no:\n\n1. **Listen properly first**: ask him to walk you through the plan, who it's for, how it makes money, and what the first six months look like.\n"
              "2. **Ask good questions** rather than lecturing: what's the backup plan, how will he support himself, what would make him go back?\n"
              "3. **Look for a middle way**: deferring or taking a gap year (many colleges allow a year out), switching to part-time, or building the business alongside studies.\n"
              "4. **Agree a timeframe and milestones**: for example, \"Give it a year; if it isn't covering costs by then, we'll talk about what's next.\"\n"
              "5. **Be clear about what support you can offer**: housing, money, or neither, so there are no surprises.\n\nYour support doesn't have to mean agreeing with every detail: showing you take him seriously makes him far more likely to listen."),
    ),
    dict(
        name='sore_feet',
        stmt=r"\b(?:feet|foot|heels?|arches) (?:hurt|ache|are sore|is sore|are killing me|kill me)\b|\bsore feet\b",
        react=("Standing all day is really hard on feet. Is it general aching by the end of the day, or a sharp pain in a particular spot, like the heel first thing in the morning?"),
        causes=[(r"stand(?:ing)? (?:all day|on my feet|for hours)|shop|retail|nurse|teacher|warehouse|kitchen|hairdress|on my feet",
                 "Jobs on your feet all day are a common cause: the arches and heels take repeated load with little rest. Footwear and short breaks make the biggest difference.")],
        serious=("See a doctor or podiatrist if you have sharp heel pain that's worst with your first steps in the morning (often plantar fasciitis, very treatable), swelling, numbness or tingling, "
                 "pain that doesn't ease with rest, or if you have diabetes and any foot pain or sores."),
        help=("What helps sore feet from standing:\n\n1. **Supportive shoes**: cushioned soles, good arch support and a small heel rather than flat or worn-out shoes. Replace them when the cushioning goes.\n"
              "2. **Insoles**: off-the-shelf cushioned or arch-support insoles help a lot; a podiatrist can fit custom ones.\n3. **Anti-fatigue mats** if you stand in one spot (ask your employer).\n"
              "4. **Shift your weight and move**: walk around, raise onto your toes, and sit for a minute when you can.\n5. **After work**: roll your foot over a cold bottle, stretch your calves, and put your feet up.\n"
              "6. **Compression socks** can help tired, swollen legs and feet."),
    ),
    dict(
        name='gluten_free_food',
        stmt=r"\b(?:one|a|my|our|some)(?: guest| friend| person| of them| of our guests)?(?: is| are|'s)? (?:gluten.free|coeliac|celiac)\b|\bgluten.free (?:guest|friend|option|food|bbq|barbecue|menu)\b",
        react=("Easy to cater for with a bit of planning, and lots of barbecue food is naturally gluten free. Is it coeliac disease (strict, including cross-contamination) or a preference?"),
        causes=[],
        serious=None,
        help=("Gluten-free barbecue ideas:\n\n- **Naturally gluten-free**: plain grilled chicken, steak, lamb, fish and prawns; halloumi; corn on the cob; jacket potatoes; grilled vegetables and skewers.\n"
              "- **Watch out for**: sausages and burgers (many contain breadcrumbs: buy ones labelled gluten free), marinades and sauces with soy sauce or malt vinegar (use tamari), and ready-made rubs.\n"
              "- **Sides**: potato salad, rice or quinoa salads, coleslaw, green salads, salsa and guacamole with corn chips.\n- **Buns**: buy gluten-free rolls, or offer lettuce wraps.\n"
              "- **Dessert**: grilled pineapple or peaches, fruit with cream, meringues.\n\nFor coeliac guests: cook their food first on clean foil or a separate grill area, use separate tongs, and keep their bread and butter separate."),
    ),
    dict(
        name='hosting_bbq',
        stmt=r"\b(?:having|hosting|throwing|doing|organi[sz]ing) (?:some |a few )?(?:friends|people|family|guests|the neighbours)? ?(?:over|round)? ?(?:for )?(?:a )?(?:barbecue|bbq|garden party|cookout)\b",
        react=("Lovely! How many people are coming, and does anyone have dietary needs: vegetarian, vegan or gluten free?"),
        causes=[(r"gluten|coeliac|celiac",
                 "Easy to cater for: plenty of barbecue food is naturally gluten free; the main things to check are sausages, burgers, marinades and buns."),
                (r"vegan|vegetarian|veggie",
                 "Easy to include: halloumi (for vegetarians), veggie skewers, corn on the cob, portobello mushrooms and plant-based sausages, cooked on a clean part of the grill or on foil.")],
        serious=None,
        compute='bbq',
        help=("Barbecue planning for friends:\n\n- **Mains**: chicken thighs (juicier than breasts), sausages, burgers, halloumi or veggie skewers, and corn on the cob.\n"
              "- **Sides you can make ahead**: potato salad, pasta or rice salad, coleslaw, a big green salad, bread or rolls, and dips.\n"
              "- **Timing**: light charcoal 30 to 45 minutes before cooking; cook chicken and sausages through (no pink, clear juices), and keep raw and cooked food on separate plates.\n"
              "- **Drinks and ice**, and a jug of something non-alcoholic.\n- **Dessert**: grilled pineapple or bananas, or something bought.\n- **Backup plan** for rain: a gazebo, or the oven."),
    ),
    dict(
        name='sell_car',
        stmt=r"\b(?:sell|selling|part.exchange|trade in) (?:my |our |the )?(?:car|van|motorbike|vehicle)\b",
        react=("What's the car, and roughly how many miles has it done? That decides the best route: private sale, a dealer, or an instant-buy website."),
        causes=[(r"\b(?:19|20)\d\d\b|ford|vw|volkswagen|toyota|honda|vauxhall|bmw|audi|nissan|kia|hyundai|peugeot|renault",
                 "A common, popular model like that sells easily. Check what similar cars (same year, mileage and trim) are listed for, and what instant-buy sites offer, to know your range.")],
        serious=None,
        help=("How to get the best price:\n\n1. **Know its value**: compare similar listings, and get free instant valuations from car-buying websites as your floor price.\n"
              "2. **Selling privately usually gets the most money**, a dealer part-exchange the least hassle, and instant-buy sites something in between.\n"
              "3. **Prepare it**: a thorough clean inside and out, fix small cheap things (bulbs, wipers), and gather the service history, MOT certificates and both keys.\n"
              "4. **Good photos and an honest advert**: daylight photos from all angles, interior, mileage, and any flaws.\n5. **Price slightly above** your target to leave room to negotiate.\n"
              "6. **Stay safe**: accompany test drives, check the buyer's licence and insurance, and only hand over the keys once the payment has cleared in your account."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 25
PROBLEMS += [
    dict(
        name='child_fever',
        stmt=r"\b(?:son|daughter|kid|child|toddler|baby|little one)(?: has| has got|'s got| is running)? (?:a )?(?:fever|high temperature|temperature)\b|\bfever of (?:3[89]|40)",
        react=("Sorry, that's worrying. A fever is usually the body fighting a common infection. Keep them comfortable and drinking, and watch how they are in themselves. How old is he, and how high is it?"),
        causes=[(r"\b(?:[2-9]|1[0-2]|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b(?: years?)?",
                 "For a child that age, a temperature around 38 to 39 C is common with colds and viruses. How he is in himself (playing, drinking, alert) matters more than the exact number.")],
        serious=("**Get urgent help** if he: is drowsy or hard to wake, has a rash that doesn't fade under a glass, has a stiff neck, finds light painful, is breathing fast or with difficulty, "
                 "has a fit (seizure), has cold hands and feet with a high fever, isn't drinking or has had very few wet nappies or wees, or you're worried. "
                 "See a doctor if the fever lasts more than 5 days, keeps coming back, or he seems to be getting worse."),
        help=("Yes, you can give medicine if he's uncomfortable or miserable: it's for comfort, not to bring the number down at all costs.\n\n"
              "- **Children's paracetamol** (like Calpol) **or children's ibuprofen**, at the dose for his age on the packet; don't give both at once unless a doctor or pharmacist advises it.\n"
              "- **Never give aspirin** to children under 16.\n- **Plenty of fluids**, light clothing, and a normal room temperature (don't wrap him up or sponge him with cold water).\n"
              "- **Check on him regularly**, including at night.\n\nWatch for the warning signs (drowsiness, a rash that doesn't fade, breathing difficulty, not drinking) and get help urgently if you see them."),
    ),
    dict(
        name='breakup_hurt',
        stmt=r"\b(?:can'?t stop thinking about|still (?:miss|love|think about)|miss) (?:my )?ex\b|\bget over (?:my )?(?:ex|breakup|break-up|him|her)\b",
        react=("That's so normal after a breakup: the mind keeps going back, especially in quiet moments. How long ago did it end?"),
        causes=[(r"(?:two|three|four|six|\d+) (?:weeks?|months?)|recently|last (?:week|month)",
                 "That's still quite recent. Thinking about them a lot at this stage is completely normal: your brain is adjusting to a big loss and a broken routine.")],
        serious=None,
        help=("There's no fixed timeline, but it usually eases gradually: many people feel noticeably better after three to six months, with good and bad days along the way. What speeds it up:\n\n"
              "1. **Limit contact and checking** their social media (mute or unfollow).\n2. **Let yourself feel it**: grief is normal, and talking to friends helps.\n"
              "3. **Rebuild routine**: sleep, exercise, plans with people, something new to learn.\n4. **Notice the rewriting**: the mind tends to remember only the good bits; it helps to remember why it ended.\n\n"
              "If you're still struggling a lot after several months, or it's affecting sleep, work or eating, talking to a counsellor can really help."),
        duration=("It usually eases gradually rather than all at once. Many people feel noticeably better after about three to six months, with good and bad days along the way, "
                  "and the waves get smaller and further apart. Being kind to yourself, keeping busy with people and limiting contact all help it pass sooner."),
    ),
    dict(
        name='dog_chocolate',
        stmt=r"\b(?:dog|puppy)(?: has| just)? (?:ate|eaten|eat|got into|stole) (?:some |a |the |my )?(?:chocolate|grapes|raisins|xylitol|onions?|chewing gum)\b",
        react=("Don't panic, but act now: call your vet or an animal poison line straight away, even if he seems fine. They'll want his weight, what kind of chocolate, how much, and when."),
        causes=[(r"small piece|a little|tiny|bit of|milk chocolate|white chocolate",
                 "A small amount of milk or white chocolate is often low risk for a medium or large dog, because they contain much less theobromine than dark or baking chocolate. "
                 "But it depends on his weight, so still ring the vet: they can tell you in a minute whether to bring him in.")],
        serious=("Call the vet now. Dark chocolate, cocoa powder and baking chocolate are the most dangerous; small dogs are at higher risk. Signs of poisoning (vomiting, diarrhoea, restlessness, "
                 "a racing heart, trembling, seizures) can appear 2 to 12 hours later. Don't try to make him sick yourself; the vet can do that safely if needed."),
        help=("Call your vet or a pet poison helpline with his weight, the type and amount of chocolate, and when he ate it. Keep the wrapper. Watch him for vomiting, restlessness, a fast heartbeat or trembling over the next 12 hours."),
    ),
    dict(
        name='wedding_cost',
        stmt=r"\b(?:stressed|worried|anxious) about (?:the )?(?:cost of (?:the |our |a )?wedding|wedding costs?|paying for (?:the |our )?wedding)\b|\bwedding (?:costs?|budget|is so expensive)\b|\bhow much (?:does|do) (?:a |the )?weddings? (?:usually |typically |normally )?cost\b|\bgetting married\b.{0,40}\b(?:cost|money|afford|expensive|budget)\b",
        react=("Wedding costs are one of the biggest stresses for couples, and it's completely possible to have a lovely day without a huge budget. Do you have a rough figure in mind?"),
        causes=[(r"parents can'?t|no help|paying ourselves|on our own|tight budget|can'?t afford",
                 "Paying for it yourselves is very common now. It helps to decide the number first, then build the day around it, rather than the other way round.")],
        serious=None,
        help=("It varies enormously by country and style. As a rough guide, average UK and US weddings come out at around 20,000 to 30,000 (in pounds or dollars), but those averages are pushed up by big weddings: "
              "many lovely weddings cost a few thousand.\n\nWhat drives the cost: number of guests (the biggest factor), venue and catering, the day and season, photography, and drinks.\n\n"
              "To keep it affordable: a small guest list, a weekday or off-season date, a registry office ceremony, a venue that includes catering, a buffet or food trucks, and pre-loved outfits. "
              "Set your total first, then split it into rough percentages: venue and food usually take about half."),
    ),
    dict(
        name='cat_garden',
        stmt=r"\b(?:neighbou?r'?s?|next door'?s?|stray|a|the) cats? (?:keeps? |is |are )?(?:pooing|pooping|peeing|weeing|messing|digging|using) (?:in|on) (?:my|our|the) (?:garden|yard|veg|vegetable|flower ?beds?|lawn|borders?)\b|\bcats? (?:poo|poop|mess) in (?:my|our|the) garden\b",
        react=("Very annoying, especially on a veg patch. Cats like loose, dry soil for toileting, so the trick is making those spots unappealing. Is it mostly one area?"),
        causes=[(r"veg|vegetable|beds?|seedlings|soil|patch",
                 "Freshly dug, bare soil in veg beds is exactly what cats look for, so covering it is the most effective fix. (Cat faeces can carry parasites, so wear gloves and wash veg well.)")],
        serious=None,
        help=("Humane ways to keep cats off:\n\n1. **Cover bare soil**: chicken wire or netting laid flat on the soil (plants grow through), or prickly cuttings (holly, rose) between rows.\n"
              "2. **Plant densely** so there's no bare earth, or mulch with gravel or pine cones.\n3. **Water deterrents**: a motion-activated sprinkler works very well and does no harm.\n"
              "4. **Scents cats dislike**: citrus peel, coffee grounds, or the plant Coleus canina ('scaredy cat plant'); results vary.\n5. **Give them somewhere else**: a sand patch in a far corner sometimes works.\n"
              "6. **Talk to the neighbour**: they may not know, and might help.\n\nAvoid anything that harms cats, like pellets or chemicals."),
    ),
    dict(
        name='tired_all_time',
        stmt=r"\b(?:i'?m|i am|i feel|feeling|always) (?:so |really |very |constantly )?(?:tired|exhausted|fatigued|drained|knackered) (?:all the time|constantly|every day|no matter what|even after)\b|\btired all the time\b|\bno energy\b",
        react=("That's really draining. Feeling tired all the time is very common, and there's usually a reason that can be found and fixed. How long has it been going on, and how's your sleep?"),
        causes=[(r"sleep (?:8|eight|9|nine|7|seven|enough|plenty|well)|get enough sleep|good sleep|eight hours",
                 "If you're sleeping enough and still exhausted, it's worth looking beyond sleep quantity: sleep quality (snoring, sleep apnoea, waking a lot), stress or low mood, diet, "
                 "low activity, too much caffeine or alcohol, and medical causes like low iron (anaemia), thyroid problems, low vitamin D or B12, or diabetes.")],
        serious=("See a doctor if it's lasted more than a few weeks, it's affecting your daily life, or comes with weight loss, breathlessness, feeling low, heavy periods, snoring or stopping breathing at night, "
                 "or other new symptoms. A simple blood test (iron, thyroid, vitamin D and B12, blood sugar) often finds the cause."),
        help=("Things worth trying alongside seeing a doctor:\n\n1. **Regular sleep times**, even at weekends, and no screens in the last hour.\n2. **Move every day**: it sounds backwards, but activity boosts energy.\n"
              "3. **Eat regularly** with enough protein and iron, and drink water.\n4. **Cut down caffeine and alcohol**, especially later in the day.\n5. **Daylight in the morning.**\n"
              "6. **Notice stress and mood**: low mood very often shows up as tiredness first.\n\nIf you snore or wake unrefreshed, mention it to a doctor: sleep apnoea is common and treatable."),
    ),
    dict(
        name='printer_wifi',
        stmt=r"\bprinter (?:won'?t|doesn'?t|will not|isn'?t|keeps|is not) (?:connect|connecting|print|printing|work|working|showing up|going offline|dropping)\b|\bprinter (?:is )?offline\b",
        react=("Printers are famously fiddly. Did it work before on this wifi, and is it a new printer or a new router?"),
        causes=[(r"\bhp\b|canon|epson|brother|samsung|lexmark",
                 "The manufacturer's own app is usually the easiest route: HP Smart, Canon PRINT, Epson Smart Panel or Brother iPrint&Scan can find the printer and walk you through connecting it.")],
        serious=None,
        help=("Things to try, in order:\n\n1. **Restart everything**: the printer, the router and your computer or phone.\n2. **Check it's on the same network** (and the 2.4 GHz band: many printers can't use 5 GHz).\n"
              "3. **Re-run wifi setup** from the printer's own menu or the manufacturer's app (for HP, the HP Smart app); use the wireless setup wizard or WPS button on the router.\n"
              "4. **Move it closer to the router** for setup.\n5. **Remove and re-add the printer** on your computer.\n6. **Update the printer's firmware** and drivers.\n\n"
              "If it still won't connect, a USB cable is a reliable fallback while you troubleshoot."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 26
PROBLEMS += [
    dict(
        name='kid_visit',
        stmt=r"\b(?:nephew|niece|grandson|granddaughter|grandkids|grandchildren|godson|goddaughter|friend'?s (?:son|daughter|kids))(?: is| are)? (?:coming to stay|staying with (?:us|me)|visiting|coming over|coming for)\b",
        react=("How lovely! How old is he, and is he more of an outdoors, sporty kid or into games, making things and screens?"),
        causes=[(r"\b(?:[5-9]|1[0-2]|five|six|seven|eight|nine|ten|eleven|twelve)\b",
                 "That's a great age: old enough for proper days out, young enough to love doing things with adults.")],
        serious=None,
        help=("Ideas for a week with a 9-year-old:\n\n- **Days out**: a farm park, zoo or aquarium, a science or natural history museum (often free), a castle, or a trampoline or climbing centre.\n"
              "- **Outdoors**: a bike ride, a long walk with a picnic and a scavenger hunt, rock pooling or a beach, a local park with a big playground, mini golf.\n"
              "- **At home**: baking together (pizza or cupcakes), a den or blanket fort, board and card games, a film night with popcorn, Lego challenges, a simple science experiment.\n"
              "- **Make something**: a bird feeder, a comic, a cardboard marble run, or a short video on your phone.\n- **Rainy days**: swimming, bowling, the cinema or a library.\n\n"
              "Mix one bigger outing with quieter days, ask his parents about any favourites, and let him choose one activity himself: that's often the highlight."),
    ),
    dict(
        name='remember_names',
        stmt=r"\b(?:terrible|bad|awful|rubbish|hopeless) (?:at|with) (?:remembering )?names\b|\b(?:forget|can'?t remember) (?:people'?s )?names\b",
        react=("Very common, and very fixable: most people who are 'bad at names' just never transferred the name into memory in the first place. A few habits make a big difference."),
        causes=[],
        serious=None,
        help=("Tricks for remembering names:\n\n1. **Really listen when you hear it**: pause your own thoughts for that second.\n2. **Say it back straight away**: \"Nice to meet you, Priya.\"\n"
              "3. **Use it once more** in the conversation, naturally.\n4. **Link it to something**: a vivid image, someone you know with the same name, or a feature (\"Bob with the bow tie\").\n"
              "5. **Write it down afterwards**: a note in your phone with where you met.\n6. **Ask again quickly if you missed it**: \"Sorry, I didn't catch your name\" is fine in the first minute.\n\n"
              "And if you forget later, honesty is fine: \"I'm so sorry, remind me of your name?\" Most people have done the same."),
    ),
    dict(
        name='fridge_smell',
        stmt=r"\b(?:fridge|refrigerator|freezer) (?:smells|stinks|has a smell|reeks)\b|\bsmell(?:y| in the) fridge\b",
        react=("Annoying! Fridge smells usually come from something hidden going off, a dirty drip tray or drain hole, or smells soaking into seals and shelves. Have you cleaned it already?"),
        causes=[(r"cleaned|wiped|washed|emptied",
                 "If it still smells after cleaning, the culprit is usually somewhere you can't see: the drain hole at the back, the drip tray underneath, or the door seals.")],
        serious=None,
        help=("If it still smells after cleaning:\n\n1. **Clear the drain hole** at the back (a small hole above the salad drawer): flush it with warm water and a little bicarbonate of soda using a pipe cleaner or cotton bud.\n"
              "2. **Check the drip tray** under the fridge (behind the kickplate at the bottom): it can collect stale water.\n3. **Clean the door seals** with warm soapy water and an old toothbrush.\n"
              "4. **Wash the drawers and shelves** with bicarbonate of soda in warm water, and dry them fully.\n5. **Leave an open tub of bicarbonate of soda** (or coffee grounds or activated charcoal) inside to absorb smells.\n"
              "6. **Check the temperature** is 3 to 5 C: warmer fridges spoil food faster.\n\nIf there's a chemical or burning smell, that's different: unplug it and get it checked."),
    ),
    dict(
        name='speeding_ticket',
        stmt=r"\b(?:speeding (?:ticket|fine|offence|notice)|caught speeding|speed camera|notice of intended prosecution|nip)\b",
        react=("Annoying, but very common. Where are you (country or region), and how fast were you going over the limit? That decides what usually happens."),
        causes=[(r"\b(?:3[1-9]|4\d|5\d|6\d|7\d|8\d) in (?:a |the )?(?:20|30|40|50|60|70)\b|\b\d+ (?:over|above)",
                 "That's a small margin over the limit, which in many places means the lowest band: usually a fixed fine and penalty points, or the offer of a speed awareness course.")],
        serious=None,
        help=("What usually happens (UK example; rules differ by country):\n\n1. **A Notice of Intended Prosecution** arrives within 14 days, asking who was driving: you must reply within 28 days, or it becomes a separate, more serious offence.\n"
              "2. **For a small margin** (like 36 in a 30), you're often offered a **speed awareness course** (no points, a fee, a few hours online or in person) if you haven't done one in the last three years.\n"
              "3. **Otherwise, a fixed penalty**: typically a fine of about 100 pounds and **3 penalty points**.\n4. **Much higher speeds** go to court, with bigger fines, more points or a ban.\n\n"
              "Don't ignore the letters. New drivers (within 2 years of passing in the UK) should know that 6 points means losing the licence. Tell your insurer if they ask about convictions."),
    ),
    dict(
        name='wfh_focus',
        stmt=r"\b(?:can'?t|cannot|struggle to|hard to) (?:focus|concentrate|get anything done|stay focused)\b.{0,30}\b(?:working from home|at home|from home|wfh)\b|\bwfh\b.{0,30}\b(?:focus|distract)",
        react=("Very common: home is full of distractions and nothing marks the start or end of work. What pulls you away most: your phone, chores, people at home, or just drifting?"),
        causes=[(r"phone|checking|instagram|tiktok|social media|youtube|news|notifications",
                 "The phone is the biggest focus-killer for most people: every check costs minutes of attention to get back into the task. Putting it out of reach works better than willpower.")],
        serious=None,
        help=("How to concentrate working from home:\n\n1. **Phone out of the room** (or in a drawer, on silent), and use focus mode on your computer.\n"
              "2. **Work in focused blocks**: 25 to 50 minutes on one task, then a 5 to 10 minute break (the Pomodoro method).\n3. **A dedicated workspace**, even a corner, used only for work.\n"
              "4. **Start and end rituals**: a short walk before work as a fake commute, and a fixed finish time.\n5. **Plan tomorrow's top three tasks** the night before.\n"
              "6. **Block distracting sites** during work hours with a browser extension.\n7. **Get dressed and eat lunch away from the desk.**"),
    ),
    dict(
        name='sleepover',
        stmt=r"\b(?:sleepover|slumber party|pyjama party)\b",
        react=("Fun! How many are coming and how old are they? That shapes the plan."),
        causes=[(r"\b(?:eight|six|seven|ten|\d+) (?:girls|boys|kids|children|friends)\b|\b(?:ten|eleven|twelve|1[0-3])\b",
                 "With a group that size and age, a loose plan with a couple of activities, food they can help make, and a film keeps it fun without chaos.")],
        serious=None,
        help=("Sleepover ideas for 11-year-olds:\n\n- **Make-your-own pizzas** or a DIY dessert bar (ice-cream sundaes, decorating cupcakes).\n- **Pamper station**: face masks, nail painting, friendship bracelets.\n"
              "- **Games**: charades, Just Dance or karaoke, truth or dare (with rules), a scavenger hunt, Murder in the Dark, or a TikTok dance challenge.\n"
              "- **Crafts**: decorating pillowcases with fabric pens, or making a photo booth with props.\n- **Film and popcorn** in a blanket fort once energy drops.\n\n"
              "Practical bits: check allergies, agree a lights-out time (and expect it to be ignored a bit), plan breakfast (pancakes), and set a pickup time."),
    ),
    dict(
        name='cracked_tooth',
        stmt=r"\b(?:cracked|chipped|broken|broke) (?:a |my )?(?:tooth|teeth|filling|crown)\b|\btooth (?:is |feels )?(?:cracked|chipped|broken)\b",
        react=("Sorry, that's no fun. A cracked tooth should be seen by a dentist, even if it doesn't hurt much: cracks can spread or let infection in. Does it hurt, and is any of it missing?"),
        causes=[(r"hurts? when (?:i )?(?:bite|chew|eat)|pain when (?:biting|chewing)|sensitive|hot|cold",
                 "Pain when biting is typical of a crack: the pressure flexes the tooth. Chew on the other side until you're seen.")],
        serious=("It's usually not an emergency, but book an appointment soon (in the next few days). **Get urgent care** for swelling in your face or jaw, a fever, severe pain painkillers don't control, "
                 "bleeding that won't stop, or a tooth knocked out (put it back in or keep it in milk, and get seen within an hour)."),
        help=("Until you see the dentist: chew on the other side, avoid very hot, cold, hard or sticky food, rinse with warm salt water, use simple painkillers if needed, and cover a sharp edge with sugar-free gum or dental wax from a pharmacy."),
    ),
    dict(
        name='energy_efficiency',
        stmt=r"\b(?:make|making) (?:our|my|the) (?:home|house|flat) (?:more )?(?:energy.efficient|efficient|warmer|greener)\b|\benergy.efficien(?:t|cy)\b.{0,30}\b(?:home|house)\b",
        react=("Good project: it saves money and makes the house more comfortable. How old is the house, and what heating do you have?"),
        causes=[(r"victorian|old|period|edwardian|georgian|solid walls?|listed|terrace",
                 "Old houses like Victorian ones usually have solid walls, draughty sash windows and suspended timber floors, so draught-proofing and loft insulation give the biggest wins for the money; "
                 "wall insulation needs care, because old walls need to breathe.")],
        serious=None,
        help=("Where to start, roughly in order of value for money:\n\n1. **Draught-proofing**: doors, sash windows, letterboxes, floorboard gaps and unused chimneys (a chimney balloon). Cheap and very effective.\n"
              "2. **Loft insulation** to about 270 mm.\n3. **Heating controls**: a smart thermostat, thermostatic radiator valves, and a boiler service.\n"
              "4. **Thick curtains or secondary glazing** for single-glazed sash windows (often allowed where replacement windows aren't).\n"
              "5. **Floor insulation** under suspended timber floors.\n6. **Bigger projects later**: internal or external wall insulation (using breathable materials on old walls), and a heat pump once the house holds heat well.\n\n"
              "An energy assessment (in the UK, an EPC) shows what's worth doing, and check for local grants."),
    ),
    dict(
        name='relocation',
        stmt=r"\b(?:offered|got|been offered) (?:a |the )?(?:promotion|job|role|position)\b.{0,50}\b(?:mov(?:e|ing)|relocat\w*) (?:to )?(?:another |a new |a different )?(?:city|country|town|abroad|area)\b|\brelocat(?:e|ing|ion) for (?:work|a job|a promotion)\b",
        react=("Congratulations on the offer! A move like that affects the whole household, so it's a joint decision. How does your partner feel about it?"),
        causes=[(r"partner|husband|wife|girlfriend|boyfriend|spouse|kids|children|family",
                 "That's the heart of it: a move works best when both careers and lives are weighed, not just the promotion. It helps to look at what each of you would gain and give up.")],
        serious=None,
        help=("How to decide together:\n\n1. **Each write down** what you'd gain and lose: career, money, friends, family, schools, lifestyle.\n"
              "2. **Look at your partner's options** in the new city honestly: job market, remote work, a transfer.\n3. **Do the money**: salary versus cost of living and moving costs; and whether one of you might be without income for a while.\n"
              "4. **Explore alternatives**: could you start remotely, delay, commute for a trial period, or negotiate relocation support?\n"
              "5. **Visit the city together** and imagine a normal week there.\n6. **Agree a review point**: \"Two years, then we reassess.\"\n\n"
              "The best decisions here feel fair to both of you, even if one person gives up more for now."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 27
PROBLEMS += [
    dict(
        name='dog_for_flat',
        stmt=r"\b(?:wants?|getting|get|thinking (?:of|about) getting) (?:a )?(?:dog|puppy)\b.{0,40}\b(?:flat|apartment|small (?:house|home|place))\b|\b(?:dog|breed) (?:for|suit(?:s|able for)?) (?:a )?(?:flat|apartment)\b",
        react=("Lots of dogs live happily in flats: it's more about the dog's energy and how much time you have than the size of your home. How much time could you give to walks each day?"),
        causes=[(r"flat|apartment|no garden|small place",
                 "A flat can work well with the right breed and routine: daily walks matter far more than a garden. The trickier parts are toilet trips (stairs, lifts) and noise for neighbours.")],
        serious=None,
        help=("Breeds that often suit flat living (always meet the individual dog; temperament varies):\n\n- **Cavalier King Charles spaniel**: gentle, adaptable, good with children.\n"
              "- **Bichon frise** or **toy/miniature poodle**: small, low-shedding, friendly.\n- **French bulldog** or **pug**: low exercise needs (but prone to breathing problems; choose a health-tested breeder).\n"
              "- **Shih tzu** or **Havanese**: calm companions.\n- **Greyhound or whippet (retired racers)**: surprisingly calm 'couch potatoes' indoors, needing a couple of good walks a day.\n\n"
              "Usually harder in flats: high-energy working breeds (collies, huskies, spaniels) and vocal breeds. A rescue adult dog with a known temperament is often easier than a puppy. "
              "Check your lease allows pets, and think about who walks the dog when your son is at school."),
    ),
    dict(
        name='quit_smoking',
        stmt=r"\b(?:quit|stop|give up|giving up|quitting|stopping) (?:smoking|cigarettes|vaping|the cigs)\b",
        react=("That's one of the best things you can do for your health. Have you tried before, and what made it hard?"),
        causes=[(r"tried before|failed|relapsed|started again|went back|couldn'?t|never managed",
                 "Most people need several attempts before they quit for good: each try teaches you your triggers. A previous slip isn't failure, it's practice.")],
        serious=None,
        help=("What actually works (the evidence is strong here):\n\n1. **Combine support and medication**: people who use a free stop-smoking service plus nicotine replacement or a prescribed medicine are about three times more likely to succeed than willpower alone.\n"
              "2. **Use enough nicotine replacement**: a patch plus a fast-acting form (gum, spray, lozenge) for cravings works better than one alone. Vaping is also an effective quitting aid for many smokers.\n"
              "3. **Ask a doctor or pharmacist about prescription medicines** like varenicline (Champix) or cytisine where available.\n"
              "4. **Set a quit date** and get rid of all cigarettes, lighters and ashtrays.\n5. **Plan for triggers**: coffee, alcohol, stress, after meals. Change the routine around them.\n"
              "6. **Ride out cravings**: they peak and pass in a few minutes; drink water, walk, breathe slowly.\n\nIf you slip, don't give up: just restart the next day. Every attempt makes the next more likely to stick."),
    ),
    dict(
        name='first_period',
        stmt=r"\b(?:daughter|girl|she)(?:'s| has| just)? (?:had |got |started )?(?:her )?first period\b|\bstarted (?:her )?periods?\b",
        react=("That's a big moment for her, and it's lovely that she has you. How is she feeling about it?"),
        causes=[(r"embarrass\w*|shy|upset|scared|worried|awkward|private",
                 "Feeling embarrassed is completely normal at that age. A calm, matter-of-fact approach from you tells her it's a normal, healthy part of growing up, nothing to be ashamed of.")],
        serious=("See a doctor if her periods are extremely painful (missing school), very heavy (soaking a pad every hour), last more than about a week, or she feels faint; and if periods start before age 8."),
        help=("How to support her:\n\n1. **Keep it calm and positive**: \"It's completely normal and healthy, and every woman goes through it.\" Let her know she can ask you anything.\n"
              "2. **Make a period kit together**: pads (easiest to start with), a spare pair of pants, and wipes, in a small pouch for her school bag.\n"
              "3. **Show her the options** over time: pads, period pants, and later tampons or a cup if she wants.\n4. **Help with pain**: a hot water bottle, gentle exercise, and children's ibuprofen or paracetamol at the right dose.\n"
              "5. **Respect her privacy**: ask before telling anyone else, including dad or siblings.\n6. **Let the school know** if she'd like, so she can leave class if needed.\n\nA short, friendly book about puberty for girls her age can also help her feel prepared."),
    ),
    dict(
        name='car_battery_drain',
        stmt=r"\bcar battery (?:keeps|is always|kept|keeps going|keeps running) (?:dying|flat|draining|going flat|running flat|dead)\b|\bbattery keeps (?:dying|going flat) (?:in|on) (?:my|the) car\b",
        react=("Annoying! When a battery keeps going flat, it's either the battery itself, the charging system, or something draining it while the car's parked. How old is the battery, and how often do you drive?"),
        causes=[(r"(?:only |just )?(?:one|two|1|2|three|3) years? old|new battery|fairly new",
                 "If the battery is fairly new, a drain or a charging problem is more likely: something staying on while parked, or the alternator not charging properly.")],
        serious=None,
        help=("Common causes of a battery that keeps dying:\n\n1. **Short trips**: lots of short journeys never recharge the battery fully. A longer drive (30 minutes plus) once or twice a week helps.\n"
              "2. **Something left on**: an interior or boot light, a phone charger or dashcam plugged in, or the glovebox light.\n3. **A parasitic drain**: a fault (often an alarm, stereo or module that doesn't sleep) draining power overnight.\n"
              "4. **The alternator**: if it isn't charging properly, the battery runs down while driving; dimming lights are a clue.\n5. **Corroded or loose terminals.**\n\n"
              "A garage or parts shop can test the battery, alternator output and parasitic drain quickly (often free). Meanwhile, a battery charger or maintainer keeps it topped up."),
    ),
    dict(
        name='dandruff',
        stmt=r"\b(?:itchy|flaky|dry) scalp\b|\bdandruff\b|\bflakes? (?:in|on) my (?:hair|scalp)\b",
        react=("Very common, and usually easy to treat. Is it mostly white flakes and itching, or is the scalp also red, sore or greasy?"),
        causes=[(r"flakes?|flaky|white bits",
                 "Itching with flakes is most often dandruff (seborrhoeic dermatitis), linked to a common yeast on the scalp. Medicated shampoos usually clear it within a few weeks.")],
        serious=("See a doctor or pharmacist if it doesn't improve after a month of medicated shampoo, the scalp is very red, sore, weeping or crusty, there are thick silvery patches (possible psoriasis), or you're losing hair in patches."),
        help=("What helps an itchy, flaky scalp:\n\n1. **A medicated anti-dandruff shampoo**: ketoconazole (like Nizoral), selenium sulphide, zinc pyrithione (Head & Shoulders) or coal tar. "
              "Leave it on for 5 minutes before rinsing, and use it two or three times a week.\n2. **Rotate between two types** if one stops working.\n"
              "3. **Wash regularly**: oil build-up feeds the yeast.\n4. **Avoid harsh products** and very hot water.\n\nMost people see a clear improvement in two to four weeks; keep using it once a week to stop it coming back."),
    ),
    dict(
        name='move_abroad_kids',
        stmt=r"\b(?:moving|relocating|emigrating|move|relocate) (?:abroad|overseas|to another country|to (?:a new|another) country)\b.{0,20}\b(?:with (?:the |our |my )?(?:kids|children|family|son|daughter))\b|\bmoving abroad with (?:kids|children)\b",
        react=("A huge adventure for the whole family. How are the kids feeling about it, and do they speak the language there?"),
        causes=[(r"\b(?:[3-9]|1[0-6])\b(?: and \d+)?|toddler|teen",
                 "Children of those ages usually adapt well, younger ones especially, though there's often a dip after the excitement wears off. Keeping familiar things and routines helps most.")],
        serious=None,
        help=("How to help kids adjust to a move abroad:\n\n1. **Involve them early**: show them photos and videos of the new home, school and area; let them choose something for their new room.\n"
              "2. **Keep familiar things**: favourite toys, bedding, routines and family rituals.\n3. **Prepare for goodbyes**: a leaving party, and plan video calls with friends and family.\n"
              "4. **Language**: start learning together before you go, and ask the new school about language support.\n5. **Get them into activities quickly** (sports clubs, scouts, music), where friendships form.\n"
              "6. **Expect a dip** after the honeymoon period: tears and homesickness at around 1 to 3 months are normal. Listen and reassure.\n\n"
              "Children usually settle within six months to a year, and many later see it as one of the best things that happened to them."),
    ),
    dict(
        name='finish_writing',
        stmt=r"\b(?:write|writing|finish) (?:a |my )?(?:novel|book|memoir|screenplay|thesis|dissertation)\b|\bnever finish (?:anything|projects|what i start)\b",
        react=("Lovely goal! What kind of book is it, and how far have you got?"),
        causes=[(r"never finish|don'?t finish|give up|lose interest|stall|stuck|abandon",
                 "That's the most common block for writers: the excitement of starting fades in the messy middle. The fix is a small, steady habit and permission to write a bad first draft.")],
        serious=None,
        help=("How to keep going with a novel:\n\n1. **Write a little every day**: 300 to 500 words, or 20 minutes, at the same time. Consistency beats inspiration.\n"
              "2. **Allow a terrible first draft**: don't edit as you go. Finish first, fix later.\n3. **Know roughly where it's going**: a one-page outline or a list of key scenes stops the middle from stalling.\n"
              "4. **Track progress visibly**: a word-count chart or a calendar you tick off.\n5. **Stop mid-sentence** each day, so it's easy to start tomorrow.\n"
              "6. **Get accountability**: a writing group, a friend to send pages to, or NaNoWriMo-style challenges.\n\nAt 500 words a day, a full first draft takes about six months."),
    ),
    dict(
        name='after_hours_email',
        stmt=r"\b(?:boss|manager|work|colleagues?)(?: keeps| always)? (?:emails?|messages?|texts?|calls?|contacts?) me (?:late at night|at night|after hours|on (?:the )?weekends?|on holiday|in the evening|at 10pm|at midnight)\b",
        react=("That's draining, and very common. Do you know if they expect a reply then, or is it just when they happen to work?"),
        causes=[(r"have to reply|feel (?:i have|like i have|i must|obliged)|pressure|expected|reply straight away",
                 "Many people feel that pressure, but often the sender doesn't expect a reply until the next working day. It's worth finding out rather than assuming.")],
        serious=None,
        help=("Usually, no: unless it's in your contract or your role is on-call, you're generally not expected to reply outside working hours, and in some countries there's a legal 'right to disconnect'. What helps:\n\n"
              "1. **Ask directly**: \"When you email in the evening, do you need a reply then, or is the next morning fine?\" Most managers say the morning is fine.\n"
              "2. **Set notifications**: turn off work email after a set time, or use scheduled 'do not disturb'.\n3. **Reply first thing** the next morning, so it's clear you're on top of it.\n"
              "4. **Add your hours** to your email signature if it helps.\n\nIf you're expected to be available constantly, that's a workload conversation worth having with your manager or HR."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 28
PROBLEMS += [
    dict(
        name='friend_grief',
        stmt=r"\b(?:my )?(?:best )?(?:friend|colleague|neighbou?r|sister|brother|cousin|partner|boss)(?:'s| has lost (?:her|his|their)) (?:dog|cat|pet|mum|mom|dad|mother|father|husband|wife|partner|baby|son|daughter|brother|sister|grandma|grandad)(?: just| has)? (?:died|passed away|passed|was put down|was put to sleep)?\b(?=.*\b(?:died|passed|put down|put to sleep|lost)\b)",
        react=("I'm sorry, that's so sad, and it's kind of you to want to help. How close are you, and how is she doing?"),
        causes=[(r"devastated|heartbroken|in pieces|not coping|crying|really upset|struggling",
                 "That's completely understandable: losing a pet can hurt as much as losing a person, because they're part of every day. Feeling devastated is a normal part of grief.")],
        serious=None,
        help=("Ways to support a grieving friend:\n\n1. **Reach out and say something simple**: \"I'm so sorry about Max. I know how much you loved him.\" Using the pet's name means a lot.\n"
              "2. **Listen, and let her talk** about him: memories, the last days, how she's feeling. Don't rush her or compare losses.\n"
              "3. **Offer something specific**: bring food, go for a walk together, help with practical things.\n"
              "4. **A small gesture**: a card, a photo frame with a picture of him, a plant, or a donation to an animal charity in his name.\n"
              "5. **Avoid** \"It was just a dog\" or \"You can get another one\".\n6. **Check in again** in a week or two, when others have moved on.\n\n"
              "Pet loss support lines exist too, if she'd like to talk to someone who understands."),
    ),
    dict(
        name='scared_dark',
        stmt=r"\b(?:son|daughter|kid|child|toddler|boy|girl)(?:'s| is)? (?:scared|afraid|frightened|terrified) of the dark\b|\bscared of the dark\b",
        react=("Very common at that age: as imagination grows, the dark becomes a place for monsters. It usually passes with time and reassurance. How old is he?"),
        causes=[(r"\b(?:[3-9]|three|four|five|six|seven|eight|nine)\b",
                 "That's exactly the peak age for fears of the dark: it's a normal stage of development, not a sign anything's wrong.")],
        serious=None,
        help=("How to help a child scared of the dark:\n\n1. **Take the fear seriously** but stay calm and confident: \"I know it feels scary. You're safe, and I'm close by.\"\n"
              "2. **A night light** or a dim lamp, and leaving the door ajar, are completely fine.\n3. **A calm bedtime routine**: bath, story, cuddle, same order every night; avoid scary shows before bed.\n"
              "4. **Give him some control**: a torch by the bed, or choosing a soft toy 'guard'.\n5. **Play in the dark** in the day: torch games, hide and seek with the lights low, so the dark becomes fun.\n"
              "6. **Praise bravery** in the morning.\n\nAvoid 'monster spray' if it suggests monsters are real; reassurance that he's safe works better."),
    ),
    dict(
        name='marathon_training',
        stmt=r"\b(?:run|running|do|doing|train(?:ing)? for) (?:my )?(?:first )?(?:full )?marathon (?:next year|this year|in \d{4}|one day|someday)\b|\b(?:first|full) marathon\b",
        react=("Brilliant goal! A marathon is a big step up. What's your running background, and do you have a race date in mind?"),
        causes=[(r"half marathons?|halves|10ks?|been running for|run (?:3|4|5|three|four|five) times",
                 "With a few half marathons behind you, you have a solid base: a marathon is very achievable with a proper build-up.")],
        serious=None,
        help=("How long to train:\n\n- **With a half-marathon base**: a 16 to 20 week marathon plan is typical.\n- **From a beginner base**: allow 6 to 12 months to build up gradually first.\n\n"
              "What a plan includes: 4 runs a week, mostly at an easy, conversational pace; one long run each week building to about 30 to 32 km (18 to 20 miles) three or four weeks before race day; "
              "one session of tempo or intervals; and a 2 to 3 week taper before the race.\n\nAlso: practise race-day fuelling (gels, drinks) on long runs, add strength work twice a week, "
              "increase mileage by no more than about 10 percent a week, and get good shoes. Free plans from sources like Hal Higdon or race websites are a great place to start."),
    ),
    dict(
        name='partner_bill',
        stmt=r"\b(?:partner|husband|wife|boyfriend|girlfriend|flatmate)(?: has)? (?:forgot|forgotten|didn'?t|never|missed) (?:to )?(?:pay|paying) (?:the )?(?:electricity|gas|water|phone|internet|council tax|credit card|rent|energy)? ?(?:bill|bills|rent|payment)\b",
        react=("Annoying, especially when it costs money. Is this a one-off, or part of a pattern of bills being forgotten?"),
        causes=[(r"late fee|fine|charge|penalty|interest",
                 "A late fee makes it sting, but it's also a good, concrete reason to set up a system so it can't happen again, which is more useful than who forgot.")],
        serious=None,
        help=("How to bring it up without a fight:\n\n1. **Pick a calm moment**, not when the late-fee letter arrives.\n2. **Focus on the system, not blame**: \"That late fee was annoying. Can we set things up so neither of us has to remember?\"\n"
              "3. **Automate it**: direct debits for every regular bill, from a joint bills account if you have one.\n4. **Agree who owns what**: if one person handles the bills, use calendar reminders and a shared list.\n"
              "5. **A quick monthly money check-in** to spot anything coming up.\n\nAsking the company once to waive a first late fee often works too."),
    ),
    dict(
        name='electric_shower',
        stmt=r"\b(?:electric )?shower (?:has |is )?(?:really |very |so )?(?:low pressure|weak|a trickle|not hot|lukewarm|cold)\b|\blow (?:water )?pressure in (?:the|my) shower\b",
        react=("Annoying! What type of shower is it: an electric one (with its own unit on the wall), a mixer, or a power shower?"),
        causes=[(r"electric shower",
                 "With an electric shower, the flow is limited because it heats cold mains water as it passes: higher temperature means lower flow. Weak flow is often also limescale in the head or hose, or a worn unit.")],
        serious=("If an electric shower trips the electrics, smells of burning, or the unit shows scorch marks or leaks, turn it off at the isolating switch and get an electrician."),
        help=("Ways to improve it:\n\n1. **Descale the shower head**: soak it in white vinegar for a few hours, then scrub the nozzles. Often makes a big difference.\n"
              "2. **Check the hose** for kinks or limescale, and replace it if it's old.\n3. **Turn the temperature down a little** (electric showers trade heat for flow); in summer the flow is usually better.\n"
              "4. **Check the stopcock** is fully open.\n5. **Try a low-flow, high-pressure 'eco' shower head** designed for low pressure.\n"
              "6. **Older electric showers** (over 10 years) lose performance: a new, higher-kW unit (9.5 to 10.8 kW) gives a stronger flow, fitted by an electrician."),
    ),
    dict(
        name='solo_travel',
        stmt=r"\b(?:first |)solo (?:trip|travel|holiday|travelling|traveling|adventure)\b|\btravel(?:l?ing)? (?:alone|on my own|by myself)\b",
        react=("Exciting! Solo travel is one of the best ways to see a place. Where are you going, and for how long?"),
        causes=[(r"japan",
                 "Japan is one of the best countries for a first solo trip: very safe, with excellent public transport, clean, and easy to navigate even without Japanese."),
                (r"portugal|iceland|new zealand|denmark|ireland|scotland|canada",
                 "That's a great, safe choice for a first solo trip.")],
        serious=None,
        help=("Japan is widely regarded as one of the safest countries in the world for women travelling alone: low crime, busy public places at night, and helpful people. Sensible precautions still apply:\n\n"
              "- **Women-only carriages** exist on some trains at rush hour.\n- **Stay in well-reviewed hotels or hostels** (many have female-only dorms or floors).\n"
              "- **Share your itinerary** with someone at home, and keep your phone charged; get a SIM or pocket wifi.\n- **Watch your drinks** in nightlife areas, as anywhere, and be wary of touts in areas like Roppongi or Kabukicho.\n"
              "- **Get travel insurance**, and save your embassy's number.\n\nFor two weeks: the classic route is Tokyo, then Hakone or Mount Fuji, Kyoto (with a day in Nara), Osaka, and maybe Hiroshima; a JR Pass or regional passes can save money."),
    ),
    dict(
        name='bottle_refusal',
        stmt=r"\b(?:baby|she|he)(?: won'?t| doesn'?t| refuses to| will not)? (?:take|taking) a bottle\b|\b(?:can'?t|cannot) get (?:my |the )?baby to take a bottle\b|\bbottle refusal\b",
        react=("Very common with breastfed babies, and frustrating when you need it to work. How old is she, and is it breast milk or formula in the bottle?"),
        causes=[(r"breastfed|breast ?fed|breastfeeding|nursing|\b[3-9] months\b|four months|five months|six months",
                 "Breastfed babies often refuse bottles at around 3 to 6 months: they know exactly what they prefer. It usually takes patience and trying a few things.")],
        serious=("Talk to your health visitor or doctor if she's not feeding well overall, has fewer wet nappies, isn't gaining weight, or seems unwell."),
        help=("Tips for a baby who won't take a bottle:\n\n1. **Someone else gives it**, ideally with mum out of the room (or the house): babies may refuse a bottle when they can smell breast milk on mum.\n"
              "2. **Try when she's sleepy or only a little hungry**, not ravenous and upset.\n3. **Try different teats**: slow-flow, wide breast-like shapes, and different brands.\n"
              "4. **Warm the milk** to body temperature, and the teat too.\n5. **Different positions**: more upright, or facing outward, or while walking or rocking.\n6. **Let her lead**: touch the teat to her lips and let her draw it in.\n"
              "7. **Try a cup**: some babies of this age take milk from an open cup or sippy cup instead.\n\nKeep sessions short and calm, and try again later rather than forcing it."),
    ),
    dict(
        name='winter_blues',
        stmt=r"\b(?:feeling|felt|been feeling|feel) (?:down|low|depressed|sad|flat)\b.{0,40}\b(?:clocks? went back|winter|dark (?:evenings|mornings)|darker|since (?:october|november|autumn))\b|\bseasonal affective\b|\bwinter blues\b|\bsad lamp\b",
        react=("That's really common: the darker months affect a lot of people's mood and energy. Has it been like this other winters too?"),
        causes=[(r"dark when|no daylight|don'?t see daylight|leave work in the dark|clocks|winter",
                 "Getting little daylight is a big factor: light helps set your body clock and mood. It's very common to feel lower when the days get short.")],
        serious=("It could well be seasonal affective disorder (SAD), which is common and very treatable. See a doctor if it's affecting your daily life, lasts more than a couple of weeks, "
                 "or you feel hopeless; and urgently if you have thoughts of harming yourself."),
        help=("It could be seasonal: low mood that starts in autumn or winter and lifts in spring is called seasonal affective disorder (SAD), and milder 'winter blues' are very common. What helps:\n\n"
              "1. **Get daylight**: a walk outside at lunchtime, even when cloudy, makes a real difference.\n2. **A light therapy lamp** (10,000 lux) for 20 to 30 minutes in the morning helps many people.\n"
              "3. **Move every day**, ideally outdoors.\n4. **Keep a regular sleep routine**, and resist hibernating.\n5. **Stay in touch with people**, even when you don't feel like it.\n\n"
              "If it's affecting your daily life, see a doctor: talking therapies and sometimes medication help a lot."),
    ),
    dict(
        name='christmas_families',
        stmt=r"\b(?:arguing|argue|fighting|disagree\w*|can'?t decide|deciding) (?:about|over|on) (?:where to (?:spend|have)|whose (?:family|parents)|which family)\b.{0,20}\b(?:christmas|holidays|thanksgiving|eid|easter|new year)\b|\b(?:christmas|thanksgiving|the holidays) with (?:which|whose) family\b",
        react=("One of the most common couple debates, especially when both families want you. Have you alternated in previous years?"),
        causes=[(r"both (?:our )?(?:families|sides|parents)|my family and (?:his|hers|theirs)|both want",
                 "When both families want you, the fairest answers are usually a clear rule you both agree on, so it isn't renegotiated every year.")],
        serious=None,
        help=("Ways couples often decide:\n\n1. **Alternate years**: one family for Christmas, the other the next year, and swap for New Year.\n"
              "2. **Split the day** if they live close: Christmas Eve or morning with one, Christmas dinner or Boxing Day with the other.\n"
              "3. **Host it yourselves** and invite both families (or whoever can come).\n4. **Consider who needs you most this year**: an elderly grandparent, a new baby, someone on their own.\n"
              "5. **Have your own Christmas** some years, especially once you have children.\n\nDecide together first, then tell both families as a united decision, early, and kindly."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 29
PROBLEMS += [
    dict(
        name='shaky_voice',
        stmt=r"\b(?:my )?voice (?:shakes|shaking|trembles|wobbles|goes shaky|cracks)\b|\bshaky voice\b",
        react=("Very common under pressure: adrenaline tightens the muscles around the voice, and shallow breathing makes it wobble. It's very fixable with breath and a bit of practice."),
        causes=[(r"senior|management|board|ceo|directors|big audience|important|executives",
                 "A high-stakes audience makes nerves stronger, but senior people mostly care about clarity and confidence in the content, not perfect delivery.")],
        serious=None,
        help=("How to sound more confident:\n\n1. **Breathe low and slow** before you start: in through the nose for 4, out for 6, a few times. Speak on the out-breath.\n"
              "2. **Slow down and pause**: nerves make us rush; pauses sound confident and steady the voice.\n3. **Warm up your voice** beforehand: hum, sigh out loud, read a paragraph aloud.\n"
              "4. **Know your first two sentences by heart**: the shake is worst at the start and settles once you're going.\n5. **Stand or sit tall** with feet grounded; relax your shoulders and jaw.\n"
              "6. **Keep water nearby**, and have a sip when you need a pause.\n7. **Rehearse out loud** two or three times, ideally to one person.\n\nMost listeners notice far less shake than you feel."),
    ),
    dict(
        name='hairballs',
        stmt=r"\bhairballs?\b",
        react=("Occasional hairballs are common, especially in long-haired cats who groom a lot. How often is she bringing them up?"),
        causes=[(r"long.haired|longhair|persian|maine coon|ragdoll|fluffy|norwegian",
                 "Long-haired cats swallow much more fur when grooming, so occasional hairballs (every week or two in shedding season) are normal for them.")],
        serious=("See the vet if she's retching often without bringing anything up, vomiting several times a week, off her food, lethargic, constipated, or has a swollen tummy: those can mean a blockage or another problem."),
        help=("Yes, occasional hairballs are normal, especially for a long-haired cat. To reduce them:\n\n1. **Brush her daily** (or every other day): the most effective step, as it removes loose fur before she swallows it.\n"
              "2. **A hairball-control diet or treats**: extra fibre helps fur pass through.\n3. **A hairball paste or gel** from the vet or pet shop, a few times a week.\n"
              "4. **Keep her hydrated**: wet food and a water fountain help.\n5. **Ask the groomer** about a summer trim if she's very fluffy."),
    ),
    dict(
        name='sign_language',
        stmt=r"\blearn(?:ing)? (?:british |american |)sign language\b|\blearn (?:bsl|asl)\b",
        react=("That's a lovely thing to do. What's prompting it, and which country are you in? Sign languages differ (British Sign Language and American Sign Language are completely different)."),
        causes=[(r"deaf|hard of hearing|colleague|friend|neighbour|family|child|son|daughter",
                 "Learning even the basics for someone in your life means a lot: it shows you want to communicate with them on their terms. Ask your colleague what they use, and whether they'd like to share some signs.")],
        serious=None,
        help=("Where to start:\n\n1. **Find out which sign language** your colleague uses (BSL in the UK, ASL in the US, and so on).\n2. **Learn fingerspelling first**: the alphabet lets you spell any word while you build vocabulary.\n"
              "3. **Free or cheap online courses and apps**: for example BSL Signbank or the British Sign online course, and Lifeprint (ASL); YouTube has good beginner lessons.\n"
              "4. **A local class or Level 1 qualification**, often run by colleges or deaf associations, gives proper practice and feedback.\n"
              "5. **Learn everyday signs** you'll actually use at work: hello, thank you, coffee, meeting, lunch, how are you.\n\nAnd ask your colleague: most people appreciate the effort and are happy to teach a few signs."),
    ),
    dict(
        name='teen_vaping',
        stmt=r"\b(?:son|daughter|teen|teenager|kid|child)(?: got)? (?:caught |has been |is |started |)(?:vaping|smoking|drinking|with a vape)\b",
        react=("That's worrying, and very common at that age. How have you found out about it, and how does he seem about it?"),
        causes=[(r"\b(?:1[2-7]|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b",
                 "At that age, vaping is often about fitting in, curiosity or stress, and nicotine addiction can set in quickly, so it's worth a calm, serious conversation rather than just a punishment.")],
        serious=None,
        help=("How to react:\n\n1. **Stay calm** and talk when you're both calm: shouting tends to push it underground.\n2. **Ask, then listen**: why does he vape, how often, where does he get them, and does he feel he could stop?\n"
              "3. **Share the facts without lecturing**: nicotine is highly addictive, especially for developing brains; illegal or unregulated vapes can contain harmful substances.\n"
              "4. **Set clear expectations** and consistent consequences, and work with the school's approach.\n5. **If he's hooked, help him quit**: talk to your doctor or a stop-smoking service, which can support teenagers.\n"
              "6. **Keep talking**: one conversation won't settle it; check in regularly and notice the good choices too."),
    ),
    dict(
        name='neighbour_extension',
        stmt=r"\b(?:neighbou?rs?|next door)(?: are| is)? (?:building|putting up|planning|applied for|getting) (?:an? )?(?:extension|loft conversion|conservatory|wall|fence|garage|annexe)\b|\bobject to (?:a |the |my neighbou?r'?s )?planning\b",
        react=("That can feel worrying, especially if it affects your home. Is it going through planning permission, or do you think it might be permitted development?"),
        causes=[(r"block (?:our |my )?(?:light|sun|view)|overshadow|loss of light|privacy|overlook",
                 "Loss of light and overshadowing are among the valid planning grounds for objection (a view on its own usually isn't). Note the times of day and rooms affected.")],
        serious=None,
        help=("Yes, if it needs planning permission you can usually comment or object (UK example; rules vary by country):\n\n1. **Check the council's planning portal** for the application, the drawings and the deadline for comments (often 21 days).\n"
              "2. **Object in writing on valid planning grounds**: loss of light, overshadowing, overlooking or loss of privacy, overbearing size, or harm to the character of the area. Loss of view or property value usually don't count.\n"
              "3. **Be specific**: which rooms and windows lose light, at what times.\n4. **Talk to the neighbours**: they may adjust the design.\n"
              "5. **If it's permitted development** (no application needed), check the size limits; some extensions still need a prior approval process where neighbours can comment.\n"
              "6. **Right to light** is a separate legal right for windows with long-established light; a surveyor or solicitor can advise if it's serious."),
    ),
    dict(
        name='christmas_budget',
        stmt=r"\b(?:always |)(?:overspend|over-spend|spend too much|go overboard) (?:at|on|over|for) christmas\b|\bchristmas budget\b|\bbroke (?:in|by) january\b",
        react=("Very common: Christmas spending creeps up through lots of small extras. Is it mostly gifts, food and drink, or going out?"),
        causes=[(r"broke|skint|january|credit card|overdraft|debt",
                 "Being broke in January usually means Christmas was paid for on credit or from January's money. Setting the budget early, and saving towards it monthly, breaks that cycle.")],
        serious=None,
        help=("How to budget for Christmas:\n\n1. **Set one total figure** you can afford without debt, then split it: gifts, food and drink, travel, going out, decorations.\n"
              "2. **Write a gift list** with a price next to each person, and stick to it.\n3. **Save monthly** towards it in a separate pot (even starting now helps).\n"
              "4. **Cut the list**: Secret Santa for adults, a family spending limit, or gifts only for children.\n5. **Plan the food** with a meal list, and share hosting costs.\n"
              "6. **Pay with cash or debit**, not credit, and track spending as you go.\n7. **Leave a buffer for January**: plan to be paid on time, with the essentials covered first."),
    ),
    dict(
        name='knee_click',
        stmt=r"\bknees? (?:click|clicks|crack|cracks|pop|pops|creak|creaks|grind|grinds)\b",
        react=("Very common, and usually harmless. Clicking or cracking knees without pain or swelling is usually gas bubbles or tendons moving over bone."),
        causes=[(r"doesn'?t hurt|no pain|painless|not painful|doesn'?t bother",
                 "Without pain, swelling or locking, it's almost always harmless: lots of people's joints click, and it isn't a sign of damage.")],
        serious=("No need to worry if it doesn't hurt. See a doctor or physio if clicking comes with pain, swelling, the knee locking or giving way, or it started after an injury."),
        help=("Painless clicking is normal and doesn't need treatment. Strengthening the muscles around the knee (squats, lunges, step-ups, glute work) can make it quieter and keeps the joint healthy. See a physio if pain, swelling or locking ever appear."),
    ),
    dict(
        name='first_office_job',
        stmt=r"\b(?:first|new) (?:office|desk|corporate|9 to 5|nine to five|graduate) job\b|\bstarting (?:a |my )?(?:new )?(?:office )?job (?:next|on|this)\b.{0,30}\bnervous\b",
        react=("Exciting, and completely normal to be nervous. What kind of role is it, and do you know who you'll be working with?"),
        causes=[(r"first office job|first job|never worked in an office|graduate",
                 "Everyone is new once, and nobody expects you to know everything in the first weeks: the main job at first is learning how things work and who's who.")],
        serious=None,
        help=("What to expect in a first office job:\n\n- **Week one is mostly setup**: IT accounts, training, meeting people and reading documents. It can feel slow; that's normal.\n"
              "- **Lots of new names and jargon**: keep a notebook, and ask what acronyms mean.\n- **Meetings and email etiquette**: be on time, keep emails short and clear, and reply within a day.\n"
              "- **Ask questions early**: it's expected, and people prefer it to mistakes.\n- **Find out how your manager likes to communicate** and what success looks like in your first three months.\n"
              "- **Unwritten rules**: dress code, lunch habits, how people use chat; watch and copy at first.\n\nIt usually takes two or three months to feel settled."),
    ),
    dict(
        name='veggie_child',
        stmt=r"\b(?:son|daughter|kid|child|teen|teenager)(?: wants| has decided| is going| wants to go| has gone)? (?:to (?:go|be|become) )?(?:vegetarian|vegan|veggie|plant.based)\b",
        react=("That's a common choice at that age, and it can be perfectly healthy with a bit of planning. Is it vegetarian (with eggs and dairy) or vegan?"),
        causes=[(r"\b(?:[8-9]|1[0-7]|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b",
                 "Growing children and teenagers can get everything they need on a vegetarian diet: the things to watch are protein, iron, B12, calcium and omega-3.")],
        serious=None,
        help=("Yes, she can get plenty of protein as a vegetarian. Good sources:\n\n- **Eggs, milk, yoghurt and cheese** (Greek yoghurt is especially high in protein).\n- **Beans, lentils and chickpeas**: in chilli, curry, soups and hummus.\n"
              "- **Tofu, tempeh, edamame and Quorn**.\n- **Nuts, seeds and peanut butter**.\n- **Wholegrains**: wholemeal bread, oats, quinoa.\n\n"
              "Also watch **iron** (lentils, beans, leafy greens, fortified cereals, with vitamin C to help absorption), **B12** (dairy, eggs, fortified foods), **calcium** and **omega-3** (walnuts, flaxseed). "
              "Including protein at every meal and involving her in planning makes it easy. If she goes vegan, talk to the GP or a dietitian about B12 and other supplements."),
    ),
    dict(
        name='wrong_email',
        stmt=r"\b(?:sent|emailed|forwarded|replied) (?:an |the |a )?(?:email|message|text|file) to the wrong (?:person|people|address|group|client)\b|\breply(?:-| )all\b.{0,20}\bmistake\b",
        react=("That sinking feeling! Act quickly, and calmly. Was it inside your organisation, or to someone outside?"),
        causes=[(r"confidential|personal data|sensitive|private|salary|medical|client data|customer data",
                 "With confidential information, it may be a data breach, so it's important to tell the right people at work straight away rather than hope it goes unnoticed. Acting fast and openly is what's looked on well.")],
        serious=None,
        help=("What to do now:\n\n1. **Try to recall it** if your email system allows (Outlook can within the organisation, Gmail has 'Undo send' for a few seconds).\n"
              "2. **Email the recipient straight away**: politely say it was sent in error, ask them to delete it without reading or sharing it, and to confirm they've done so.\n"
              "3. **Tell your manager and your data protection or IT team now**, if it contained personal or confidential data: there may be legal reporting duties (in the UK and EU, serious personal-data breaches must be reported within 72 hours).\n"
              "4. **Keep a record** of what was sent, to whom, and when.\n5. **Learn from it**: turn off address autocomplete for sensitive emails, or add a send delay.\n\n"
              "Owning a mistake quickly is almost always seen far better than it being discovered later."),
    ),
]

PROBLEMS += [
    dict(
        name='tantrums',
        stmt=r"\b(?:toddler|son|daughter|child|kid|little one)(?:'s)? (?:throws?|has|having|keeps having) (?:a |huge |massive |big )?(?:tantrums?|meltdowns?)\b|\btantrums? in (?:the )?(?:supermarket|shop|shops|public|car)\b",
        react=("Tantrums are exhausting, and almost every parent of a toddler has had the supermarket one. They peak between about 18 months and 4 years, when feelings are big and words are still small. How old is she?"),
        causes=[(r"\b(?:she|he|they)(?:'s| is| are) (?:one|two|three|four|1|2|3|4)\b|\b(?:one|two|three|four|1|2|3|4) (?:years? old|and a half)\b",
                 "At that age it's completely normal: she's not being naughty, she's overwhelmed. How you respond in the moment, and planning around triggers, makes a big difference.")],
        serious=("Mention it to your health visitor or doctor if tantrums are very frequent, very long (over 15 minutes regularly), involve hurting herself or others, or continue a lot past age five."),
        help=("In the moment, especially in a shop:\n\n1. **Stay calm and close**: lower your voice, get down to her level. Your calm is what she borrows.\n"
              "2. **Name the feeling, briefly**: \"You're cross because you wanted the sweets.\" Don't argue or explain at length.\n3. **Don't give in** to what the tantrum is about, or she learns tantrums work.\n"
              "4. **Keep her safe and move if needed**: calmly pick her up and step outside or to a quieter aisle until it passes.\n5. **Ignore the onlookers**: almost every parent watching has been there.\n"
              "6. **Reconnect afterwards** with a cuddle, and move on without a lecture.\n\nPrevention helps most: shop after a nap and a snack, give her a job (holding the list, finding the bananas), and tell her the plan before you go in."),
    ),
]

# ------------------------------------------------------------------------------------------------- dev loop 10
PROBLEMS += [
    dict(
        name='teen_phone',
        stmt=r"\b(?:son|daughter|kid|kids|child|children|teen|teenager|boy|girl)(?:'s| is| are)? (?:always|constantly|glued to|never off|addicted to|obsessed with|on (?:his|her|their) (?:phone|screen|tablet|ipad|games?|console|xbox|playstation) (?:all|every))\b.{0,30}\b(?:phone|screen|tablet|ipad|games?|gaming|console|tiktok|youtube)\b",
        react=("That's one of the most common battles in families now. It's normal for teenagers to live a lot of their social life on their phones, but it can crowd out sleep, homework and family time. "
               "What worries you most: sleep, schoolwork, mood, or just never seeing them?"),
        causes=[(r"\b(?:1[0-9]|thirteen|fourteen|fifteen|sixteen|seventeen)\b",
                 "At that age, a lot of their friendships genuinely happen on the phone, so cutting it off completely tends to feel like being cut off from friends, and usually backfires. "
                 "Clear, agreed limits work much better than confiscation.")],
        serious=None,
        help=("Taking it away completely usually backfires with teenagers: it becomes a power struggle, and they find ways round it. What works better:\n\n"
              "1. **Agree a few clear rules together**, rather than imposing them: no phones at meals, phones out of the bedroom at night (charging in the kitchen), homework first.\n"
              "2. **Protect sleep above all**: phones out of the bedroom an hour before bed is the single most valuable rule.\n"
              "3. **Use the phone's own tools** (screen-time limits, downtime) as agreed limits, not spying.\n"
              "4. **Model it yourself**: put your own phone away at the same times.\n"
              "5. **Keep consequences proportionate**: losing the phone for an evening for breaking an agreed rule, not for weeks.\n"
              "6. **Stay curious**: ask what they do on it and who they talk to.\n\n"
              "If you see a big change in mood, sleep or school, or signs of bullying, talk to them and to the school."),
    ),
]
for _p in PROBLEMS:
    _p['rx'] = re.compile(_p['stmt'], re.I)
    _p['crx'] = [(re.compile(p, re.I), t) for p, t in _p['causes']]


def problem(text):
    for p in PROBLEMS:
        if p['rx'].search(text):
            return p
    return None


def _users(messages):
    return [m.get('content', '') for m in messages if m.get('role') == 'user']


def _context(messages, lookback=4):
    """(problem, the user turns after it) for the newest problem in the earlier user turns."""
    users = _users(messages)[:-1]
    for i in range(len(users) - 1, max(-1, len(users) - 1 - lookback), -1):
        p = problem(users[i])
        if p:
            # a turn that was a detail of an earlier problem ("I have back pain sometimes." after "I want to buy a new
            # mattress.") belongs to that earlier thread
            for j in range(i - 1, max(-1, i - lookback), -1):
                q = problem(users[j])
                if q and q['name'] != p['name'] and _cause_for(q, [users[i]]):
                    return q, users[j], users[j + 1:]
            return p, users[i], users[i + 1:]
    return None, '', []


def _cause_for(p, texts):
    for t in reversed(texts):
        # the cause the user names first is the one they think it is ("because I didn't sleep well. Also ... coffee")
        hits = [(m.start(), expl) for rx, expl in p['crx'] for m in [rx.search(t)] if m]
        if hits:
            return min(hits, key=lambda h: h[0])[1]
    return None


def _serious(p, all_text):
    if not p.get('serious'):
        return None
    days = _days(all_text)
    note = p.get('days_note', '').format(n=days) if days and days < 7 and p.get('days_note') else ''
    return p['serious'].replace('{days}', note)


def _help(p):
    return p.get('help') or p['react']


INCOME = re.compile(r"(?i)\b(?:earn|make|take home|bring in|get paid|salary (?:is|of)|income (?:is|of)|paid)\s+(?:about |around |roughly |approximately |nearly |just over |just under |)"
                    r"[£$€]?\s?(?P<n>\d[\d,]*(?:\.\d+)?)\s?(?P<k>k|thousand)?\s*(?:[£$€]|dollars|pounds|euros?|shekels|nis)?\s*(?:a|per|each|every|/)\s*(?P<per>month|year|week|annum)")


def _saving(text):
    m = INCOME.search(text)
    if not m:
        return ("A common rule of thumb is to save about 20 percent of your take-home pay (the 50/30/20 rule: 50 percent needs, 30 percent wants, 20 percent savings), "
                "and at least 10 percent if money is tight. If you tell me roughly what you earn a month, I'll work out the numbers.")
    n = float(m['n'].replace(',', '')) * (1000 if m['k'] else 1)
    monthly = n / 12 if m['per'].lower() in ('year', 'annum') else n * 52 / 12 if m['per'].lower() == 'week' else n
    lo, mid, hi = (round(monthly * r / 10) * 10 for r in (0.10, 0.20, 0.30))
    per_year = mid * 12
    return (f"On about {round(monthly):,} a month take-home, a good target is around **{mid:,} a month** (20 percent). That's the 50/30/20 rule: about half for needs, "
            f"30 percent for wants, 20 percent for savings. If your rent or bills are high, {lo:,} (10 percent) is a solid start; if you can push to {hi:,} (30 percent), "
            f"you'll get there noticeably faster.\n\nAt {mid:,} a month you'd put aside about {per_year:,} a year, before interest. To see how long a deposit takes, "
            f"divide your target by that: for example a deposit of {per_year * 4:,} would take about four years.\n\n"
            "To make it stick: set up an **automatic transfer on payday** into a separate savings account that pays interest (or a tax-advantaged home-saving account if your country has one), "
            "so you never see the money in your current account.")


def _phone(text):
    b = re.search(r"(?i)\b(?:budget (?:is|of)? ?(?:about |around |roughly |up to |)|under |about |around |up to |max |spend )[£$€]?\s?(\d{2,4})\b|[£$€]\s?(\d{2,4})\b", text)
    budget = int(b.group(1) or b.group(2)) if b else None
    apple = re.search(r"(?i)\b(?:mac|macbook|ipad|apple watch|airpods|imessage|facetime)\b", text)
    photos = re.search(r"(?i)\b(?:photos?|camera|pictures|instagram)\b", text)
    basic = re.search(r"(?i)\b(?:whatsapp|messages|calls|texting|email|browsing|basics?)\b", text)
    games = re.search(r"(?i)\b(?:games?|gaming)\b", text)
    lines = []
    if budget and budget < 300:
        lines.append(f"With about {budget}, a **mid-range Android** (Samsung's Galaxy A series, Google's Pixel 'a' models when discounted, Motorola or Xiaomi) gives you much more for the money; "
                     "a new iPhone is out of range, though a **refurbished older iPhone** with a new battery is an option.")
    elif budget and budget < 600:
        lines.append(f"With about {budget}, you can get a **very good mid-range Android** (a recent Pixel 'a' or Galaxy A model), or the **cheapest current iPhone or a refurbished recent model**. "
                     "At this price, the Android usually has the better camera and battery for the money, while the iPhone gets longer updates and keeps its resale value.")
    elif budget:
        lines.append(f"With about {budget}, both a current iPhone and a flagship-level Android are in reach, so go by preference and what else you own.")
    if photos:
        lines.append("For **photos**, Google Pixel phones are especially strong for the price, and recent iPhones are excellent and very consistent. Check the night and portrait modes in reviews.")
    if basic:
        lines.append("**WhatsApp** works identically on both, so that isn't a deciding factor.")
    if games:
        lines.append("For **games**, look for at least 8 GB of RAM and a recent chip; mid-range phones handle casual games fine.")
    if apple:
        lines.append("Since you use other Apple devices, an **iPhone** will fit in most smoothly (AirDrop, iMessage, shared photos).")
    if not lines:
        return None
    if budget and budget < 600 and not apple:
        lines.append("**My pick:** a mid-range Pixel or Samsung for the best camera and battery per pound or dollar; choose the iPhone route if simplicity, long updates or resale value matter more to you.")
    lines.append("Prices change often, so compare current deals and refurbished options.")
    return '\n\n'.join(lines)


ROUTES = {
    'scotland': ("A classic one-week Scotland loop from Edinburgh or Glasgow:\n\n1. **Day 1**: Edinburgh or Glasgow to **Glencoe** via Loch Lomond (stunning drive through Rannoch Moor).\n"
                 "2. **Day 2**: Glencoe to **Fort William**, then the Road to the Isles towards Glenfinnan (the viaduct) and Mallaig.\n3. **Day 3**: Ferry from Mallaig or drive via the Skye Bridge to the **Isle of Skye**: the Quiraing, Old Man of Storr, Portree.\n"
                 "4. **Day 4**: Skye, then over to **Eilean Donan Castle** and up through Torridon or Applecross (the Bealach na Ba pass, if you're comfortable on steep single-track roads).\n"
                 "5. **Day 5**: East to **Loch Ness and Inverness**.\n6. **Day 6**: South through the **Cairngorms** (Aviemore) and Pitlochry.\n7. **Day 7**: Back to Edinburgh or Glasgow, perhaps via Stirling Castle.\n\n"
                 "Tips: many Highland roads are single-track with passing places, so allow more time than the satnav says; book Skye accommodation early in summer; and expect four seasons in a day."),
    'ireland': ("A one-week Ireland loop: Dublin, then west to **Galway** and **Connemara**, south to the **Cliffs of Moher** and the Burren, the **Dingle Peninsula** or Ring of Kerry, "
                "**Killarney National Park**, then back via Cork and Kilkenny. Much of it follows the Wild Atlantic Way, so roads are slow and scenic: plan 2 to 3 hours of driving a day."),
    'iceland': ("For a week in Iceland, the **south coast** plus the **Golden Circle** is ideal: Reykjavik, Thingvellir, Geysir and Gullfoss, then waterfalls Seljalandsfoss and Skogafoss, "
                "the black sand beach at Vik, and the glacier lagoon at Jokulsarlon, before heading back. The full Ring Road needs at least 8 to 10 days. Check road.is for conditions, especially outside summer."),
    'california': ("A week on the California coast: **San Francisco**, then Highway 1 south via **Monterey and Carmel**, **Big Sur** (check for road closures), Hearst Castle, **Santa Barbara**, and on to **Los Angeles**. "
                   "Drive north to south to be on the ocean side of the road."),
}


def _route(text):
    for place, plan in ROUTES.items():
        if re.search(rf"(?i)\b{place}\b", text):
            return plan
    return ("For a road trip, a loop with 3 to 4 hours of driving a day works best: pick two or three bases for two nights each rather than moving every day, put the long drives early in the trip, "
            "and leave one flexible day for weather or a place you love. If you tell me the region, I can suggest a specific route.")


def _bbq(text):
    gf = next(x for x in PROBLEMS if x['name'] == 'gluten_free_food')['help']
    base = next(x for x in PROBLEMS if x['name'] == 'hosting_bbq')
    if re.search(r"(?i)gluten|coeliac|celiac", text):
        return gf
    return base['help_text'] if base.get('help_text') else None


COMPUTE = {'saving': _saving, 'phone': _phone, 'route': _route, 'bbq': _bbq}

# ------------------------------------------------------------------------------------------------- book suggestions that follow the reader's taste
# (title, author, approximate pages, one line). Page counts are approximate and vary by edition.
BOOKS = {
    'thriller': [("The Talented Mr Ripley", "Patricia Highsmith", 270, "a charming con man and a stolen life; tense and unsettling"),
                 ("Sharp Objects", "Gillian Flynn", 250, "a reporter goes back to her home town to cover two murders"),
                 ("The Silent Patient", "Alex Michaelides", 330, "a woman shoots her husband and never speaks again; a famous twist"),
                 ("Misery", "Stephen King", 320, "a novelist held captive by his 'number one fan'"),
                 ("Gone Girl", "Gillian Flynn", 420, "a wife vanishes and the marriage unravels; very twisty"),
                 ("The Girl on the Train", "Paula Hawkins", 330, "an unreliable witness to a disappearance")],
    'crime': [("And Then There Were None", "Agatha Christie", 270, "ten strangers on an island, one by one; the classic"),
              ("The Murder of Roger Ackroyd", "Agatha Christie", 290, "one of the most famous endings in crime fiction"),
              ("The Thursday Murder Club", "Richard Osman", 380, "pensioners solving murders; warm and funny"),
              ("The Cuckoo's Calling", "Robert Galbraith", 450, "a private detective and a model's fall from a balcony")],
    'scifi': [("Klara and the Sun", "Kazuo Ishiguro", 300, "a robot companion watches a family; quiet and moving"),
              ("Station Eleven", "Emily St. John Mandel", 330, "a travelling theatre company after a pandemic"),
              ("The Martian", "Andy Weir", 380, "stranded on Mars, solving problems with science and jokes"),
              ("Project Hail Mary", "Andy Weir", 480, "a lone astronaut has to save Earth; funny and gripping")],
    'fantasy': [("Piranesi", "Susanna Clarke", 250, "a man living in an endless house of statues and tides; strange and beautiful"),
                ("The Hobbit", "J.R.R. Tolkien", 300, "the original small-hero adventure"),
                ("The Night Circus", "Erin Morgenstern", 400, "a magical circus that opens only at night"),
                ("The Name of the Wind", "Patrick Rothfuss", 660, "a legendary wizard tells his own story")],
    'romance': [("Normal People", "Sally Rooney", 270, "two people drifting together and apart through school and university"),
                ("The Rosie Project", "Graeme Simsion", 300, "a very logical professor tries to find a wife scientifically; funny"),
                ("Beach Read", "Emily Henry", 360, "two rival writers swap genres for a summer"),
                ("One Day", "David Nicholls", 430, "two lives, one day a year for twenty years")],
    'nonfiction': [("Being Mortal", "Atul Gawande", 280, "medicine, ageing and what matters at the end"),
                   ("Atomic Habits", "James Clear", 320, "small changes that add up; very practical"),
                   ("Educated", "Tara Westover", 350, "growing up off-grid with no school, then reaching Cambridge"),
                   ("Sapiens", "Yuval Noah Harari", 440, "a brisk history of humankind")],
    'funny': [("The Hitchhiker's Guide to the Galaxy", "Douglas Adams", 200, "Earth is demolished, and that's just the start"),
              ("Three Men in a Boat", "Jerome K. Jerome", 200, "a comic boat trip up the Thames, still funny after 130 years"),
              ("Good Omens", "Terry Pratchett and Neil Gaiman", 400, "an angel and a demon try to stop the apocalypse")],
    'horror': [("The Haunting of Hill House", "Shirley Jackson", 250, "the classic haunted house novel"),
               ("Mexican Gothic", "Silvia Moreno-Garcia", 300, "a decaying mansion and a family with secrets"),
               ("The Shining", "Stephen King", 450, "a winter caretaker job in an isolated hotel")],
}
GENRE = [('thriller', r"thrillers?|suspense|psychological|page.turners?|twisty|twists"), ('crime', r"crime|mysteries|mystery|detective|whodunn?its?|murder"),
         ('scifi', r"sci-?fi|science fiction|space"), ('fantasy', r"fantasy|magic|dragons"), ('romance', r"romance|romantic|love stor(?:y|ies)|romcom"),
         ('nonfiction', r"non-?fiction|true stor(?:y|ies)|history|biograph|memoir|self-help"), ('funny', r"funny|comedy|humou?r|make me laugh|light"),
         ('horror', r"horror|scary|creepy|ghost")]
GENRE = [(g, re.compile(rf"(?i)\b(?:{p})\b")) for g, p in GENRE]
BOOK_ASK = re.compile(r"(?i)\b(?:recommend (?:me )?(?:a |some |any )?(?:good )?(?:books?|novels?|something to read|a read)|(?:a |any )?(?:good )?book recommendations?|what (?:book )?should i read|suggest (?:a |some )?(?:good )?books?|something (?:good )?to read)\b")
GENRE_NAME = dict(thriller='thrillers', crime='crime', scifi='science fiction', fantasy='fantasy', romance='romance', nonfiction='non-fiction', funny='funny books', horror='horror')
SHORT = re.compile(r"(?i)\b(?:short|not (?:too |very |that )?long|quick read|quick|under 300|light read|not too big|thin)\b")


ADMIRE_Q = re.compile(r"(?i)^\s*(?:isn'?t (?:that|it|he|she|this) (?:amazing|incredible|great|impressive|cool|wonderful|awesome|brilliant|fantastic)|"
                      r"how (?:cool|amazing|great|impressive|awesome) is that|(?:that'?s|it'?s) (?:so |pretty |really )?(?:amazing|impressive|incredible),? (?:right|isn'?t it)|right)\s*[?!.]*\s*$")
FEAT = re.compile(r"(?i)\b(?:he|she|they|my \w+)(?:'s| is| are)? (?P<age>\d{2,3})\b.{0,40}?(?:and )?(?:still )?(?P<feat>(?:runs?|does|swims?|cycles?|climbs?|plays?|works?|walks?|teaches|dances?|lifts?|drives?|hikes?)\b[^.!?]{0,40})")


def admire(messages):
    """"Isn't that amazing?" about someone the user described: agree, and say why, from their own words."""
    users = _users(messages)
    if not users or not ADMIRE_Q.match(users[-1]) or len(users) < 2:
        return None
    before = ' '.join(users[-3:-1])
    m = FEAT.search(before)
    who = re.search(r"(?i)\bmy (?P<w>dad|father|mum|mom|mother|grandma|grandpa|grandmother|grandfather|nan|granddad|uncle|aunt|son|daughter|husband|wife|partner|friend|brother|sister|boss|neighbou?r)\b", before)
    him = 'him' if who and re.match(r"(?i)dad|father|grandpa|grandfather|granddad|uncle|son|husband|brother", who['w']) else 'her' if who and who['w'].lower() not in ('partner', 'friend', 'boss', 'neighbour', 'neighbor') else 'them'
    if m:
        age = int(m['age'])
        feat = m['feat'].strip().rstrip('.')
        if age >= 60:
            line = (f"It really is! At {age}, still doing that puts {him} ahead of most people half {('his' if him == 'him' else 'her' if him == 'her' else 'their')} age, "
                    "and staying active like that is one of the best things anyone can do for their heart, bones, balance and mood.")
        elif age <= 12:
            line = f"It really is! That's seriously impressive at {age}."
        else:
            line = "It really is! That takes real dedication."
        return out(f"{line} You must be proud of {him}. What got {him} into it?", ROUTE, 'admire')
    if re.search(r"(?i)\bmy \w+ (?:just |)(?:won|finished|ran|climbed|passed|built|made|got|started|learned|learnt|loves?)\b", before):
        return out(f"It really is! That's lovely to hear, and you sound proud of {him}, rightly so. How did {('he' if him == 'him' else 'she' if him == 'her' else 'they')} get into it?", ROUTE, 'admire')
    return None


def books(messages):
    users = _users(messages)[-4:]
    if not any(BOOK_ASK.search(u) for u in users[:-1]) and not BOOK_ASK.search(users[-1]):
        return None
    last = users[-1]
    said_taste = [g for g, rx in GENRE if any(rx.search(u) for u in users)]
    short = any(SHORT.search(u) for u in users)
    if not (any(rx.search(last) for _, rx in GENRE) or SHORT.search(last)) and not (BOOK_ASK.search(last) and said_taste):
        return None
    genres = said_taste or ['thriller', 'crime', 'scifi', 'funny']
    picks = []
    for g in genres:
        for b in BOOKS[g]:
            if (not short or b[2] <= 320) and b not in picks:
                picks.append(b)
    if not picks:
        return None
    picks = picks[:4]
    head = ("Here are some shorter ones" if short else "Here are a few") + (f" in {' and '.join(GENRE_NAME[g] for g in said_taste[:2])}" if said_taste else '') + ":\n\n"
    body = '\n'.join(f"{i}. **{t}** by {a} (about {p} pages): {line}." for i, (t, a, p, line) in enumerate(picks, 1))
    tail = "\n\nPage counts are approximate and vary by edition. Want something similar to a book you've loved?"
    return out(head + body + tail, ROUTE, f"books genres={','.join(said_taste)} short={short}")


def reply(messages, route=''):
    if not messages or messages[-1].get('role') != 'user':
        return None
    text = messages[-1].get('content', '').strip()
    if not text or len(text) > 220 or CRISIS.search(text) or LIMITS.search(text) or text.startswith('```'):
        return None
    users = _users(messages)[-4:]
    # HEAVY (bereavement, serious news) silences this module, but its word list includes "failed": a turn that is clearly
    # one of these problems ("My car failed its MOT.") is not heavy news
    ctx0, _, _ = _context(messages)
    # a turn that is a known problem, or a detail of the current one ("I've tried before and failed" while quitting smoking),
    # is not heavy news
    heavy = any(HEAVY.search(u) and not problem(u) and not (ctx0 and _cause_for(ctx0, [u])) for u in users)
    if any(LIMITS.search(u) or CRISIS.search(u) or NO_ASK.search(u) for u in users) or heavy:
        return None
    loose = bool(LOOSE.search(route or ''))
    # a conversation this module already answered keeps its thread: a generic topic answer does not take over
    p0, _, _ = _context(messages)
    said_all = ' '.join(m.get('content', '') for m in messages[:-1] if m.get('role') == 'assistant')
    ours = bool(p0) and (p0['react'][:60] in said_all or any(expl[:60] in said_all for _, expl in p0['crx']))
    # "Is it worth learning to code at 40?" is a life question, not a request for code: the coding-limits reply is wrong
    if not ours and re.search(r'chat/local-code', route or '') and problem(text) and problem(text)['name'] == 'learn_code':
        return out(_help(problem(text)), ROUTE, 'problem=learn_code help')
    # an emotional-support reply is kept unless the message clearly is one of these situations (comparison, chores...)
    supportive = re.search(r'chat/support|core-talk|emotional', route or '') and (problem(text) or (p0 and _cause_for(p0, [text])))
    if not (loose or ours or supportive or re.match(r'chat/(?:memory$|task-)', route or '')):
        return None
    if not (loose or ours) and not (HELP_Q.match(text) or not QUESTION.search(text)):
        return None
    adm = admire(messages)
    if adm:
        return adm
    rec = books(messages)
    if rec:
        return rec
    now = problem(text)
    # a detail that fits the thread we're in ("I have back pain sometimes." while choosing a mattress) informs that thread,
    # rather than opening a new one
    if now and p0 and now['name'] != p0['name'] and ours and not QUESTION.search(text) and _cause_for(p0, [text]):
        now = None
    # "Firm or soft?" in a thread with advice: the advice answers it
    if p0 and ours and OR_Q.match(text) and (p0.get('help') or p0.get('compute')):
        hp = dict(p0, help=COMPUTE[p0['compute']](' '.join(users))) if p0.get('compute') else p0
        if hp.get('help'):
            return out(hp['help'], ROUTE, f"problem={p0['name']} either-or")
    if now and not QUESTION.search(text):
        # a statement can carry its own detail ("My car won't start, it just clicks."): then answer that cause
        cause = _cause_for(now, [text])
        if not cause and '?' not in now['react'] and now.get('help'):
            # an opener that asks nothing back gives the fix straight away
            return out(now['react'] + "\n\n" + now['help'], ROUTE, f"problem={now['name']}")
        return out(cause or now['react'], ROUTE, f"problem={now['name']}")
    p, first, later = _context(messages)
    if not p:
        if now:      # a question that names the problem itself ("How do I stop my cookies spreading?")
            if SERIOUS_Q.search(text) and now.get('serious'):
                return out(_serious(now, text), ROUTE, f"problem={now['name']} serious")
            return out(_help(now), ROUTE, f"problem={now['name']} help")
        return None
    all_text = ' '.join([first] + later + [text])
    if p.get('compute'):
        computed = COMPUTE[p['compute']](all_text)
        if computed:                      # a computed answer replaces the authored help; None keeps it
            p = dict(p, help=computed)
    said =next((m.get('content', '') for m in reversed(messages[:-1]) if m.get('role') == 'assistant'), '')

    def fresh(t):
        return not (t and t[:70] in said_all)          # said anywhere earlier, not only in the last reply
    if TAKE_Q.match(text) and p['name'] in PAIN:
        cause = _cause_for(p, [first] + later)
        return out(PAIN[p['name']] + ("" if not cause or not fresh(cause) else ""), ROUTE, f"problem={p['name']} take")
    if DURATION_Q.match(text) and p.get('duration'):
        return out(p['duration'], ROUTE, f"problem={p['name']} duration")
    if DECIDE_Q.match(text) and p.get('help'):
        return out(_help(p) if fresh(_help(p)) else "Yes, I'd go ahead: the steps above are the way to do it.", ROUTE, f"problem={p['name']} decide")
    if SERIOUS_Q.match(text):
        r = _serious(p, all_text) or _help(p)
        return out(r, ROUTE, f"problem={p['name']} serious")
    if CAUSE_Q.match(text):
        cause = _cause_for(p, [first] + later)
        if cause and not fresh(cause):
            # explained a moment ago: confirm it and move on to what to do
            nxt = _help(p) if p.get('help') and fresh(_help(p)) else ''
            lead = ("Not at all: it's really common." if re.search(r"(?i)\b(?:weird|strange|odd|silly|wrong|bad)\b", text) else
                    "Yes, it's completely normal." if re.search(r"(?i)\b(?:normal|common|usual|expected)\b", text) else
                    "Yes, that's almost certainly it." if re.match(r"(?i)^\s*(?:so\s+|and\s+|hmm,?\s+)?(?:was|could|is)\b", text)
                    else "That's the most likely reason, as above." if re.match(r"(?i)^(?:that|yes|this)\b", cause)
                    else "In short: " + cause[:1].lower() + cause.split('. ')[0][1:].rstrip('.') + '.')
            return out((lead + (" Here's what to do:\n\n" + nxt.split('\n\n', 1)[-1] if nxt else '')).strip(), ROUTE, f"problem={p['name']} cause-confirm")
        if cause:
            return out(cause, ROUTE, f"problem={p['name']} cause")
        if re.search(r"(?i)\b(?:normal|common|usual|expected)\b", text) and p.get('help') and fresh(p['help']):
            return out(p['help'], ROUTE, f"problem={p['name']} normal")
        return out(p['react'], ROUTE, f"problem={p['name']} cause-unknown") if fresh(p['react']) else None
    if HELP_Q.match(text):
        if fresh(_help(p)):
            return out(_help(p), ROUTE, f"problem={p['name']} help")
        return out("The suggestions just above are the main ones. Is there one you'd like more detail on, or something you've already tried that didn't work?",
                   ROUTE, f"problem={p['name']} help-again")
    # "I don't know where to start." is asking for help, even without a question mark
    if re.search(r"(?i)\b(?:don'?t|do not) know (?:where|how) to (?:start|begin)|no idea (?:where|how) to (?:start|begin)|where (?:do|would) i even (?:start|begin)", text) and fresh(_help(p)):
        return out(_help(p), ROUTE, f"problem={p['name']} help")
    if not QUESTION.search(text):
        cause = _cause_for(p, [text])
        if cause and not fresh(cause):
            return out(_help(p), ROUTE, f"problem={p['name']} detail-help") if p.get('help') and fresh(_help(p)) else None
        if cause:
            return out(cause, ROUTE, f"problem={p['name']} detail")
        # a detail that changes a worked-out answer (budget, use, income): give the answer again, updated
        if p.get('compute') and p.get('help') and fresh(p['help']):
            return out(p['help'], ROUTE, f"problem={p['name']} computed")
    return None
