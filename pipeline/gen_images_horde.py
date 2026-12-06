"""Fallback art source: AI Horde (Sherif 2026-12-06, quota-out days only).

Cloudflare Flux is the only real image source. When it refuses the FIRST image of a
slot with the daily-allocation 429, this module draws the same scenes from AI Horde
instead, so a slot is not lost. Guards the user set:

1. Fallback only: it runs only when Cloudflare fails on the first image (no image of
   this episode exists yet), never as a normal source, and never as a second attempt
   after a Horde success (a Horde build publishes or the slot drops).
2. It starts the moment that quota-out happens (the queue is the cost) and drops the
   slot rather than publishing late: every poll checks the deadline, publish_at minus
   HORDE_MARGIN_S (default 480s for assembly + upload), and exits non-zero when it is
   gone.
3. The episode is labelled: episode.json gets art_source="horde_fallback" and
   art_fallback=True, which log_episode.py writes into the log row and checklist.py
   prints as a warning.
4. Browser user-agent (Cloudflare answers 1010 without one), the largest size the
   anonymous queue actually accepts (512x896; anything over 576x576 needs kudos), then
   a lanczos upscale to 1080x1920 in ffmpeg.

Free, no account: the anonymous key is 0000000000. AI Horde claims no rights on the
outputs; each model carries its own licence (SD-family models are OpenRAIL-M, which
allows commercial use with use-based restrictions).
"""
import json, os, pathlib, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from character import image_prompt, scene_description  # noqa: E402

API = "https://aihorde.net/api/v2"
KEY = os.environ.get("HORDE_API_KEY", "0000000000")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
MODEL = os.environ.get("HORDE_MODEL", "Z-Image-Turbo")
WIDTH, HEIGHT, STEPS = 512, 896, 8
ROOT = pathlib.Path(__file__).resolve().parent.parent


def _call(url, body=None):
    hdr = {"Content-Type": "application/json", "apikey": KEY,
           "Client-Agent": "basbusa-pipeline:1.0", "User-Agent": UA, "Accept": "application/json"}
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=hdr)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def deadline() -> float:
    at = os.environ.get("PUBLISH_AT") or ""
    margin = float(os.environ.get("HORDE_MARGIN_S", "480"))
    try:
        import datetime as dt
        t = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() - margin
        return t
    except Exception:
        return time.time() + 3 * 3600  # no slot known: three hours, the longest a build can take


def submit(prompt: str) -> str:
    body = {"prompt": prompt, "params": {"width": WIDTH, "height": HEIGHT, "steps": STEPS,
                                         "n": 1, "sampler_name": "k_euler"},
            "nsfw": False, "r2": True, "models": [MODEL]}
    for attempt in range(3):
        try:
            return _call(f"{API}/generate/async", body)["id"]
        except Exception as e:
            print(f"horde submit failed ({attempt + 1}): {e}", flush=True)
            time.sleep(20)
    raise SystemExit("AI Horde would not accept the job")


def generate_all(ep: dict, style_idx: int) -> None:
    stop = deadline()
    (ROOT / "scenes").mkdir(exist_ok=True)
    jobs, order = {}, []
    for i, scene in enumerate(ep["scenes"], 1):
        prompt = image_prompt(scene_description(scene), style_idx)
        jobs[submit(prompt)] = i
        order.append(i)
    print(f"horde: {len(jobs)} job(s) queued on {MODEL} at {WIDTH}x{HEIGHT}, deadline in "
          f"{max(0, stop - time.time()) / 60:.0f} min", flush=True)
    got = {}
    while jobs:
        if time.time() > stop:
            raise SystemExit("AI Horde fallback ran out of time before the slot: the slot is dropped")
        for jid in list(jobs):
            try:
                c = _call(f"{API}/generate/check/{jid}")
            except Exception as e:
                print("horde check failed:", e, flush=True)
                continue
            if c.get("faulted"):
                raise SystemExit("AI Horde job faulted: the slot is dropped")
            if not c.get("done"):
                continue
            st = _call(f"{API}/generate/status/{jid}")
            gens = st.get("generations") or []
            if not gens:
                raise SystemExit("AI Horde returned no image: the slot is dropped")
            n = jobs.pop(jid)
            raw = ROOT / "scenes" / f"horde{n}.webp"
            req = urllib.request.Request(gens[0]["img"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                raw.write_bytes(r.read())
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-vf",
                            f"scale={1080}:{1920}:force_original_aspect_ratio=increase:flags=lanczos,"
                            f"crop={1080}:{1920}", "-frames:v", "1",
                            str(ROOT / "scenes" / f"scene{n}.png")], check=True)
            raw.unlink()
            got[n] = True
            print(f"horde scene {n} ok ({len(got)}/{len(order)})", flush=True)
        time.sleep(15)
    ep["art_source"] = "horde_fallback"
    ep["art_fallback"] = True
    ep["art_model"] = MODEL
    ep["art_size"] = f"{WIDTH}x{HEIGHT}"
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("horde: all scenes drawn from the fallback source (low resolution, upscaled)", flush=True)
