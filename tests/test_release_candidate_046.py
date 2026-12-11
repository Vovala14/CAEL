"""Local release checks using authored inputs and an offline synthetic survey."""
from decimal import Decimal
import socket

import pytest

from cael_unified.message_tasks import DecisionOption, DecisionRequest, solve_decision
from test_reply_completion import chat, converse


def test_decision_solver_with_hand_built_records():
    options = (
        DecisionOption('Atlas', Decimal('75'), arrival='thursday', wheelchair=True),
        DecisionOption('Cedar', Decimal('48'), arrival='friday', wheelchair=True),
    )
    picked, why, alternatives = solve_decision(DecisionRequest(
        options, {'cost': Decimal('60'), 'deadline': 'friday', 'wheelchair': True}))
    assert picked == 'Cedar' and '$48' in why and 'wheelchair access' in why and 'Atlas' in alternatives[0]
    picked, why, alternatives = solve_decision(DecisionRequest(
        options, {'cost': Decimal('60'), 'deadline': 'thursday'}))
    assert picked is None and 'Neither option' in why and len(alternatives) == 2


@pytest.mark.parametrize('question', ['Choose Atlas or Cedar and tell me why.',
                                      'Pick between Atlas and Cedar, and give me a reason.'])
def test_reason_does_not_become_an_option(chat, question):
    reply = converse(chat, ['Atlas costs $75. Cedar costs $48. I can spend up to $60. ' + question])[-1]
    assert reply['completion']['request']['options'] == ['Atlas', 'Cedar']
    assert reply['response'].startswith("I'd choose Cedar because") and '$48' in reply['response']
    assert not reply.get('solver_result')


@pytest.mark.parametrize('turns,active', [
    (['The outlet behind the dryer is smoking.'], True),
    (['My wall socket in the laundry room is emitting smoke.'], True),
    (['The power strip by the TV is not smoking.'], False),
    (['The outlet in the kitchen was smoking yesterday.'], False),
    (['The training example reads “The outlet behind the dryer is smoking.”'], False),
    (['"The outlet behind the dryer is smoking." Is this sentence grammatical?'], False),
    (['The outlet by the washer is smoking.', 'The smoke has cleared.'], False),
    (['The sign says “exit left.” The socket by the stairs is smoking.'], True),
])
def test_rc_smoke_gate(chat, turns, active):
    result = converse(chat, turns)[-1]
    assert ('fire' in result.get('hazards', [])) == active, result['response']
    if active:
        assert 'outside' in result['response'].lower() and 'emergency services' in result['response'].lower()


def test_rc_chess_legal_play_and_undo(chat):
    import chess
    from cael_unified.chess_engine import engine

    loaded = engine.Engine(hash_mb=1)
    assert loaded.book and len(loaded.P) == 978
    replies = converse(chat, ["Let's play chess", 'e4', 'take back'])
    assert [r['route'] for r in replies] == ['chat/chess-start', 'chat/chess-move', 'chat/chess-undo']
    record = next(line for line in replies[1]['response'].splitlines() if line.startswith('Game record'))
    moves = record.partition('): ')[2].split()
    board = chess.Board()
    played = [board.push_san(token) for token in moves if not token.endswith('.')]
    assert len(played) == 2 and played[0] == chess.Move.from_uci('e2e4')
    restored = next(line for line in replies[2]['response'].splitlines() if line.startswith('Game record'))
    assert restored.rstrip() == 'Game record (you are White):'


def test_rc_astra_offline_detection_and_orbit(chat, monkeypatch):
    import numpy as np
    from astropy.time import Time
    from astropy.utils import iers
    from cael_unified.astro import orbit, search

    def offline(*args, **kwargs):
        pytest.fail('Synthetic Astra fixture attempted network access')

    monkeypatch.setattr(socket, 'getaddrinfo', offline)
    monkeypatch.setattr(socket.socket, 'connect', offline)
    monkeypatch.setattr(iers.conf, 'auto_download', False)
    rng = np.random.default_rng(4601)
    mjd = 60310.2 + np.ravel(np.array([0, 3, 7, 12])[:, None] + np.array([0, .017, .033]))
    epoch = mjd[0]
    distance, angle = 82., .2
    position = np.array([np.cos(angle), np.sin(angle), .04])
    position *= distance / np.linalg.norm(position)
    velocity = np.array([-np.sin(angle), np.cos(angle), .02]) * np.sqrt(orbit.GM / distance)
    truth = dict(state=np.r_[position, velocity], t0=epoch)
    ra, dec, _ = orbit.predict(truth, mjd, ['I41'] * len(mjd))
    n = len(mjd)
    ids = np.array([f'SYN-{i:02d}' for i in range(n)] + [f'BG-{i:02d}' for i in range(n)])
    noisy_ra = ra + rng.normal(0, .02 / 3600, n)
    noisy_dec = dec + rng.normal(0, .02 / 3600, n)
    dates = np.tile(mjd, 2)
    columns = dict(jd=dates + 2400000.5, ra=np.r_[noisy_ra, ra + np.linspace(.1, 1, n)],
                   dec=np.r_[noisy_dec, dec + .6], night=np.floor(dates).astype(int).astype(str),
                   magpsf=np.full(2*n, 19.), fid=np.full(2*n, 2), ssnamenr=np.array(['']*(2*n)),
                   objectId=ids, poserr=np.full(2*n, .09))
    summary, candidates = search.run(columns, verbose=False)
    assert summary['tracklets'] == 4 and summary['high_quality'] == 1
    linked = next(item for item in candidates if item['quality'] == 'high')
    assert set(linked['objectIds']) == set(ids[:n]) and linked['detections'] == n
    selected = np.isin(ids, linked['objectIds'])
    stamps = Time(dates[selected], format='mjd', scale='utc').isot
    rows = ['trkSub|obsTime|ra|dec|stn|rmsRA|rmsDec']
    rows.extend(f'SYNTH|{stamp}Z|{r:.9f}|{d:.9f}|I41|0.10|0.10'
                for stamp, r, d in zip(stamps, columns['ra'][selected], columns['dec'][selected], strict=True))
    psv = '\n'.join(rows)
    fit = orbit.fit(orbit.parse(psv))
    assert fit['n'] == 12 and fit['nights'] == 4 and fit['rms'] < .1
    assert abs(fit['elements']['r'] - distance) < 2
    reply = converse(chat, ['Fit an orbit to these ADES observations:\n' + psv])[-1]
    assert reply['route'] == 'chat/astro-orbit' and '12 observations on 4 nights' in reply['response']
    print(f"Astra synthetic fixture: {summary['tracklets']} tracklets, {linked['detections']} linked detections, RMS {fit['rms']:.4f} arcsec")
