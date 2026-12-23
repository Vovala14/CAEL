"""Hand-written answer patterns, part 4 (0.4.6, 2026-11-30): fun facts by topic, riddles with answers, short bios of
famous people and more basic recipes. Importing it also adds chat_kb3's extra comparisons and pros and cons to chat_kb.
Fixed, checked texts only."""

FUN_FACTS = {
    'octopus': (r'octopus(?:es|i)?', ['An octopus has three hearts and blue blood: two hearts pump blood through the gills, one through the rest of the body.',
                                     'About two thirds of an octopus\'s neurons are in its arms, which can taste and react on their own.',
                                     'Octopuses can change colour and skin texture in a fraction of a second, even though most species are thought to be colour-blind.']),
    'space': (r'space|the universe|planets?|stars?|the sun|the moon|astronomy', ['A day on Venus (243 Earth days) is longer than its year (225 Earth days).',
               'Neutron stars are so dense that a teaspoon of their material would weigh about a billion tonnes on Earth.',
               'The footprints left on the Moon by Apollo astronauts should last for millions of years, because there is no wind or rain to wear them away.',
               'Light from the Sun takes about 8 minutes 20 seconds to reach Earth, so you always see the Sun as it was 8 minutes ago.']),
    'cats': (r'cats?|kittens?', ['Cats spend about 70% of their lives asleep.', 'A cat cannot taste sweetness: it lacks a working sweet-taste receptor.',
              'Adult cats rarely meow at each other; meowing is mostly how they talk to humans.']),
    'dogs': (r'dogs?|pupp(?:y|ies)', ['A dog\'s nose print is unique, like a human fingerprint.', 'Dogs can smell some odours at concentrations of parts per trillion.',
              'Dalmatian puppies are born completely white; the spots appear after a couple of weeks.']),
    'the ocean': (r'(?:the )?(?:ocean|oceans|sea|seas)', ['More than 80% of the ocean has never been mapped in high detail or explored.',
                   'The ocean produces roughly half of the oxygen we breathe, mostly from tiny plankton.', 'The Pacific Ocean is wider than the Moon.']),
    'the human body': (r'(?:the )?human body|humans?|the body|our bodies', ['Your stomach gets a new lining every few days so it does not digest itself.',
                        'Adults have about 206 bones, but babies are born with around 270; some fuse as they grow.']),
    'sharks': (r'sharks?', ['Sharks existed before trees: they appeared about 450 million years ago, trees about 385 million.',
                'Some sharks must keep swimming to push water over their gills and breathe.']),
    'honey': (r'honey|bees?', ['Honey does not spoil: edible honey has been found in ancient Egyptian tombs.',
               'A worker bee makes only about a twelfth of a teaspoon of honey in its whole life.']),
    'history': (r'history|historical', ['Cleopatra lived closer in time to the Moon landing than to the building of the Great Pyramid of Giza.',
                 'Oxford University is older than the Aztec Empire: teaching there began by 1096; Tenochtitlan was founded in 1325.']),
    'animals': (r'animals?|nature|wildlife', ['A group of flamingos is called a flamboyance.', 'Sea otters hold hands while they sleep so they do not drift apart.',
                 'Wombats produce cube-shaped droppings.']),
    'food': (r'food|fruit|bananas?|strawberr(?:y|ies)', ['Bananas are berries, botanically speaking, but strawberries are not.',
              'Peanuts are not nuts; they are legumes, like peas and beans.', 'Carrots were mostly purple or yellow before orange ones were bred in the Netherlands in the 1600s.']),
    'earth': (r'(?:the )?earth|our planet', ['Earth is not a perfect sphere: it bulges at the equator because it spins.',
               'Days on Earth are slowly getting longer, because the Moon\'s pull on the tides acts as a brake on Earth\'s spin.']),
}

RIDDLES = [
    ('What has keys but can\'t open locks?', 'A piano.'), ('What has to be broken before you can use it?', 'An egg.'),
    ('I\'m tall when I\'m young and short when I\'m old. What am I?', 'A candle.'), ('What has a neck but no head?', 'A bottle.'),
    ('What gets wetter the more it dries?', 'A towel.'), ('What can you catch but not throw?', 'A cold.'),
    ('What has many teeth but can\'t bite?', 'A comb.'), ('What goes up but never comes down?', 'Your age.'),
    ('What has one eye but can\'t see?', 'A needle.'), ('What has hands but can\'t clap?', 'A clock.'),
]

PEOPLE_BIOS = {
    'marie curie': 'Marie Curie (1867 to 1934) was a Polish-born French physicist and chemist who pioneered research on radioactivity. With Pierre Curie she discovered the elements polonium and radium. She was the first woman to win a Nobel Prize and the only person to win Nobel Prizes in two different sciences (Physics 1903, Chemistry 1911).',
    'albert einstein': 'Albert Einstein (1879 to 1955) was a German-born physicist best known for the theories of special and general relativity and the equation E = mc². He won the 1921 Nobel Prize in Physics for explaining the photoelectric effect.',
    'isaac newton': 'Isaac Newton (1643 to 1727) was an English mathematician and physicist who formulated the laws of motion and universal gravitation, developed calculus (independently of Leibniz) and made major discoveries about light and colour.',
    'charles darwin': 'Charles Darwin (1809 to 1882) was an English naturalist whose theory of evolution by natural selection, set out in On the Origin of Species (1859), explains how living things change over generations.',
    'leonardo da vinci': 'Leonardo da Vinci (1452 to 1519) was an Italian Renaissance painter, engineer and scientist who painted the Mona Lisa and The Last Supper and filled notebooks with designs for flying machines and studies of anatomy.',
    'william shakespeare': 'William Shakespeare (1564 to 1616) was an English playwright and poet, widely seen as the greatest writer in English. He wrote about 39 plays, including Hamlet, Romeo and Juliet and Macbeth, and 154 sonnets.',
    'nelson mandela': 'Nelson Mandela (1918 to 2013) was a South African anti-apartheid leader who spent 27 years in prison, then became the country\'s first Black president (1994 to 1999). He shared the 1993 Nobel Peace Prize.',
    'martin luther king': 'Martin Luther King Jr. (1929 to 1968) was an American Baptist minister and leader of the civil rights movement, known for nonviolent protest and his "I Have a Dream" speech (1963). He won the 1964 Nobel Peace Prize and was assassinated in 1968.',
    'mahatma gandhi': 'Mahatma Gandhi (1869 to 1948) was a leader of India\'s independence movement against British rule, known for nonviolent civil disobedience such as the Salt March (1930). He was assassinated in 1948.',
    'abraham lincoln': 'Abraham Lincoln (1809 to 1865) was the 16th President of the United States. He led the Union through the Civil War, issued the Emancipation Proclamation (1863) and was assassinated in 1865.',
    'george washington': 'George Washington (1732 to 1799) led the American army in the War of Independence and was the first President of the United States (1789 to 1797).',
    'napoleon': 'Napoleon Bonaparte (1769 to 1821) was a French military leader who became Emperor of France (1804), conquered much of Europe, created the Napoleonic Code of law, and was finally defeated at Waterloo in 1815.',
    'cleopatra': 'Cleopatra VII (69 to 30 BC) was the last active ruler of Ptolemaic Egypt, famous for her alliances with Julius Caesar and Mark Antony. She died in 30 BC after their defeat by Octavian.',
    'julius caesar': 'Julius Caesar (100 to 44 BC) was a Roman general and statesman who conquered Gaul, won a civil war and became dictator of Rome, before being assassinated on the Ides of March, 44 BC.',
    'galileo': 'Galileo Galilei (1564 to 1642) was an Italian astronomer and physicist who improved the telescope, discovered Jupiter\'s four largest moons and supported the idea that Earth orbits the Sun, for which he was tried by the Inquisition.',
    'nikola tesla': 'Nikola Tesla (1856 to 1943) was a Serbian-American inventor and engineer best known for developing the alternating current (AC) electrical system and the induction motor.',
    'thomas edison': 'Thomas Edison (1847 to 1931) was an American inventor and businessman who developed the phonograph, a practical light bulb and early film cameras, and held over 1,000 patents.',
    'ada lovelace': 'Ada Lovelace (1815 to 1852) was an English mathematician who wrote what is seen as the first computer program, for Charles Babbage\'s planned Analytical Engine.',
    'alan turing': 'Alan Turing (1912 to 1954) was an English mathematician who laid the foundations of computer science, helped break the German Enigma code in World War II, and proposed the Turing test for machine intelligence.',
    'frida kahlo': 'Frida Kahlo (1907 to 1954) was a Mexican painter known for vivid self-portraits drawing on Mexican culture, pain and identity.',
    'vincent van gogh': 'Vincent van Gogh (1853 to 1890) was a Dutch Post-Impressionist painter whose works include The Starry Night and Sunflowers. He sold very few paintings in his lifetime and became famous after his death.',
    'mozart': 'Wolfgang Amadeus Mozart (1756 to 1791) was an Austrian composer and child prodigy who wrote over 600 works, including the operas The Magic Flute and The Marriage of Figaro.',
    'beethoven': 'Ludwig van Beethoven (1770 to 1827) was a German composer whose works, including nine symphonies, bridge the Classical and Romantic eras. He kept composing after becoming almost completely deaf.',
    'queen elizabeth ii': 'Elizabeth II (1926 to 2022) was Queen of the United Kingdom and other Commonwealth realms from 1952 to 2022, the longest reign of any British monarch (70 years).',
    'neil armstrong': 'Neil Armstrong (1930 to 2012) was an American astronaut and the first person to walk on the Moon, on 20 July 1969, during Apollo 11.',
    'stephen hawking': 'Stephen Hawking (1942 to 2018) was an English theoretical physicist known for work on black holes (Hawking radiation) and the book A Brief History of Time, who lived for decades with motor neurone disease.',
    'rosa parks': 'Rosa Parks (1913 to 2005) was an American civil rights activist whose refusal to give up her bus seat in Montgomery, Alabama, in 1955 sparked the Montgomery bus boycott.',
    'florence nightingale': 'Florence Nightingale (1820 to 1910) was a British nurse who reformed hospital care during the Crimean War and founded modern nursing.',
}
PEOPLE_ALIAS = {'einstein': 'albert einstein', 'newton': 'isaac newton', 'darwin': 'charles darwin', 'da vinci': 'leonardo da vinci', 'leonardo': 'leonardo da vinci',
                'shakespeare': 'william shakespeare', 'mandela': 'nelson mandela', 'martin luther king jr': 'martin luther king', 'mlk': 'martin luther king',
                'gandhi': 'mahatma gandhi', 'lincoln': 'abraham lincoln', 'napoleon bonaparte': 'napoleon', 'galileo galilei': 'galileo', 'tesla': 'nikola tesla',
                'edison': 'thomas edison', 'turing': 'alan turing', 'van gogh': 'vincent van gogh', 'wolfgang amadeus mozart': 'mozart', 'ludwig van beethoven': 'beethoven',
                'elizabeth ii': 'queen elizabeth ii', 'queen elizabeth': 'queen elizabeth ii', 'hawking': 'stephen hawking', 'curie': 'marie curie'}

RECIPES_MORE = {
    'omelette': dict(title='Basic omelette (serves 1, 5 minutes)',
                     ing=['2 to 3 eggs', 'a pinch of salt and pepper', 'a knob of butter', 'fillings (optional): grated cheese, ham, herbs, sautéed mushrooms or spinach'],
                     steps=['Beat the eggs with salt and pepper until just mixed.', 'Melt the butter in a non-stick pan over medium heat until it foams.',
                            'Pour in the eggs; as they set, push the edges to the middle with a spatula and tilt the pan so raw egg runs underneath.',
                            'When the top is almost set, scatter the filling over one half, fold the omelette over, and slide it onto a plate.'],
                     vegan={'2 to 3 eggs': '150 g silken tofu blended with 2 tbsp chickpea flour and a pinch of turmeric', 'a knob of butter': 'a little olive oil'}),
    'scrambled eggs': dict(title='Creamy scrambled eggs (serves 1, 5 minutes)',
                           ing=['2 to 3 eggs', 'a splash of milk (optional)', 'a knob of butter', 'salt and pepper'],
                           steps=['Beat the eggs with the milk, salt and pepper.', 'Melt the butter in a pan over low to medium heat.',
                                  'Add the eggs and stir slowly with a spatula, folding them as they set.', 'Take them off the heat while still slightly soft; they keep cooking.'],
                           vegan={}),
    'french toast': dict(title='French toast (serves 2, 15 minutes)',
                         ing=['2 eggs', '120 ml milk', '1 tsp sugar and a pinch of cinnamon', '4 slices of bread (slightly stale is best)', 'butter for the pan'],
                         steps=['Whisk the eggs, milk, sugar and cinnamon in a shallow dish.', 'Dip each slice for a few seconds on each side.',
                                'Fry in butter over medium heat for 2 to 3 minutes a side until golden.', 'Serve with fruit, maple syrup or honey.'], vegan={}),
    'guacamole': dict(title='Guacamole (serves 4, 10 minutes)',
                      ing=['2 ripe avocados', 'juice of 1 lime', 'half a small red onion, finely chopped', '1 tomato, chopped', 'a handful of coriander', 'salt', 'a little chilli (optional)'],
                      steps=['Mash the avocados with the lime juice and a pinch of salt.', 'Stir in the onion, tomato, coriander and chilli.', 'Taste and add more salt or lime.'], vegan={}),
}

from . import chat_kb as _KB    # noqa: E402
from . import chat_kb3 as _KB3  # noqa: E402

_KB3.RECIPES.update(RECIPES_MORE)
_KB.COMPARE.extend(c for c in _KB3.COMPARE_MORE if c not in _KB.COMPARE)
_KB.PROS_CONS.update(_KB3.PROS_CONS_MORE)
