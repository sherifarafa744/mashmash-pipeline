"""Daily +2h grace, unpublished draft storage, exact next-day restore."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
import carryover as co
import upload
from slot import parse

at = '2026-12-23T18:00:00.000Z'
next_at = '2026-12-24T18:00:00.000Z'
assert co.tomorrow(at) == next_at
assert co.tomorrow('2026-12-31T09:00:00.000Z') == '2027-01-01T09:00:00.000Z'
assert co.key(next_at) == 'carryover-2026-12-24-1800Z'


def fails(fn):
    try:
        fn()
    except (RuntimeError, ValueError):
        return
    raise AssertionError('should fail closed')


with TemporaryDirectory() as tmp:
    path = Path(tmp)
    src, dst = path / 'src', path / 'dst'
    src.mkdir()
    dst.mkdir()
    ep = {'title': 'original', 'mystery_slot': True, 'part_no': 2}
    (src / 'episode.json').write_text(json.dumps(ep))
    (src / 'episode_final.mp4').write_bytes(b'test finished reel')
    (src / 'thumb.jpg').write_bytes(b'test cover')
    (src / 'gate_flags.json').write_text('{"flags":["title_fallback"]}')
    archive = path / 'bundle.zip'
    assert co.pack(src, archive, at) == {'from_slot': at, 'to_slot': next_at}
    assert co.unpack(archive, dst, next_at)['to_slot'] == next_at
    assert json.loads((dst / 'episode.json').read_text()) == ep
    assert (dst / 'episode_final.mp4').read_bytes() == (src / 'episode_final.mp4').read_bytes()
    fails(lambda: co.unpack(archive, dst, '2026-12-24T09:00:00.000Z'))
    fails(lambda: co.unpack(archive, dst, '2026-12-25T18:00:00.000Z'))
    with zipfile.ZipFile(archive, 'a') as z:
        z.writestr('../outside.txt', 'must not unpack')
    fails(lambda: co.unpack(archive, dst, next_at))
    assert not (path / 'outside.txt').exists()
    draft = {'tag_name': co.key(next_at), 'draft': True, 'html_url': 'https://fixture.invalid/draft',
             'assets': [{'name': co.ASSET, 'state': 'uploaded', 'size': 190, 'id': 123}]}
    with patch.object(co, 'ROOT', src), patch.object(co, 'draft_for', side_effect=[None, draft]), \
         patch.object(co.subprocess, 'run') as gh, patch.dict(os.environ, {'GITHUB_SHA':'fixture'}):
        co.save(at)
        args = gh.call_args.args[0]
        assert args[:4] == ['gh', 'release', 'create', co.key(next_at)]
        assert '--draft' in args and '--latest' not in args
    with patch.object(co, 'releases', return_value=[dict(draft, draft=False)]):
        fails(lambda: co.draft_for(next_at))
    with patch.object(co, 'draft_for', return_value={'draft': True, 'assets': []}):
        fails(lambda: co.restore(next_at))

    threshold = parse(at).timestamp() + 7200
    with patch.object(upload, 'ROOT', src), patch.dict(os.environ, {'DAILY_DEFER_LATE':'1','PUBLISH_AT':at}):
        assert not upload.park_if_overdue(at, threshold - 1)
        assert not upload.park_if_overdue(at, threshold)
        assert not (src / 'daily_slot_deferred.json').exists()
        with patch.object(upload.time, 'time', return_value=threshold + 1), \
             patch.object(upload, 'access_token') as token, patch.object(upload.urllib.request, 'urlopen') as network:
            upload.main()
            token.assert_not_called()
            network.assert_not_called()
        assert json.loads((src / 'daily_slot_deferred.json').read_text())['publish_at'] == at

workflow = yaml.safe_load((ROOT / '.github' / 'workflows' / 'daily.yml').read_text())
steps = workflow['jobs']['episode']['steps']
assert [i for i, s in enumerate(steps) if s.get('id') == 'claim'][0] < [
    i for i, s in enumerate(steps) if 'carryover.py restore' in s.get('run', '')][0]
for s in steps:
    body = s.get('run', '')
    if body in ('python pipeline/main.py', 'python pipeline/celebrate.py'):
        assert "steps.carry_check.outputs.ready != 'true'" in s['if']
    if 'gh release create' in body or 'pipeline/log_episode.py' in body:
        assert s['if'] == "steps.publish_result.outputs.published == 'true'"
    if 'gh release delete' in body:
        assert '.isDraft == false' in body and 'startswith("reel-")' in body
print('overdue cutoff, draft privacy and exact next-day slot: OK')
