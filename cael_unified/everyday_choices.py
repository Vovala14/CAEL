"""Small, composable choices with explicit properties used by the everyday planner."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Choice:
    title: str
    detail: str
    traits: frozenset[str]
    minutes: int


def choice(title, detail, traits, minutes):
    return Choice(title, detail, frozenset(traits.split()), minutes)


CHOICES = {
    'meet-people': (
        choice('Volunteer for one regular shift', 'Choose a library, community garden or neighborhood event that runs regularly. Working alongside the same people gives you something natural to talk about.', 'local free group', 40),
        choice('Join a public library group', 'Check the local library calendar for an open discussion, repair café or reading group. Go twice and say hello to someone you recognize.', 'local free group indoor', 40),
        choice('Invite one neighbor on a walk', 'Ask someone nearby whether they would like to take a short walk. Suggest a specific time and make it easy to decline.', 'local free group outdoor walking', 20),
        choice('Try a community cleanup', 'Look for an organized park or street cleanup. Introduce yourself to the coordinator and work alongside another volunteer.', 'local free group outdoor', 45),
    ),
    'personalize-room': (
        choice('Display one personal object', 'Clear a small surface and group a favorite photo, book or keepsake where you will see it. Prop the photo up in a frame you already have.', 'wall-safe free indoor', 7),
        choice('Make a reading corner', 'Move a chair or cushion near existing light and put a favorite book and a throw within reach. Use color in things that can move with you.', 'wall-safe free indoor', 10),
        choice('Refresh one surface with fabric', 'Put a scarf, spare fabric or a folded blanket over a table or the foot of the bed to add a color you like.', 'wall-safe free indoor', 5),
        choice('Lean a light print on furniture', 'Set a small framed print on a stable chest or desk, where it will not fall or get knocked. No wall fixing is needed.', 'wall-safe indoor', 8),
    ),
    'connection': (
        choice('Trade a photo or sketch', 'Send one small thing from your day and ask for one from theirs. There is no need to write a long update.', 'free remote async', 4),
        choice('Read the same short piece', 'Choose one short story or article. Each person picks a line worth discussing the next time you speak.', 'free remote async screenfree', 15),
        choice('Set a standing catch-up', 'Agree on a short recurring call. Give each person time for one highlight and one hard thing from the week.', 'free remote group solo-call', 10),
        choice('Write a postcard', 'Describe one concrete moment that reminded you of them and ask a small, specific question they can answer later.', 'remote async screenfree quiet seated', 8),
        choice('Share a listening ritual', 'Pick a song each and listen separately, then compare which detail each of you noticed.', 'remote async free', 8),
    ),
    'gift': (
        choice('Write a memory letter', 'Describe a particular moment with the person and what it meant to you. Include one detail only the two of you would recognize.', 'free quiet seated creative screenfree paper', 10),
        choice('Give time for a specific task', 'Offer one chore or errand you can genuinely take over. Arrange the day yourself so the recipient does not have to organize the gift.', 'free screenfree', 10),
        choice('Make a tiny custom quiz', 'Write a few questions about shared memories, with the answers folded away. Play through it together.', 'free creative screenfree paper', 15),
        choice('Make a personal walking tour', 'Choose three places close together with a shared memory at each. Invite the person on the walk and tell the stories as you go.', 'free outdoor walking screenfree creative', 25),
        choice('Record a short dedication', 'Ask a few people for one warm sentence, or record your own short story about something the recipient did that mattered.', 'free remote creative', 10),
    ),
    'less-waste': (
        choice('Create an eat-first spot', 'Put the things that need using soon together at eye level. Choose one of them before deciding what else to cook.', 'free noequipment', 3),
        choice('Check before shopping', 'Check the fridge and cupboard as you write the list. Buy the missing pieces for a meal you can already partly make.', 'free noequipment', 5),
        choice('Portion before serving', 'Serve a modest first portion and leave the rest available for seconds. It is easier to save untouched food.', 'free noequipment', 2),
        choice('Track what gets thrown out', 'For a week, note the food and the reason when you discard it. Reduce the next purchase of the one repeat offender.', 'free screenfree paper', 3),
    ),
    'focus': (
        choice('Protect one small block', 'Choose one finish line and silence routine alerts until you reach it. Tell colleagues when you will next check messages.', 'free seated quiet', 15),
        choice('Leave a restart cue', 'Before switching tasks, jot down the next action and the file or material it needs. Restart there instead of reconstructing the task.', 'free seated quiet screenfree paper', 2),
        choice('Keep a distraction list', 'Park unrelated ideas on a scrap of paper as they arise. Review the list after the work block so each thought does not become a new task.', 'free seated quiet screenfree paper', 3),
        choice('Batch routine checks', 'Choose a predictable time for low-priority messages and administrative tasks. Keep a separate path for genuinely urgent matters.', 'free seated quiet', 5),
    ),
    'activity': (
        choice('Observation challenge', 'Pick a color or shape and find five examples around you. Compare the least obvious ones if you are playing together.', 'indoor outdoor free quiet solo group screenfree seated noequipment', 5),
        choice('Word chain', 'Choose a category. Each word must begin with the last letter of the previous one. With other people, take turns.', 'indoor outdoor free solo group screenfree seated noequipment', 5),
        choice('One-line story', 'Build a tiny story a sentence at a time. In a group, pass the story to the next person after each sentence.', 'indoor outdoor free solo group screenfree seated noequipment creative', 5),
        choice('Sketch from memory', 'Look at an ordinary object, cover it, and sketch what you remember. Uncover it and add one detail you missed.', 'indoor outdoor free quiet solo group screenfree seated creative paper', 5),
        choice('Sound map', 'Close your eyes if comfortable. Locate three sounds at different distances and describe or mentally map where they came from.', 'indoor outdoor free quiet solo group screenfree seated noequipment', 3),
        choice('Category alphabet', 'Pick a theme and find an example for each letter in order. Work together or silently try to beat your own last letter.', 'indoor outdoor free quiet solo group screenfree seated noequipment', 5),
        choice('Follow a color trail', 'Choose a color at the door and take a short walk looking for it. Let each new sighting determine which turn you take.', 'outdoor free solo group walking screenfree noequipment', 15),
        choice('Paper bridge', 'Fold scrap paper into different shapes and see which version spans two books while holding the most small objects.', 'indoor free quiet solo group screenfree seated creative paper', 10),
        choice('Two truths and a wish', 'Each person shares two true details and one thing they hope to try. Let the others guess which one is the wish.', 'indoor outdoor free group screenfree seated noequipment social', 8),
        choice('Swapped portraits', 'Draw one another for a minute without looking down at the paper. Swap sketches and point out one recognizable detail.', 'indoor outdoor free group screenfree seated creative paper social', 5),
    ),
    'food': (
        choice('Chickpea cucumber bowl', 'Rinse canned chickpeas, then toss with chopped cucumber, lemon juice and olive oil.', 'noheat dairyfree vegetarian vegan glutenfree cold lunch dinner protein', 8),
        choice('Hummus wrap', 'Spread hummus on a tortilla, add carrot sticks and leafy greens, then roll it tightly.', 'noheat dairyfree vegetarian vegan cold lunch dinner portable', 6),
        choice('White bean tomato salad', 'Rinse canned white beans and mix with chopped tomatoes, oil and vinegar. Add herbs if available.', 'noheat dairyfree vegetarian vegan glutenfree cold lunch dinner protein', 8),
        choice('Peanut butter banana roll', 'Spread peanut butter on a tortilla, add a banana and roll. Cut into rounds or leave whole for carrying.', 'noheat dairyfree vegetarian vegan cold breakfast lunch snack portable', 4),
        choice('Yogurt and oat bowl', 'Layer plain yogurt, rolled oats and sliced fruit in a cup. Keep it chilled until you eat.', 'noheat vegetarian cold breakfast snack', 4),
        choice('Apple and sunflower seed butter', 'Slice an apple and pack sunflower seed butter in a small separate container for dipping.', 'noheat dairyfree vegetarian vegan glutenfree cold breakfast snack portable', 3),
        choice('Avocado and bean sandwich', 'Mash avocado and drained canned beans with lemon, then spread between slices of bread.', 'noheat dairyfree vegetarian vegan cold lunch dinner portable protein', 7),
        choice('Corn and black bean cups', 'Mix drained canned corn and black beans with lime juice, then spoon into lettuce leaves or a bowl.', 'noheat dairyfree vegetarian vegan glutenfree cold lunch dinner protein', 7),
        choice('Fruit and cottage cheese', 'Combine cottage cheese with sliced pear or berries. Keep chilled until serving.', 'noheat vegetarian glutenfree cold breakfast snack protein', 3),
        choice('Overnight oats', 'Mix rolled oats and milk in a covered container and refrigerate overnight. Top with fruit in the morning.', 'noheat vegetarian cold breakfast', 480),
    ),
    'learning': (
        choice('Closed-book recall', 'Close the material and reconstruct the main idea from memory. Reopen it and check what you missed.', 'indoor outdoor free quiet solo screenfree seated noequipment', 5),
        choice('Teach one example', 'Explain one example aloud in ordinary language, then check the first point where you hesitated.', 'indoor outdoor free solo group screenfree seated noequipment', 5),
        choice('Make a contrast', 'Take two easy-to-confuse ideas. Give one case that fits each and explain the difference.', 'indoor outdoor free quiet solo group screenfree seated noequipment', 5),
        choice('Error log', 'Write down one mistake, why the wrong answer was tempting, and a clue that would help you notice it next time.', 'indoor free quiet solo screenfree seated paper', 5),
        choice('Delayed recall', 'Pick one thing you just learned and test yourself again tomorrow before you look it up. Compare what stuck.', 'indoor outdoor free quiet solo group screenfree seated noequipment', 4),
    ),
}
