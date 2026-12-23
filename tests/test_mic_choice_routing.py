"""Prices in a shopping decision are constraints and option facts, not operands."""
import pytest

from test_reply_completion import chat, converse


@pytest.mark.parametrize('prompt,winner,price', [
    ('I can spend up to $60. Atlas costs $75. Cedar costs $48. Flint costs $90. Which mic should I buy, and why?', 'Cedar', '$48'),
    ('Budget: $60\n- Atlas mic: $75\n- Cedar mic: $48\n- Flint mic: $90\nPick a mic and tell me why.', 'Cedar mic', '$48'),
    ('My budget is $60. Options: Atlas ($55), Cedar ($82), or Flint ($95). Which one fits my budget and why?', 'Atlas', '$55'),
    ('Nothing over $60. Atlas costs $75, Cedar costs $70, and Flint costs $90. Which one should I buy?', '', '$60'),
])
def test_budget_mic_routes_to_choice(chat, prompt, winner, price):
    reply = converse(chat, [prompt])[-1]
    assert reply['route'] == 'chat/structured-message-tasks', reply['response']
    assert reply['completion']['request']['tasks'][0]['action'] == 'decide'
    if winner:
        assert f"I'd choose {winner}" in reply['response'] and price in reply['response'], reply['response']
    else:
        assert 'No option' in reply['response'] and price in reply['response'], reply['response']
    assert 'solver_result' not in reply
    assert not any(row['route'].startswith(('helper/arithmetic', 'chat/reason-arith', 'chat/native-arithmetic'))
                   for row in reply['completion']['candidates'])


def test_explicit_total_still_uses_a_math_solver(chat):
    reply = converse(chat, ['What is 75 + 48 + 90?'])[-1]
    assert reply.get('solver_result', {}).get('result') == '213'


def test_budget_choice_uses_prior_turn_prices_without_running_general_draft(chat, monkeypatch):
    turns = [
        {'role': 'user', 'content': 'Atlas costs $75. Cedar costs $48. Flint costs $90.'},
        {'role': 'assistant', 'content': 'Those are the three prices.'},
        {'role': 'user', 'content': 'My budget is $60. Which mic should I buy? Tell me why.'},
    ]

    def should_not_run(*args, **kwargs):
        pytest.fail('A grounded budget choice should not enter the general draft or arithmetic pipeline')

    monkeypatch.setattr(chat, '_draft', should_not_run)
    reply = chat.respond(turns, mode='chat', seed=137)
    assert "I'd choose Cedar" in reply['response'] and '$48' in reply['response']
