"""Reusable properties of choices, separated from their wording in a question."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Option:
    pattern: str
    advantage: str
    drawback: str
    goals: frozenset[str]


OPTIONS = (
    Option(r'(?:repair|mend|restore|refurbish|fix|reuse|repurpose)\b',
           'it keeps the parts that are still useful and can avoid the work of starting over',
           'it may cost more effort than expected if there is damage you cannot see at first',
           frozenset({'reuse', 'cost'})),
    Option(r'(?:make|build|buy|get|replace|design)\b.{0,48}\b(?:new|replacement|from scratch)\b',
           'it gives you control over what the finished thing needs to do',
           'it uses new material and can take longer to get working',
           frozenset({'control', 'reliability'})),
    Option(r'(?:share|show|post|publish|send|circulate)\b.{0,64}\b(?:early|unfinished|rough|first draft|work in progress|before)\b',
           'other people can point out omissions while there is still time to change the direction',
           'readers may act on an unfinished idea or mistake it for a firm commitment',
           frozenset({'feedback', 'speed'})),
    Option(r'(?:wait|finish|hold|revise|polish|check)\b.{0,72}\b(?:before|until|ready|clear\w*|finish\w*|complete|publish|draft)\b',
           'you can check the main claims and give people something coherent to act on',
           'you lose early feedback, and some rework may become more expensive',
           frozenset({'clarity', 'reliability'})),
    Option(r'(?:meet|talk|call|hold|run|demonstrate|discuss|explain|a|an|use|try)\b.{0,60}\b'
           r'(?:live|face[ -]to[ -]face|in[ -]person|calls?|video chats?|meetings?)\b|(?:call|meet)\b',
           'people can ask a follow-up as soon as something is unclear',
           'everyone needs a common time, and details can be lost afterward',
           frozenset({'feedback', 'speed'})),
    Option(r'(?:write|send|use|share|a|an|give)\b.{0,60}\b(?:e-?mails?|notes?|handout|written|checklist|document|recording)\b',
           'people can come back to the details at their own pace',
           'anyone who gets stuck may have to wait for an answer',
           frozenset({'record', 'clarity'})),
    Option(r'(?:borrow|rent|lend|share|swap)\b',
           'you can use something without taking on the cost and space of owning it',
           'availability may clash with when you need it, and someone has to look after returns',
           frozenset({'reuse', 'cost'})),
    Option(r'(?:buy|own|get|keep)\b.{0,55}\b(?:own|permanent|dedicated|equipment|tools?)\b',
           'it can be ready when you need it and set up the way you want',
           'you take on maintenance and storage even when nobody is using it',
           frozenset({'control', 'reliability'})),
    Option(r'(?:test|try|pilot|prototype|experiment|trial)\b|start with (?:a |an |one )?(?:pilot|trial|prototype|test)\b',
           'a small first version can reveal what people actually do before you commit more effort',
           'a short test may miss problems that only appear in regular use',
           frozenset({'feedback', 'cost'})),
    Option(r'(?:standardize|standardise|rotate|alternate|randomize|randomise|set one|use the same|follow one|'
           r'assign fixed|keep the same|make a fixed)\b',
           'people can predict how the next decision will be made and check that the rule is applied evenly',
           'the same rule can miss a real difference in what people need',
           frozenset({'clarity', 'fairness', 'reliability'})),
    Option(r'(?:move|adjust|change|adapt|decide case by case|make exceptions|let .* choose|offer .* choices?)\b',
           'you can adapt the result to needs that differ from one case to the next',
           'someone has to coordinate exceptions and explain decisions consistently',
           frozenset({'control', 'access'})),
    Option(r'(?:combine|bundle|group|consolidate|centralize|centralise|put everything)\b',
           'people can find several related things in one place and maintain fewer copies',
           'one crowded place or a single failure can affect everything it holds',
           frozenset({'clarity', 'cost'})),
    Option(r'(?:split|spread|separate|distribute|stagger|offer several)\b',
           'people have more than one point of access and demand need not all land in the same place',
           'each option has to be kept up and people may wonder which one to use',
           frozenset({'access', 'control'})),
)

GOALS = {
    'reuse': r'\b(?:reus\w*|less waste|reduc\w* waste|keep.{0,20}in use|save materials?|use what .+ already ha(?:s|ve))\b',
    'cost': r'\b(?:cheaper|low(?:er)? (?:costs?|spending)|sav\w* money|afford\w*|cost less)\b',
    'control': r'\b(?:flexib\w*|control|customi\w*|adjust\w*|fit individual needs)\b',
    'reliability': r'\b(?:reliab\w*|predictab\w*|dependab\w*|consi[st]\w*)\b',
    'feedback': r'\b(?:feedback|early reactions?|learn what works|questions? right away)\b',
    'clarity': r'\b(?:clarity|clear\w*|simple|simplicity|easy to follow|understand\w*)\b',
    'speed': r'\b(?:speed|faster|right away|immediately|quick(?:ly)?|time pressure)\b',
    'record': r'\b(?:a record|write it down|look back|refer back|read later)\b',
    'fairness': r'\b(?:fair\w*|equally|equal turns?|evenly)\b',
    'access': r'\b(?:access\w*|include\w*|participat\w*|reach more|different needs)\b',
}
