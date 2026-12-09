"""Build the cross-post kit for the episode that was just uploaded.

Writes social/caption.txt (Egyptian Arabic caption + hashtags), social/meta.json
and, when the build left an .ass behind, social/captions.srt next to the final
mp4. The workflow then attaches episode_final.mp4 + caption.txt (+ captions.srt)
to a GitHub Release so a browser-driving agent can curl them. Never fails the
run. No exact counts, no personal details, no links (Instagram captions do not
make links clickable).

Standalone episodes (Sherif 2026-12-03/04) have no part number and no
cliffhanger: the caption carries the title, the episode's own comment question
and the follow line, never "الجزء N".
"""
import json, pathlib, random, datetime, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "social"

HOOKS = [
    "استنى لآخر ثانية! 😱",
    "بسبوسة وقعت في مصيبة جديدة 🐱",
    "تفتكر هتعدي منها؟ 👀",
    "الحكاية دي مش هتنساها 🎬",
    "كل جزء بينتهي في أحلى لحظة! 🔥",
]
HOOKS_STANDALONE = [
    "استنى لآخر ثانية! 😱",
    "بسبوسة في مصيبة جديدة 🐱",
    "تفتكر هتعدي منها؟ 👀",
    "حكاية كاملة في ثواني 🎬",
    "من أول ثانية هتفضل باصص 👀",
]
TAGS_BASE = ["#بسبوسة", "#حكايات_بسبوسة", "#قصص_قطط", "#قطط", "#حكايات",
             "#حكايات", "#ريلز", "#مصر"]
TAGS_EXTRA = ["#قطه_كيوت", "#كرتون", "#قصص_مصورة", "#تريند", "#شورتس", "#قصص_حيوانات"]


def build(ep: dict) -> str:
    rnd = random.Random(ep.get("title", ""))
    vote = ep.get("vote") or {}
    standalone = bool(ep.get("standalone")) or ep.get("part") in (0, None)
    hook = rnd.choice(HOOKS_STANDALONE if standalone else HOOKS)
    lines = [hook, ep.get("title", "").strip()]
    if ep.get("celebration"):
        lines.append("بسبوسة بتشكركم على حبكم! 🎉 تحبوا الحكاية الجاية تكون عن إيه؟ قولولنا في الكومنتات")
    elif standalone:
        q = (ep.get("end_question") or "").strip()
        if q:
            lines.append(f"{q} قولولنا في الكومنتات 👇")
    else:
        lines.append(f"الجزء {ep.get('part', 1)} من حكايات بسبوسة")
        if ep.get("cliffhanger"):
            lines.append(ep.get("cliffhanger", "").strip())
        if vote.get("question"):
            lines.append(f"{vote['question']} {vote.get('option_a', '')} ولا {vote.get('option_b', '')}؟ اكتبوا في الكومنتات 👇")
    lines.append("تابعونا عشان حكاية جديدة كل يوم 🐱 اليوتيوب: @HekayatBasbusa")
    tags = TAGS_BASE + rnd.sample(TAGS_EXTRA, 3)
    return "\n\n".join(l for l in lines if l) + "\n\n" + " ".join(tags) + "\n"


def _stamp(ms: int) -> str:
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(ass_path: pathlib.Path, out_path: pathlib.Path) -> int:
    """Plain .srt from the burned-in captions, one cue per on-screen moment.

    The build places the Arabic line and its English line as separate ASS events
    with the same timing, so cues are grouped by (start, end) and both languages
    go into one cue, Arabic first. Override tags are stripped; the result is a
    clean subtitle track for the YouTube upload and for cross-posting."""
    import pysubs2
    subs = pysubs2.load(str(ass_path))
    tag = re.compile(r"\{[^}]*\}")
    cues, order = {}, []
    for line in subs:
        raw = (line.text or "").strip()
        if not raw or raw.startswith("Comment"):
            continue
        # Main 2026-12-09: a vector drawing is a shape, not words. The caption plate and the
        # PART 2 dim overlay carry their path OUTSIDE the override braces, so stripping tags
        # left "m 0 0 l 1080 0 1080 1920 0 1920" in the subtitle track and the player wrapped
        # that line, so the real words arrived cut off ("pa"). Skip any event that draws.
        if "\\p1" in raw or re.match(r"^m\s+-?\d", raw):
            continue
        text = tag.sub("", raw).replace("\\N", " ").replace("\u200f", "")
        text = " ".join(text.split())
        if not text:
            continue
        key = (int(line.start), int(line.end))
        if key not in cues:
            cues[key] = []
            order.append(key)
        if text not in cues[key]:
            cues[key].append(text)
    with out_path.open("w", encoding="utf-8") as f:
        for i, key in enumerate(order, 1):
            start, end = key
            if end <= start:
                end = start + 1200
            f.write(f"{i}\n{_stamp(start)} --> {_stamp(end)}\n{' | '.join(cues[key])}\n\n")
    return len(order)


def main() -> None:
    try:
        ep = json.loads((ROOT / "episode.json").read_text())
        OUT.mkdir(exist_ok=True)
        (OUT / "caption.txt").write_text(build(ep), encoding="utf-8")
        meta = {
            "title": ep.get("title"), "part": ep.get("part"),
            "celebration": bool(ep.get("celebration")),
            "standalone": bool(ep.get("standalone")),
            "built_at": datetime.datetime.utcnow().isoformat() + "Z"}
        try:
            ass = ROOT / "episode.ass"
            if ass.exists():
                n = write_srt(ass, OUT / "captions.srt")
                meta["srt_cues"] = n
                print(f"captions.srt written ({n} cues)")
        except Exception as e:
            print("srt export failed (non-fatal):", e)
        (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print("social kit written")
    except Exception as e:
        print("social kit failed (non-fatal):", e)


if __name__ == "__main__":
    main()
