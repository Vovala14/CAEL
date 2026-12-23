"""Authored everyday mechanisms that can explain, illustrate or inform a choice."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Mechanism:
    name: str
    cause: str
    effect: str
    explanation: str
    example: str
    boundary: str
    intervention: str = ''


MECHANISMS = (
    Mechanism(
        'retrieval-cues', r'\b(?:places?|rooms?|smells?|scents?|sounds?|music|songs?|objects?|return(?:ing)?)\b',
        r'\b(?:memor(?:y|ies)|remember(?:ing)?|vivid|recall|nostalgi\w*)\b',
        'A detail present when something happened can become a cue for recalling it later. It can bring back related details that are hard to summon by trying to remember the event directly.',
        'Hearing an old door chime can bring back the layout and sounds of a shop you used to visit.',
        'A strong feeling of familiarity does not establish that every recalled detail is accurate.',
    ),
    Mechanism(
        'routine-compression', r'\b(?:routine[sd]?|repetition|similar|repetitive|same|familiar|ordinary|daily)\b',
        r'\b(?:memor(?:y|ies)|remember(?:ing)?|blur\w*|notice|stand out|time feel\w*)\b',
        'Repeated occasions share many cues, so it is harder to tell where one ended and the next began in memory. A distinct change gives you a way to separate one occasion from the others.',
        'You might remember the morning the usual shop was closed and struggle to place any of the ordinary visits that week.',
        'A familiar routine can still be memorable when something new or personally important happens during it.',
    ),
    Mechanism(
        'divided-attention', r'\b(?:notif\w*|interrupt\w*|multitask\w*|switch(?:ing)?|background noise|messages?)\b',
        r'\b(?:focus\w*|concentrat\w*|distract\w*|attention|mistakes?|train of thought|deep work)\b',
        'An interruption makes you stop holding part of the current task in mind. Afterward you have to recover what you were doing and why, even when the interruption took only a moment.',
        'Stopping halfway through a sketch to read a message can make you forget which measurements you had already checked.',
        'Blocking every interruption can make urgent issues harder to surface.',
        'Keep a separate route for urgent messages and batch the rest into a few agreed check-in windows. Leave a short note about the next action before switching tasks.',
    ),
    Mechanism(
        'observable-feedback', r'\b(?:feedback|practi[cs]\w*|rehears\w*|trial\w*|errors?|mistakes?|attempts?)\b',
        r'\b(?:learn\w*|improv\w*|progress|skills?|better|stuck)\b',
        'An attempt helps you improve when you can see what changed and connect it to something you did. Repeating the whole task without that link can repeat the same mistake.',
        'A learner who repeats one awkward transition and changes one move can tell which change makes it easier.',
        'Feedback from one exercise may not carry over when the real task uses different conditions.',
        'Pick one part of the task, let people try it, and give them one observable thing to change on the next try.',
    ),
    Mechanism(
        'explanation-gap', r'\b(?:teach\w*|explain\w*|demonstrat\w*|experts?|second nature|taken for granted)\b',
        r'\b(?:understand\w*|beginners?|skip\w*|assum\w*|learn\w*|clear\w*|overlook\w*)\b',
        'An experienced person can treat several moves as one familiar step. A beginner needs the missing decisions made visible, including how to tell they are ready to move on.',
        '“Fold it flat” leaves out what to do with an uneven corner. Watching a beginner try it shows which check the explanation needs.',
        'Too many instructions at once can hide the one distinction the learner needs first.',
        'Show one worked attempt and name the first decision a newcomer has to make. Ask them to try a different instance while you watch where they pause.',
    ),
    Mechanism(
        'starting-friction', r'\b(?:steps?|setup|prepar\w*|register\w*|sign[ -]?up|form[s]?|tools?|obstacle[s]?)\b',
        r'\b(?:start\w*|participat\w*|turnout|join\w*|giv\w* up|drop\w* out|put\w* off)\b',
        'A small cost before someone sees any benefit can be enough to make them postpone starting. That matters most to people who are undecided or short on time.',
        'Someone may try a demonstration they can join immediately and put off the same activity if they first have to find and complete a form.',
        'Some steps provide information or consent that the activity really needs.',
        'Separate the essential first step from the paperwork or setup that can wait. Try the change with a newcomer and watch where they still stop.',
    ),
    Mechanism(
        'schedule-access', r'\b(?:hours|open(?:ing)? times?|schedules?|timing|shifts?|weekends?|evenings?|bookings?)\b',
        r'\b(?:access\w*|attend\w*|participat\w*|join\w*|visitors?|visits?|turnout)\b',
        'A service is reachable only when its schedule overlaps with the time people can actually spare. Moving or spreading the slots changes which groups can use it.',
        'A later session might help people who finish work at five and still miss people who have evening care responsibilities.',
        'Adding hours can spread staff, volunteers or attendees too thin.',
        'Offer one alternative slot at a different time of day. Track who could finally attend and what it cost to keep both slots open.',
    ),
    Mechanism(
        'shared-capacity', r'\b(?:shar\w*|lend\w*|borrow\w*|loans?|rent\w*|bookings?)\b',
        r'\b(?:equip\w*|tools?|spaces?|rooms?|instruments?|materials?|capacity|access\w*|usage|overlap)\b',
        'Sharing spreads the cost across people who need something only occasionally. When several people need the same item at once, availability and handoffs become the main problem.',
        'A library of specialty tools can save people buying something for one job. At busy times, two borrowers may both need the only copy on Saturday.',
        'Sharing still takes somebody’s time to handle reservations, repairs and returns.',
        'Keep a visible booking and return point for the scarce items and make it easy to report a fault before the next person arrives.',
    ),
    Mechanism(
        'local-wayfinding', r'\b(?:signs?|labels?|landmarks?|paths?|junctions?|entrances?|routes?|maps?)\b',
        r'\b(?:find\w*|navigat\w*|lost|confus\w*|wayfinding|orientation|read\w*|visitors?|where to go)\b',
        'A cue is useful at the point where a person needs to make a choice. A destination listed at the entrance can still be hard to find if nothing confirms the route at the turn.',
        'Put the name of the upstairs rooms where visitors choose between the stairs and the back corridor, and use the same room names upstairs.',
        'Too many signs at the same spot can make the important cue harder to notice.',
        'Walk the route with a first-time visitor. Add one distinctive cue at the first place they stop to decide where to go.',
    ),
    Mechanism(
        'replaceable-parts', r'\b(?:parts?|modules?|fasteners?|panels?|worn|wear|hinges?|fabric|components?)\b',
        r'\b(?:repair\w*|replac\w*|maintain\w*|maintenance|durab\w*|fix\w*|last longer)\b',
        'Something is easier to keep in use when the part that wears out can be reached and replaced on its own. A part can be cheap and still make repair impractical when it is buried or permanently joined.',
        'A removable chair pad can be replaced after the fabric wears through while the frame stays in service.',
        'Removable fittings can add weight, loosen or need their own upkeep.',
        'Make the wear-prone piece easy to reach and removable on its own. Then try replacing it with the common tools people who own it already have.',
    ),
    Mechanism(
        'weak-signals', r'\b(?:tone|silence|quiet|repl\w*|gestures?|expressions?|voices?|faces?)\b',
        r'\b(?:intention\w*|trust\w*|mood|meaning|assum\w*|judg\w*|interpret\w*|uncertain\w*)\b',
        'The same outward signal can come from several different situations. People tend to fill in the missing context from past encounters, so two listeners can attach different meanings to it.',
        'A pause before answering can sound like discomfort to one person and careful thought to another.',
        'A direct explanation or a repeated pattern across situations is stronger evidence than one cue by itself.',
    ),
    Mechanism(
        'shared-focus', r'\b(?:work\w* together|common (?:task|goal|project)|shared (?:task|goal|project)|volunteer\w*|team\w*)\b',
        r'\b(?:connect\w*|trust\w*|bond\w*|friend\w*|collaborat\w*|belong\w*)\b',
        'A shared task gives people something specific to talk about and a reason to come back. Following through on small commitments also makes it easier to learn what people can rely on.',
        'Two people working on the same display can ask each other about the pieces they are handling and pick up the conversation next time.',
        'Working alongside someone gives them an opening to connect, never a reason to demand more contact.',
        'Offer a small recurring task that people can do side by side. Make it easy to join once and leave without committing to the whole project.',
    ),
    Mechanism(
        'visible-options', r'\b(?:defaults?|layout|ordering|placement|display\w*|visible|visibility|highlight\w*)\b',
        r'\b(?:choos\w*|choices?|decision\w*|pick\w*|notice\w*|prefer\w*|influenc\w*)\b',
        'People weigh what they notice and can compare first. An option can get chosen more often just because it is easier to see or takes less work to select.',
        'A form that opens with its first option already checked can make that option seem recommended.',
        'Changing what is prominent can also hide alternatives that are important to some people.',
        'Show the important options side by side and make the default clear. Watch a few first-time users choose and ask which choices they actually saw.',
    ),
    Mechanism(
        'informational-privacy', r'\b(?:collect\w*|stor\w*|record\w*|shar\w*|keep\w*)\b',
        r'\b(?:privacy|personal (?:detail[s]?|data|information)|identif\w*|anonym\w*|expos\w*)\b',
        'Information collected for one purpose can later be viewed or combined for another. Collecting fewer identifying details limits what a copy of the record can reveal.',
        'A count of visits tells you when a room is used. A list of names and exact times can also show one person’s habits.',
        'Removing names helps, but unusual combinations of details can still point to a person.',
        'Write down what decision the records need to support. Keep the least identifying information that answers it and set a date to discard the rest.',
    ),
    Mechanism(
        'memorable-story-detail', r'\b(?:stories|story|fiction|scenes?|characters?|films?|novels?|settings?)\b',
        r'\b(?:believ\w*|memor\w*|convinc\w*|immers\w*|feel real|lived[ -]in)\b',
        'A small detail can imply a pattern of life outside the current scene. It feels specific when the character has a reason to notice or use it.',
        'A shopkeeper puts a folded receipt under the loose corner of the scale without looking. That tells you the wobble is familiar.',
        'A specific detail can lose its force if the narrator explains every implication.',
        'Give one person a small recurring problem and let them handle it in a way that reveals both the setting and their habits.',
    ),
    Mechanism(
        'shade-comfort', r'\b(?:trees?|shade|shelter|canopies|canopy|sun|exposed)\b',
        r'\b(?:heat|hot|cool\w*|warm|linger\w*|comfort\w*|walk\w*|shade)\b',
        'Shade reduces direct exposure to the sun and can make a sitting or walking spot more comfortable. That changes which places people choose to use when the weather is hot.',
        'Two benches can be equally near a doorway, but at noon the shaded one may be the only one people linger on.',
        'Shade alone does little for a path people cannot reach or a seat that stays wet.',
        'Shade the place where people have to wait or pause first. Check where the shadow actually falls at the busiest time.',
    ),
    Mechanism(
        'habitat-continuity', r'\b(?:habitats?|green spaces?|corridors?|patches|gardens?|hedges?|parks?)\b',
        r'\b(?:wildlife|pollinat\w*|insects?|birds?|connect\w*|move\w*|biodivers\w*)\b',
        'Several small patches can provide feeding or resting places if animals can reach the next one. A wide break, a busy road or a lack of food at one time of year changes how useful that network is.',
        'A row of hedges linked to nearby gardens offers more places to stop and feed than one isolated strip of bare grass.',
        'The distance and kind of cover that help depend on the species.',
        'Work out which animals the change is for before deciding what counts as a connection. Look for the shortest missing link between usable patches.',
    ),
    Mechanism(
        'reversible-trials', r'\b(?:trials?|pilots?|experiments?|tests?|prototyp\w*|reversib\w*|small changes?)\b',
        r'\b(?:decid\w*|risk\w*|uncertain\w*|mistakes?|evidence|learn\w*|discover\w*)\b',
        'A small reversible test gives you information before you commit. It is especially useful when the outcome depends on behavior you cannot predict well from a plan on paper.',
        'Move a temporary display for a day and see where visitors hesitate before paying to build a permanent one.',
        'A short trial can miss problems that only appear under sustained use or unusual demand.',
        'Write down what would count as a useful result and what would make you reverse the change. Then try the smallest version that can show either outcome.',
    ),
)
