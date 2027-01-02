"""Written character identity, bounded redraw, and the long ending's timeline."""
import json
import os
# main 2026-12-30: this test pins the flat design's own rules; v3 is the
# default now, so ask for flat explicitly instead of asserting it by accident.
os.environ.setdefault("DESIGN", "flat")
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
import assemble
import character
import charcheck
with patch.dict(os.environ, {'CF_ACCOUNT_ID': 'test', 'CF_API_TOKEN': 'test'}):
    import gen_images

for idx in range(len(character.STYLES)):
    assert character.CHARACTER + '.' in character.build_prompt('A cat by a mirror', idx)
    assert character.CHARACTER + '.' in character.build_prompt('A cat by a mirror', idx, 'redraw')
    assert character.CHARACTER not in character.build_prompt('A mirror alone', idx, still=True)

cat = dict(coat='orange', eyes='amber', eyes_count=2, legs=4, scarf=True, muzzle='cream', belly='cream', fur='cartoon')
assert charcheck.identity_issues({'cats': [cat]}) == ([], [])
assert charcheck.identity_issues({'cats': [dict(cat, belly='hidden')]}) == ([], ['belly'])
assert charcheck.identity_issues(None)[1]
assert charcheck.identity_issues({'cats': []})[0]
assert charcheck.identity_issues({'cats': [dict(cat, coat='other', eyes='green', scarf=False,
                                               muzzle='other', fur='realistic')]})[0] == [
    'coat=other', 'eyes=green', 'scarf=False', 'muzzle=other', 'fur=realistic']
# main 2026-12-27: the counts are a hard number - a third eye or a fifth leg is off-model, and
# a missing count is unverified rather than clean.
assert charcheck.identity_issues({'cats': [dict(cat, eyes_count=3)]})[0] == ['eyes_count=3']
assert charcheck.identity_issues({'cats': [dict(cat, legs=5)]})[0] == ['legs=5']
assert charcheck.identity_issues({'cats': [dict(cat, eyes_count='2')]}) == ([], [])
assert 'eyes_count' in charcheck.identity_issues({'cats': [{k: v for k, v in cat.items()
                                                           if k != 'eyes_count'}]})[1]

# Four definite defects are redrawn exactly once each, one survives and is flagged.
# Unknown is logged without guessing a defect. A cat-free detail gets no identity redraw.
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / 'scenes').mkdir()
    scenes = [{'shot': 'wide'} for _ in range(7)]
    scenes[6]['shot'] = 'detail'
    for i in range(1, 8):
        (root / 'scenes' / f'scene{i}.png').write_bytes(b'fixture')
    first = [dict(scene=i, cats=[dict(cat, eyes='green')]) for i in (1, 2, 3, 4)]
    first += [dict(scene=5, cats=[cat])]
    second = [dict(scene=i, cats=[cat]) for i in (1, 2, 3)]
    second += [dict(scene=4, cats=[dict(cat, fur='realistic')])]
    # main 2026-12-29: scene 4 is still off-model after its one redraw, so the second draw runs
    # for it (a named defect, not only a crowd) and this is what it comes back with.
    third = [dict(scene=4, cats=[cat])]
    with patch.object(gen_images, 'ROOT', root), patch.object(gen_images, 'gen_one') as redraw, \
         patch.object(charcheck, 'vision_rows', side_effect=[first, second, third]) as vision:
        gen_images.character_fix({'scenes': scenes}, 0)
    assert [c.args[0] for c in redraw.call_args_list] == [1, 2, 3, 4, 4]
    assert [i for i, _ in vision.call_args_list[1].args[0]] == [1, 2, 3, 4]
    assert [i for i, _ in vision.call_args_list[2].args[0]] == [4]
    state = json.loads((root / 'scenes' / 'character_state.json').read_text())
    assert state['redrawn'] == [1, 2, 3, 4]
    assert [state['verdicts'][str(i)] for i in (1, 2, 3, 4, 5)] == ['clean'] * 5
    assert state['second_redraw'] == {'4': 'off-model: fur=realistic'}
    assert state['verdicts']['6'].startswith('unverified')
    assert state['verdicts']['7'] == 'detail'

# A 32s narration inside a 41s render used to leave 8.75s of question card.
q, teaser = assemble.closing_card_windows(41.0, 32.0, False, True)
assert q == (39.0, 41.0) and teaser is None
q, teaser = assemble.closing_card_windows(41.0, 32.0, True, True)
assert q[0] == 37.7 and q[1] < teaser[0] and teaser[1] == 41.0
q, _ = assemble.closing_card_windows(41.0, 39.0, False, True)
assert q[0] == 39.2 and q[1] - q[0] >= assemble.CARD_S - 1e-9
# main 2027-01-02: a voice that runs to the end of the episode no longer cancels the card.
q, _ = assemble.closing_card_windows(41.0, 41.0, False, True)
assert q is not None and q[1] - q[0] >= assemble.CARD_S - 1e-9
with patch.dict(os.environ, {'STATIC_RETRY': '1'}):
    d = [3.6, 2.3, 8.4]
    assert max(x / k for x, k in zip(d, assemble.piece_counts(d, [True] * 3, True))) <= 1.4 + 1e-8
print('character identity and closing timing: OK')
