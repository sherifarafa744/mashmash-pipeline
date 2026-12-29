"""The scheduled and recovery jobs share a pinned slot and one durable attempt."""
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
import slot

morning = '2026-12-23T09:00:00.000Z'
evening = '2026-12-23T18:00:00.000Z'
assert slot.resolve('2026-12-23T04:20:00Z', '15,30,45 4 * * *') == morning
assert slot.resolve('2026-12-23T13:50:00Z', '15,30,45 13 * * *') == evening
# main 2026-12-28: a fire more than an hour past the end of its own cron window skips itself
# instead of pinning the slot it nominally belonged to - the 28 Dec 13:03Z morning fire pinned the
# already-served 09Z slot and the run went green with no build. These two lines used to assert
# that a 07:10Z and a 19:00Z fire still resolved to their slots.
for late, cron in (('2026-12-23T07:10:00Z', '15,30,45 4 * * *'),
                   ('2026-12-23T19:00:00Z', '15,30,45 13 * * *')):
    try:
        slot.resolve(late, cron)
    except slot.LateFire:
        pass
    else:
        raise AssertionError(late)
assert slot.resolve('2026-12-23T05:00:00Z', override='2026-12-23T11:00:00+02:00') == morning
assert slot.resolve('2026-12-23T14:00:00Z', override=evening) == evening
assert slot.claim_ref(morning) == 'refs/tags/slot-claim-2026-12-23-0900Z'
assert slot.claim_ref(morning) != slot.claim_ref(evening)
for schedule, override in [('15 7 * * *', ''), ('', '2026-12-23T09:15:00Z'), ('', '2026-12-23T09:00:00')]:
    try:
        slot.resolve('2026-12-23T05:00:00Z', schedule, override)
    except ValueError:
        pass
    else:
        raise AssertionError((schedule, override))

class Response(io.BytesIO):
    def __init__(self, payload, status):
        super().__init__(json.dumps(payload).encode())
        self.status = status

# Mock the atomic create semantics, including a failed earlier job leaving a valid ref.
refs = {}
calls = []
def github(req, timeout):
    calls.append(req.get_method())
    if req.get_method() == 'POST':
        payload = json.loads(req.data)
        if payload['ref'] in refs:
            raise HTTPError(req.full_url, 422, 'existing', None, None)
        refs[payload['ref']] = payload['sha']
        return Response(payload, 201)
    ref = 'refs/' + req.full_url.split('/git/ref/')[1]
    if ref in refs:
        return Response({'ref': ref}, 200)
    raise HTTPError(req.full_url, 404, 'not found', None, None)

with patch.dict(os.environ, {'GH_TOKEN':'test','GITHUB_REPOSITORY':'test/example'}):
    with patch.object(slot.urllib.request, 'urlopen', side_effect=github):
        assert slot.claim(morning, '1' * 40)
        assert not slot.claim(morning, '2' * 40)
        assert slot.claim(evening, '3' * 40)
    assert calls == ['POST', 'POST', 'GET', 'POST']
    assert refs[slot.claim_ref(morning)] == '1' * 40
    # main 2026-12-29: a refused or broken create is retried once, 30s later, before the
    # claim is called failed - a single HTTP 403 from the refs endpoint cost the 09Z slot its
    # whole build on 2026-12-29. The verification still decides, so a claim is never assumed.
    with patch.object(slot.time, 'sleep', lambda s: None):
        with patch.object(slot.urllib.request, 'urlopen', side_effect=URLError('mock transport error')) as api:
            try:
                slot.claim(evening, '4' * 40)
            except RuntimeError:
                pass
            else:
                raise AssertionError('unknown claim state must stop the build')
            assert [c.args[0].get_method() for c in api.call_args_list] == ['POST', 'POST', 'GET']
        # a 403 that clears on the retry is a claimed slot, not a lost one
        attempts = []
        def forbidden_then_ok(req, timeout):
            attempts.append(req.get_method())
            if len(attempts) == 1:
                raise HTTPError(req.full_url, 403, 'forbidden', None, None)
            return Response(json.loads(req.data), 201)
        with patch.object(slot.urllib.request, 'urlopen', side_effect=forbidden_then_ok):
            assert slot.claim('2026-12-24T09:00:00.000Z', '5' * 40)
        assert attempts == ['POST', 'POST']

workflow = yaml.safe_load((ROOT / '.github' / 'workflows' / 'daily.yml').read_text())
trigger = workflow[True] if True in workflow else workflow['on']
assert {entry['cron'] for entry in trigger['schedule']} == set(slot.SCHEDULE_SLOTS)
assert 'concurrency' not in workflow
job = workflow['jobs']['episode']
assert job['needs'] == 'resolve_slot'
assert job['concurrency']['group'] == 'daily-episode-${{ needs.resolve_slot.outputs.publish_at }}'
assert job['concurrency']['cancel-in-progress'] is False
for step in job['steps']:
    if step.get('run') in ('python pipeline/main.py', 'python pipeline/celebrate.py'):
        assert "steps.claim.outputs.acquired == 'true'" in step['if']
assert 'pipeline/slot.py target' not in '\n'.join(step.get('run', '') for step in job['steps'])
print('pinned slots and one durable build claim: OK')
