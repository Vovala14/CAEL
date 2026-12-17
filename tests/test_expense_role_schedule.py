"""Regression checks for grounded expense records, speech roles and clock plans."""
import pytest

from test_reply_completion import chat, converse
from cael_unified import knowledge_query, local_contract, price_relation


@pytest.mark.parametrize("turns, required, forbidden", [
    (["For a workshop I'm buying 8 notebooks at $3 each, and the delivery charge is $5. What is the total cost?"],
     ["8 × $3", "$5", "$29 total"], ["$8 total"]),
    (["Three prints cost $4 each; two mounts cost $7 each. What's the combined price?"],
     ["3 × $4", "2 × $7", "$26 total"], []),
    (["I need 5 bottles at $4 each and my budget is $30. What will the bottles cost?"],
     ["5 × $4", "$20 total"], ["$50", "$34"]),
    (["Tell Nadia that I'll bring her bicycle back tomorrow."],
     ["Hi Nadia", "your bicycle", "tomorrow"], ["her bicycle"]),
    (["Tell Nadia that Jules will bring her bicycle back tomorrow."],
     ["Hi Nadia", "Jules", "her bicycle", "tomorrow"], ["your bicycle"]),
    (["Tell Elisa that I'll meet her Monday at 8 am.", "Actually Friday at 9 am. Keep the rest."],
     ["Hi Elisa", "meet you", "Friday", "9 am"], ["Monday", "8 am", "meet your"]),
    (["I have another appointment at that time. I need to turn down the invitation because of it. Draft a message to Omar."],
     ["Hi Omar", "another appointment", "can't accept"], ["need to turn down"]),
    (["I must leave at 9 am. Packing takes 15 minutes. Eating takes 20 minutes. Make a schedule starting as late as possible."],
     ["8:25am", "8:40am", "9am", "packing", "eating"], []),
    (["The appointment is at 4 pm. Driving takes 25 minutes. Finding parking takes 10 minutes. Make a schedule that ends by 4 pm."],
     ["3:25pm", "3:50pm", "4pm", "driving", "parking"], []),
    (["When should I start if I need to finish by 7 pm? Sorting takes 20 minutes; labeling takes 10 minutes."],
     ["6:30pm", "6:50pm", "7pm", "sorting", "labeling"], []),
    (["Explain in simple terms why metal feels colder than wood at the same temperature."],
     ["heat", "skin", "same temperature"], ["don't have reliable facts"]),
    (["The caterer charges $18 per guest plus a $24 kitchen fee. Calculate the bill."],
     ["how many", "guests"], ["$42"]),
    (["Tell Irene I will collect her from the airport on Monday at 5 pm.", "Actually at 6 pm, keep the day unchanged."],
     ["collect you", "airport", "Monday", "6 pm"], ["5 pm"]),
    (["Tell Rosa that I'll lend her the spare ladder tomorrow."],
     ["lend you the spare ladder", "tomorrow"], ["your the"]),
    (["The train departs at 6 pm. Walking takes twenty minutes. Packing takes an hour and 10 minutes. Make a schedule ending by 6 pm."],
     ["4:30pm", "4:50pm", "6pm", "70 minutes"], []),
])
def test_bound_deliverable(chat, turns, required, forbidden):
    answer = converse(chat, turns)[-1]["response"]
    assert all(word.casefold() in answer.casefold() for word in required), answer
    assert all(word.casefold() not in answer.casefold() for word in forbidden), answer


def test_ledger_source_and_nonexpenses():
    question = "4 stools at $12 each plus $8 for delivery. My budget is $100. What is the total?"
    lines = price_relation.expense_ledger(question, local_contract._MONEY, local_contract._RATE)
    assert len(lines) == 2
    assert sum(line.price * line.quantity for line in lines) == 56
    assert question[slice(*lines[0].quantity_span)] == "4 stools"
    assert question[slice(*lines[0].price_span)] == "$12 each"
    assert question[slice(*lines[1].price_span)] == "$8"
    assert not price_relation.expense_ledger("4 stools at $12 each or 5 chairs for $9 each. Which costs less?", local_contract._MONEY, local_contract._RATE)
    assert not price_relation.expense_ledger("I have 4 dogs. Admission is $12 each plus $8 for parking. What is the total?", local_contract._MONEY, local_contract._RATE)


def test_explanation_request_normalization():
    assert knowledge_query.canonical_question("Could you explain briefly why rainbows form?") == "why rainbows form?"
