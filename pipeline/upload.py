"""Upload to YouTube with the Data API resumable protocol + OAuth refresh token.

PUBLIC uploads approved by the channel owner (WhatsApp 2026-11-25).

videos.insert has its own bucket: 100 uploads/day/project (post-Jun-2026).
OAuth consent screen must be 'In production' or refresh tokens die in 7 days.
With PUBLISH_AT the video is uploaded private and scheduled (publishAt).
"""
import datetime as dt, json, os, pathlib, re, sys, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import music as music_lib
from slot import DAILY_LATE_GRACE_S

def access_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(urllib.request.Request(
            "https://oauth2.googleapis.com/token", data=body), timeout=60) as r:
        return json.load(r)["access_token"]

def status_block() -> dict:
    """PUBLISH_AT (ISO UTC, set by the workflow) = build ahead, upload private
    and let YouTube flip it public at exactly that time. Unset = public now."""
    st = {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    at = os.environ.get("PUBLISH_AT")
    mode = os.environ.get("UPLOAD_MODE")
    if mode == "hold":  # private, NO YouTube schedule; this job flips it public at the slot
        st = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    elif at and mode != "direct":
        st = {"privacyStatus": "private", "publishAt": at, "selfDeclaredMadeForKids": False}
    return st

LIMIT = 100  # YouTube's title limit
ARABIC_TITLE_MAX = 55
# A title must never end on one of these (main 2026-12-13: "...Vanished on Port" went out).
DANGLING = {"on", "in", "at", "to", "of", "and", "or", "the", "a", "an", "with", "for", "by",
            "from", "into", "onto", "over", "under", "after", "before", "as", "but", "so",
            "than", "then", "when", "while", "its", "his", "her", "their", "our", "my", "your",
            # main 2026-12-22: an Arabic half that ends on a preposition reads as broken too, and
            # the 09Z title was about to publish as "... المستحيل في | Basbusa Climbs ...".
            "في", "من", "على", "الى", "إلى", "مع", "عن", "بين", "عند", "قبل", "بعد",
            "فوق", "تحت", "حتى", "لما", "زي"}


def _ends_clean(text: str) -> bool:
    words = (text or "").strip().split()
    if not words:
        return False
    return words[-1].strip(".,!?،؛:\"'()[]").lower() not in DANGLING


MIN_ARABIC = 40  # the shortest Arabic half worth publishing beside a full English sentence


def _english_ok(text: str) -> bool:
    """Whether a phrase can stand as the English half.

    main 2026-12-20: the 15Z Short published as "بسبوسة: ... | Basbusa" - the colon clause of
    "Basbusa: The storm is fierce ..." is just the channel name, and the all-or-nothing builder
    took it because it fit. An English half is a phrase about the story, never the name alone."""
    words = [w for w in (text or "").split() if any(c.isalpha() for c in w)]
    if len(words) < 3:
        return False
    if (text or "").strip().strip(".:!|").lower() in ("basbusa", "بسبوسة"):
        return False
    return _ends_clean(text)


def _trim_to(text: str, room: int) -> str:
    """The longest whole-word prefix of the Arabic inside `room`, keeping her name.

    Only used to make room for the full English sentence, which is the format Sherif asked for:
    the Arabic half gives way, never the English one and never her name."""
    text = (text or "").strip()
    if len(text) <= room:
        return text
    # main 2026-12-22: the 09Z title published as "... المستحيل في الأ | Basbusa Climbs ..." - the
    # cut fell inside the last word (الأقصر), and _ends_clean only knows a fixed list of stop
    # words, so a half word survived. A cut is now always at a space boundary.
    cut = text[:room]
    if not cut.endswith(" "):
        cut = cut.rsplit(" ", 1)[0] if " " in cut else ""
    cut = cut.rstrip()
    while cut and not _ends_clean(cut):
        if " " not in cut:
            return ""
        cut = cut.rsplit(" ", 1)[0].rstrip()
    cut = cut.strip(" -–—|,،")
    if SUBJECT_AR not in cut or len(cut.split()) < 3:
        return ""
    return cut


def fit_title(base: str, en: str, limit: int = LIMIT) -> str:
    """Arabic title, then the English one only when it fits WHOLE (main 2026-12-13).

    The old builder dropped one English word at a time until the line fit, which is how
    "...Vanished on Port" was uploaded: inside 100 characters, but a sentence cut in the middle
    of a place name. The English half is now all-or-nothing: the full English, else its first
    clause (up to a " | " or ":" separator), else the part before the first comma, else no
    English at all. The Arabic title is never truncated, and the result is always <= the limit
    and never ends on a dangling word.
    """
    base = (base or "").strip()
    en = (en or "").strip()
    if not en:
        return base
    cands = [en]
    head = re.split(r"\s*[|:]\s*", en)[0].strip()
    if head and head != en:
        cands.append(head)
    comma = en.split(",")[0].strip()
    if comma and comma not in cands:
        cands.append(comma)
    for c in cands:
        if not _english_ok(c):
            continue  # a clause that is only her name is not an English half
        t = f"{base} | {c}"
        if len(t) <= limit:
            return t
    # The full English sentence is what the format wants, so the Arabic gives way for it rather
    # than the English being dropped to a bare name.
    if _english_ok(en):
        room = limit - 3 - len(en)
        if room >= MIN_ARABIC:
            cut = _trim_to(base, room)
            if cut:
                return f"{cut} | {en}"
    return base


def assert_title(title: str, limit: int = LIMIT) -> str:
    """The one place a title is allowed to leave this module: it is inside the limit and its
    English half does not dangle. Fails the upload rather than publishing a cut sentence."""
    title = (title or "").strip()
    if len(title) > limit:
        raise SystemExit(f"title over YouTube's {limit}-character limit ({len(title)}): {title!r}")
    if " | " in title:
        en = title.split(" | ", 1)[1]
        if not _ends_clean(en):
            raise SystemExit(f"title's English half ends on a dangling word: {title!r}")
    return title


SUBJECT_AR = "بسبوسة"
SUBJECT_EN = "Basbusa"


def subject_in_story(ep) -> bool:
    """Is Basbusa actually in this story? Every story episode names her in the narration, the cast
    line or the opening line; a celebration names her in its title. Used to decide whether the
    title has to name her (main 2026-12-14)."""
    bits = [ep.get("opening_line") or "", (ep.get("mystery") or {}).get("image_cast") or "",
            ep.get("surprise") or "", ep.get("surprise_en") or ""]
    for sc in ep.get("scenes") or []:
        bits += [sc.get("narration") or "", sc.get("caption") or "", sc.get("line") or ""]
    blob = " ".join(bits)
    return SUBJECT_AR in blob or SUBJECT_EN.lower() in blob.lower()


def assert_subject(ep, title: str) -> str:
    """A title must name its subject (main 2026-12-14).

    "بتوقف كارثة القصب في سكة حديد المنيا" named nobody, so it read as a fragment of a sentence
    with the actor missing. The Arabic half must name بسبوسة whenever she is in the story, and the
    English half must carry the same subject when there is one. Deterministic: the string is there
    or it is not, so it fails the upload rather than publishing a subjectless title.
    """
    if not subject_in_story(ep):
        return title
    arabic = title.split(" | ", 1)[0]
    if SUBJECT_AR not in arabic:
        raise SystemExit(f"title does not name its subject ({SUBJECT_AR}): {title!r}")
    # The English half is any pipe segment with Latin letters, except a bare part marker. Reading
    # only the LAST segment is how the 2026-12-21 18Z title lost both its English sentence and its
    # part number: the title ended "| Who saves Basbusa in Rashid? | Part 1", the check demanded
    # "Basbusa" inside "Part 1", failed, and the fallback published the Arabic alone.
    latin = [seg.strip() for seg in title.split(" | ")[1:]
             if any(c.isascii() and c.isalpha() for c in seg)
             and not re.fullmatch(r"(?:Part|الجزء)\s*\d+", seg.strip(), re.I)]
    if latin and SUBJECT_EN.lower() not in " ".join(latin).lower():
        raise SystemExit(f"title's English half does not name the subject ({SUBJECT_EN}): {title!r}")
    return title


def _flag_title(reason: str, flag: str = "title") -> None:
    """Record a title problem as a gate flag instead of failing the build (main 2026-12-14)."""
    print("TITLE FLAG:", reason, flush=True)
    try:
        path = pathlib.Path("gate_flags.json")
        data = json.loads(path.read_text()) if path.exists() else {"flags": []}
        flags = data.get("flags") or []
        if flag not in flags:
            flags.append(flag)
        data["flags"] = flags
        path.write_text(json.dumps(data), encoding="utf-8")
    except Exception as e:
        print("title flag not recorded:", e, flush=True)


# Short place labels for a deterministic bilingual title, most specific first.
TITLE_PLACES = (
    ("خان الخليلي", "Khan El Khalili"), ("السيدة زينب", "Sayeda Zeinab"),
    ("الصحراء البيضاء", "the White Desert"), ("وادي الريان", "Wadi El Rayan"),
    ("الكرنك", "Karnak"), ("رشيد", "Rashid"), ("ميت غمر", "Mit Ghamr"),
    ("المنصورة", "Mansoura"), ("منصورية", "Mansoura"), ("القاهرة", "Cairo"),
    ("الجيزة", "Giza"), ("الإسكندرية", "Alexandria"), ("طنطا", "Tanta"),
    ("الأقصر", "Luxor"), ("أسوان", "Aswan"), ("سيوة", "Siwa"),
    ("بلطيم", "Baltim"), ("المنيا", "Minya"), ("الفيوم", "Fayoum"),
    ("بورسعيد", "Port Said"), ("دمياط", "Damietta"), ("السويس", "Suez"),
    ("دمنهور", "Damanhur"), ("بني سويف", "Beni Suef"), ("كوم أمبو", "Kom Ombo"),
    ("إدفو", "Edfu"), ("العريش", "Al Arish"), ("مرسى مطروح", "Marsa Matruh"),
)


def title_place(setting):
    return next((("المنصورة" if ar == "منصورية" else ar, en)
                 for ar, en in TITLE_PLACES if ar in (setting or "")), None)


def fallback_title_pair(setting, part_no=None, thing=None, thing_en=None):
    """The bilingual fallback title: the story's own trouble in the place, never the place alone.

    main 2026-12-24: "بسبوسة في بورسعيد" names a place and nothing happens in it. A fallback that
    carries an event ("بسبوسة والنورس في بورسعيد | Basbusa and the Seagull in Port Said") is just as
    short, still bilingual, and still passes complete_title_pair. Without a thing it degrades to
    the place-only pair that already shipped.
    """
    ar, en = title_place(setting) or ("مصر", "Egypt")
    thing, thing_en = (thing or "").strip(), (thing_en or "").strip()
    if not (thing and thing_en):  # a thing on one half only reads as two different titles
        thing = thing_en = ""
    title = f"بسبوسة و{thing} في {ar}" if thing else f"بسبوسة في {ar}"
    english = f"Basbusa and the {thing_en} in {en}" if thing_en else f"Basbusa in {en}"
    if part_no in (1, 2):
        title += f" | الجزء {part_no}"
        english += f" | Part {part_no}"
    return title, english


# a danger_kind can open on a substance instead of an antagonist ("ميه غرقانة وسقف طيني بيهد");
# naming water in the title says less than the place does, so those keep the place-only fallback
TITLE_THING_SKIP = ("ميه", "مية", "مياه", "ماء", "نار", "ريح", "رمل", "طين", "تراب")


def title_thing(premise=None, ep=None):
    """(Arabic, English) noun for the fallback title, taken from the story's own trouble.

    main 2026-12-24: the premise's danger_kind opens with the thing that makes the trouble
    ("نورس طماع ومزعج يصر على خطف الطعام" -> النورس), and the premise id ends with its English word
    ("port-said-ferry-seagull" -> Seagull). Both are read off the episode's own record: no model
    call, nothing to fail at the last minute before a slot.
    """
    premise = premise or {}
    # main 2026-12-27: a premise can name its own pair. The 20:00 long published as
    # "بسبوسة والاتهام في القاهرة | Basbusa and the Clock in Cairo": the Arabic half came from the
    # first word of danger_kind (an accusation) and the English half from the last word of the
    # premise id ("clock"), so the two halves said different things.
    ar = str(premise.get("title_thing_ar") or "").strip()
    en = str(premise.get("title_thing_en") or "").strip()
    if ar and en:
        return ar, en
    ar = ""
    first = re.split(r"[\s،,.:;(]", str(premise.get("danger_kind") or "").strip())[0].strip()
    if len(first) >= 3 and first not in TITLE_THING_SKIP:
        ar = first if first.startswith("ال") else "ال" + first
    en = ""
    pid = str(premise.get("id") or (ep or {}).get("premise_id") or "").strip()
    last = pid.split("-")[-1].strip() if pid else ""
    if len(last) >= 3 and last.isalpha():
        en = last.capitalize()
    # main 2026-12-27: the two halves are read off two different fields, so they can describe two
    # different things. The pair is used only when the Arabic thing is the concrete trouble the
    # premise states in `problem` - the same event the English word comes from. Otherwise the
    # fallback title names the place alone, which is always matched.
    body = str(premise.get("problem") or "")
    if ar and en and body:
        stem = ar[2:] if ar.startswith("ال") else ar
        if stem and stem not in body:
            print(f"title: dropping the fallback thing ({ar} / {en}) - the Arabic half is not the "
                  "trouble the premise states, so the halves would disagree", flush=True)
            return "", ""
    return ar, en


# main 2026-12-28: the English half has to say what the Arabic half says. Two days in a row the
# script wrote an English title about a different thing - "Who clears Basbusa in Cairo Market?" for
# «مين يكشف سر ساعة العتبة بالقاهرة؟» - and the episode published with two titles that disagreed.
# A concept word present in the Arabic must have its equivalent in the English; when it does not,
# the English half is dropped and the Arabic ships alone with its part marker.
TITLE_CONCEPT_WORDS = {
    "سر": ("secret",),
    "ساعة": ("clock", "watch"),
    "سوق": ("market", "souq", "souk"),
    "مفتاح": ("key",),
    "لغز": ("mystery", "riddle", "puzzle"),
    "خريطة": ("map",),
    "كنز": ("treasure",),
    "رسالة": ("message", "letter"),
    "مرآة": ("mirror",),
    "باب": ("door", "gate"),
    "قصر": ("palace",),
    "بحر": ("sea", "beach"),
    "مدرسة": ("school",),
    "عجلة": ("wheel",),
    "فرن": ("oven", "bakery"),
    "مصباح": ("lamp",),
    "تمساح": ("crocodile", "crocodiles", "croc"),
    "غراب": ("crow", "ghorab"),
    "عصفور": ("bird", "sparrow"),
    "سمكة": ("fish",),
    "قطة": ("cat",),
}
# A place can be named by the district or by the city around it: «العتبة بالقاهرة» reads as Ataba
# or as Cairo in English, and either one tells the viewer where they are.
TITLE_PLACE_WORDS = {
    "القاهرة": ("cairo", "ataba"),
    "العتبة": ("ataba", "cairo"),
    "الإسكندرية": ("alexandria",),
    "المنصورة": ("mansoura",),
    "بورسعيد": ("port said", "portsaid"),
    "رشيد": ("rosetta", "rashid"),
    "سيوة": ("siwa",),
    "أسوان": ("aswan",),
    "الأقصر": ("luxor",),
}


def _says_word(low: str, equivalents) -> bool:
    """True when the English half names this concept, allowing a short form of the same word.

    main 2026-12-29: "croc" for "crocodile" dropped a correct English half on the 09Z Short
    (Og-xMB--7Hk published Arabic-only). An English word that starts with the first four letters
    of the equivalent now counts - croc/crocodile, dino/dinosaur, hippo/hippopotamus - and the
    rule only applies when the equivalent is itself at least four letters, so "cat" and "key"
    keep their exact match and "catalog" cannot stand in for "cat".
    """
    if any(e in low for e in equivalents):
        return True
    words = re.findall(r"[a-z']+", low)
    for e in equivalents:
        if len(e) < 4:
            continue
        stem = e[:4]
        if any(len(w) >= 4 and w[:4] == stem for w in words):
            return True
    return False


def title_pair_matches(ar: str, en: str) -> list:
    """Concepts the Arabic half names that the English half does not (empty list = it matches)."""
    low = (en or "").lower()
    missing = []
    for word, equivalents in {**TITLE_CONCEPT_WORDS, **TITLE_PLACE_WORDS}.items():
        if word in (ar or "") and not _says_word(low, equivalents):
            missing.append(f"{word}->{equivalents[0]}")
    return missing


def complete_title_pair(base, en, part_no=None):
    """Verify the full pair before the upload path can shorten or drop a half."""
    base, en = base.strip(), en.strip()
    ar_parts, en_parts = base.split(" | "), en.split(" | ")
    suffix = 2 if part_no in (1, 2) else 1
    if len(ar_parts) != suffix or len(en_parts) != suffix:
        return False
    if part_no in (1, 2) and (ar_parts[1] != f"الجزء {part_no}" or en_parts[1] != f"Part {part_no}"):
        return False
    if part_no not in (1, 2) and (re.search(r"الجزء\s*\d", base) or re.search(r"\bPart\s*\d", en, re.I)):
        return False
    return (len(base) <= ARABIC_TITLE_MAX and len(base) + 3 + len(en) <= LIMIT
            and SUBJECT_AR in ar_parts[0] and len(ar_parts[0].split()) >= 2
            and "للأطفال" not in base
            and _ends_clean(ar_parts[0]) and SUBJECT_EN.lower() in en_parts[0].lower()
            and _english_ok(en_parts[0]) and not any(c in base + en for c in "<>\r\n"))


def finalize_title(ep, base: str, en: str):
    """Compose the title, then DEGRADE instead of dying (main 2026-12-14).

    A rule that can only fire in the last seconds before a slot must not be able to kill it: the
    2026-12-14 18Z build passed every check, then died 15 seconds before its publish on a title
    assertion. The hard stop for titles now lives in the script step (standalone.problems), where
    a bad title costs one text re-ask. Here a bad title degrades: drop the English half first, and
    if the Arabic alone still breaks a rule, publish it with a "title" gate flag.
    """
    if ep.get("standalone"):
        part_no = ep.get("part_no")
        if not complete_title_pair(base, en, part_no):
            base, en = fallback_title_pair(ep.get("setting"), part_no,
                                           ep.get("title_thing"), ep.get("title_thing_en"))
            _flag_title("using a complete bilingual fallback", "title_fallback")
        missing = title_pair_matches(base, en)
        # main 2026-12-29: one missing synonym is not a wrong English half. "croc" for تمساح and
        # "kitten" for قطة are faithful translations the concept list did not know, and each cost
        # the channel its English half. The pair is dropped only when two or more concepts are
        # missing, or when the missing concept is a place - that is what the two real failures of
        # 27 and 28 Dec looked like (سر and ساعة both missing). A single miss keeps the pair and
        # says so, so the looseness is visible without losing the half.
        hard = len(missing) >= 2 or any(m.split("->")[0] in TITLE_PLACE_WORDS for m in missing)
        if missing and not hard:
            print(f"title: one concept does not match ({', '.join(missing)}) - keeping the pair",
                  flush=True)
            _flag_title("English half kept, one concept does not match: " + ", ".join(missing),
                        "title_pair_soft")
            return f"{base.strip()} | {en.strip()}"
        if missing:
            print(f"title: the English half does not say what the Arabic half says "
                  f"({', '.join(missing)}) - publishing the Arabic alone", flush=True)
            _flag_title("English half dropped, it did not match the Arabic: "
                        + ", ".join(missing), "title_pair_dropped")
            arabic = base.strip()
            if part_no in (1, 2) and f"الجزء {part_no}" not in arabic:
                arabic = f"{arabic} | الجزء {part_no}"
            return arabic
        return f"{base.strip()} | {en.strip()}"
    title = fit_title(base, en)
    try:
        return assert_subject(ep, assert_title(title))
    except SystemExit as e:
        _flag_title(str(e))
    # Dropping the English half must not drop the part marker with it: the 2026-12-21 18Z title
    # published as the Arabic alone, so nothing in it said Part 1.
    arabic = title.split(" | ", 1)[0]
    part = next((seg.strip() for seg in title.split(" | ")[1:]
                 if re.fullmatch(r"(?:Part|الجزء)\s*\d+", seg.strip(), re.I)), "")
    if part and len(arabic) + 3 + len(part) <= LIMIT:
        arabic = f"{arabic} | {part}"
    try:
        return assert_subject(ep, assert_title(arabic))
    except SystemExit as e:
        _flag_title(str(e) + " (Arabic alone, publishing anyway)")
        return arabic[:LIMIT].strip()


def snippet(ep) -> tuple:
    """Title and description for the upload.

    Main 2026-12-09: the description carries the FULL English title. The trimmed English exists
    only to fit YouTube's 100-character title limit; reusing it in the description cut the
    sentence off mid-title ("In this story: 10 Minutes Before Basbusa Gets.").
    """
    if ep.get("celebration"):
        # Milestone Short: no part number, no cliffhanger, no story playlist.
        title = f"{ep['title']} | بسبوسة"
        desc = "بسبوسة بتحتفل معاكم وتشكركم على حبكم! 🎉\n"
    elif ep.get("standalone"):
        # Self-contained story (Sherif 2026-12-03): no part number anywhere, no arc
        # playlist, no cliffhanger line in the description.
        if ep.get("part_no"):  # two-part mystery: the part number stays in the title
            base = (ep.get("title") or "").strip()
        else:
            base = re.sub(r"[\s\-–—|]*الجزء\s*\d+[\s\-–—|]*", " ", ep.get("title") or "")
            base = re.sub(r"\s{2,}", " ", base).strip(" -–—|")
        en = (ep.get("title_en") or "").strip()
        full_en = en
        title = finalize_title(ep, base, en)
        desc = ("قصة كاملة في فيديو واحد من حكايات بسبوسة، قطة مصرية من شوارعنا (قصص بسبوس) كرتون مصري بالعامية\n")
        if en:
            desc += (f"\nA complete Basbusa story in one Short, an Egyptian cartoon in Arabic.\n"
                     f"In this story: {full_en.rstrip('.')}.\n")
            # main 2026-12-28: the music credit is not repeated here - music_lib.attribution()
            # already appends it (Arabic line, licence and URL) to every description. The 28 Dec
            # 18Z description carried the same credit twice, once per language.
    else:
        part = int(ep.get("part", 1) or 1)
        # Drop a part reference the script already wrote (finales say ".. الجزء 11 الخاتمة"),
        # so the number never appears in the title.
        base = re.sub(r"[\s\-–—|]*الجزء\s*\d+[\s\-–—|]*", " ", ep.get("title") or "")
        base = re.sub(r"\s{2,}", " ", base).strip(" -–—|")
        # Title (user rule 2026-12-03): no fixed "الجزء N" pattern in the title - the part
        # number lives in the description and the playlist. Arabic title first, then the
        # short English version, inside YouTube's 100-character limit.
        en = re.sub(r"[\s\-–—|]*[Pp]art\s*\d+[\s\-–—|]*", " ", (ep.get("title_en") or "")).strip()
        en = re.sub(r"\s{2,}", " ", en).strip(" -–—|")
        full_en = en
        title = finalize_title(ep, base, en)
        music_title = ep.get("music") or music_lib.DEFAULT_TITLE
        desc = (ep.get("cliffhanger", "") + "\n"
                + f"الجزء {ep.get('part', 1)} من مسلسل حكايات بسبوسة (قصص بسبوس) كرتون مصري بالعامية\n")
        if en:
            desc += (f"\nPart {part} of Basbusa Stories (حكايات بسبوسة), an Egyptian cartoon series in Arabic.\n"
                     f"In this episode: {full_en.rstrip('.')}.\n")
    return title, desc


def daily_deadline(at):
    if not at or os.environ.get("DAILY_DEFER_LATE") != "1":
        return None
    return dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() + DAILY_LATE_GRACE_S


def park_if_overdue(at, now=None):
    deadline = daily_deadline(at)
    if deadline is None or (time.time() if now is None else now) <= deadline:
        return False
    (ROOT / "daily_slot_deferred.json").write_text(json.dumps({"publish_at": at}), encoding="utf-8")
    print(f"DAILY SLOT OVERDUE {at}: do not submit video to YouTube; save for next day's same slot", flush=True)
    return True


def main() -> None:
    at = os.environ.get("PUBLISH_AT")
    if park_if_overdue(at):
        return
    ep = json.loads((ROOT / "episode.json").read_text())
    video = (ROOT / "episode_final.mp4").read_bytes()
    if os.environ.get("UPLOAD_MODE") == "direct" and os.environ.get("PUBLISH_AT"):
        # Direct public upload at slot time: wait (video is built), then upload
        # ~15s early so it is public right at the slot.
        t = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() - 15
        wait = t - time.time()
        print(f"UPLOAD_MODE=direct: waiting {max(0, wait):.0f}s, then uploading PUBLIC", flush=True)
        if wait > 0:
            time.sleep(wait)
    title, desc = snippet(ep)
    meta = json.dumps({"snippet": {
            "title": title,
            "description": desc + music_lib.attribution(ep.get("music") or music_lib.DEFAULT_TITLE) + "\n#حكايات_بسبوسة #كرتون_مصري #Shorts #رسوم_متحركة #قصص_بسبوسة #Basbusa #EgyptianCartoon #حكايات_من_مصر",
            "categoryId": "24", "tags": ["بسبوسة","بسبوس","قصص بسبوس","مسلسل بسبوس","قصص قطط","حكايات بسبوسة","قطط","حكايات","شورتس","Shorts"]},
        "status": status_block()}).encode()
    tok = access_token()
    if park_if_overdue(at):
        return
    init = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=meta, method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(video))})
    with urllib.request.urlopen(init, timeout=60) as r:
        session_uri = r.headers["Location"]
    # An empty resumable session does not publish a video. Recheck before sending it.
    now = time.time()
    if park_if_overdue(at, now):
        return
    deadline = daily_deadline(at)
    media_timeout = 600 if deadline is None else min(600, max(0.1, deadline - now))
    put = urllib.request.Request(session_uri, data=video, method="PUT",
                                 headers={"Content-Type": "video/mp4"})
    with urllib.request.urlopen(put, timeout=media_timeout) as r:
        vid = json.load(r)["id"]
    print("uploaded video:", f"https://youtu.be/{vid}")
    if os.environ.get("DAILY_DEFER_LATE") == "1":
        (ROOT / "daily_slot_uploaded.json").write_text(json.dumps({"video_id": vid}), encoding="utf-8")
    if not ep.get("celebration"):
        if ep.get("standalone"):
            # main 2026-12-11: a standalone had no playlist at all; it has one now.
            try:
                add_standalone_to_playlist(vid, tok)
            except Exception as e:
                print("standalone playlist add failed (non-fatal):", e)
        else:
            add_to_playlist(vid, tok)
            # vote.py needs the video id to count this episode's vote next run.
            state_path = ROOT / os.environ.get("STORY_STATE", "story_state.json")
            state = json.loads(state_path.read_text()) if state_path.exists() else {}
            state["last_video_id"] = vid
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    set_thumbnail(vid, tok)
    post_comment(vid, tok, ep)
    if os.environ.get("UPLOAD_MODE") == "hold" and os.environ.get("PUBLISH_AT"):
        flip_public(vid, os.environ["PUBLISH_AT"])

def flip_public(vid: str, at: str) -> None:
    """Hold-and-flip (the way part 6 went out): sleep to the slot, set public, verify."""
    import time, datetime as dt
    t = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() - 6
    wait = t - time.time()
    print(f"HOLD: video {vid} stays private, flipping public in {max(0, wait):.0f}s", flush=True)
    if wait > 0:
        time.sleep(wait)
    for attempt in range(5):
        try:
            tok = access_token()
            body = json.dumps({"id": vid, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "embeddable": True, "publicStatsViewable": True, "license": "youtube"}}).encode()
            req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=status", data=body, method="PUT",
                headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                print("FLIPPED public", r.status, dt.datetime.now(dt.timezone.utc).isoformat(), flush=True)
            time.sleep(5)
            chk = urllib.request.Request(f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", headers={"Authorization": f"Bearer {tok}"})
            print("STATUS", json.load(urllib.request.urlopen(chk, timeout=60))["items"][0]["status"]["privacyStatus"], flush=True)
            return
        except Exception as e:
            print("flip retry", attempt, e, flush=True); time.sleep(10)
    raise SystemExit("FLIP FAILED: video left private")

def post_comment(vid: str, tok: str, ep: dict) -> None:
    """The channel asks a simple question under every new upload so viewers
    have something easy to answer. Story episodes ask the vote question (the
    answers decide the next part); celebrations ask what story viewers want.
    commentThreads.insert is covered by the youtube.force-ssl scope. Pinning
    has no API - a human pins it in Studio if wanted. Never fails the run."""
    vote = ep.get("vote") or {}
    if ep.get("comment_text"):  # Flow episode: its own comment question, regardless of the vote switch
        vote_on = True
    try:
        vote_on = vote_on if ep.get("comment_text") else json.loads((ROOT / "config.json").read_text()).get("vote", True)
    except Exception:
        vote_on = True
    if not vote_on and not ep.get("celebration"):
        print("voting is off (config.json): no vote comment")
        return
    if ep.get("comment_text"):
        text = ep["comment_text"]
    elif ep.get("celebration"):
        text = "بسبوسة مبسوطة بيكم! 🎉 تحبوا الحكاية الجاية تكون عن إيه؟ قولولنا في الكومنتات!"
    elif vote.get("question"):
        text = (f"{vote['question']} ✍️ اكتبوا اختياركم في الكومنتات: "
                f"{vote.get('option_a', '')} ولا {vote.get('option_b', '')}")
    else:
        text = "تحبوا بسبوسة تعمل إيه في الجزء الجاي؟ قولولنا في الكومنتات!"
    state_path = ROOT / os.environ.get("STORY_STATE", "story_state.json")
    if os.environ.get("PUBLISH_AT") and os.environ.get("UPLOAD_MODE") != "direct" and not ep.get("celebration") and state_path.exists():
        # YouTube refuses comments on a not-yet-public (scheduled) video (403).
        # Park it; pipeline/post_pending.py (comment.yml) posts it right after
        # the video goes public.
        st = json.loads(state_path.read_text())
        st["pending_comment"] = {"video_id": vid, "text": text, "publish_at": os.environ["PUBLISH_AT"]}
        state_path.write_text(json.dumps(st, ensure_ascii=False, indent=2))
        print("channel comment parked until the video is public:", vid)
        return
    try:
        body = json.dumps({"snippet": {"videoId": vid,
            "topLevelComment": {"snippet": {"textOriginal": text}}}}).encode()
        req = urllib.request.Request(
            "https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
            data=body, method="POST",
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            print("posted channel comment:", json.load(r)["id"])
    except Exception as e:
        print(f"channel comment failed (video is live regardless): {e}")

STANDALONE_PLAYLIST_TITLE = "حكايات بسبوسة 🐱 | قصص كاملة في فيديو واحد"


def set_thumbnail(vid: str, tok: str) -> None:
    """main 2026-12-11: the generated thumbnail was never set on standalone episodes (the call
    lived at the end of add_to_playlist, which standalones skip), so YouTube picked its own frame
    with the captions burned in. Every upload sets it now, and a failure is never fatal."""
    thumb = ROOT / "thumb16x9.jpg"
    if not thumb.exists():
        thumb = ROOT / "thumb.jpg"
    if not thumb.exists():
        print("no thumbnail file to set")
        return
    try:
        req = urllib.request.Request(
            f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
            data=thumb.read_bytes(), method="POST",
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
        with urllib.request.urlopen(req, timeout=120):
            pass
        print("custom thumbnail set:", thumb.name)
    except Exception as e:
        print("thumbnail set failed (non-fatal):", e)


def add_standalone_to_playlist(vid: str, tok: str) -> None:
    """main 2026-12-11: standalone episodes had no playlist at all. One playlist holds them,
    created on first use and remembered in the standalone state file."""
    state_path = ROOT / os.environ.get("STORY_STATE", "story_state_standalone.json")
    try:
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
    except Exception:
        state = {}
    pl = state.get("playlist_id")
    if not pl:
        try:
            u = "https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50"
            rq = urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(rq, timeout=60) as r:
                page = json.load(r)
            hit = [it["id"] for it in page.get("items", [])
                   if (it.get("snippet") or {}).get("title") == STANDALONE_PLAYLIST_TITLE]
            if hit:
                pl = hit[0]
                print("reusing standalone playlist:", pl)
        except Exception as e:
            print(f"playlist lookup failed ({e}); will create a new one")
    if not pl:
        body = json.dumps({"snippet": {"title": STANDALONE_PLAYLIST_TITLE,
                                       "description": "كل قصص بسبوسة الكاملة في فيديو واحد"},
                           "status": {"privacyStatus": "public"}}).encode()
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/playlists?part=snippet,status",
            data=body, method="POST",
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            pl = json.load(r)["id"]
        print("created standalone playlist:", pl)
    state["playlist_id"] = pl
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    try:  # never add the same video twice (a re-run must not duplicate the entry)
        u = (f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50"
             f"&playlistId={pl}")
        rq = urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}"})
        with urllib.request.urlopen(rq, timeout=60) as r:
            page = json.load(r)
        if any(((it.get("snippet") or {}).get("resourceId") or {}).get("videoId") == vid
               for it in page.get("items", [])):
            print("already in the standalone playlist:", pl)
            return
    except Exception as e:
        print("playlist check failed, adding anyway:", e)
    body = json.dumps({"snippet": {"playlistId": pl,
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode()
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
        data=body, method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    import time
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60):
                print("added to standalone playlist:", pl)
            return
        except Exception as e:
            detail = e.read().decode()[:300] if hasattr(e, "read") else ""
            print(f"standalone playlist add attempt {attempt + 1} failed: {e} {detail}")
            if attempt == 3:
                print("standalone playlist add failed (non-fatal)")
            else:
                time.sleep(20)
                req = urllib.request.Request(req.full_url, data=req.data, method="POST", headers=dict(req.header_items()))


def add_to_playlist(vid: str, tok: str) -> None:
    """Every episode lands in its storyline's playlist (owner approved, and
    the OAuth token now carries youtube.force-ssl). A new storyline (state.story
    changed) gets a fresh playlist named after the story."""
    state_path = ROOT / os.environ.get("STORY_STATE", "story_state.json")
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    pl = state.get("playlist_id")
    story = state.get("story")
    if not pl and story:
        # A cancelled run can upload (and create the playlist) before its state is
        # committed, so look for an existing playlist with the same title first.
        want = f"حكاية {story} | حكايات بسبوسة | الموسم 1"
        try:
            tokpage = ""
            for _ in range(5):
                u = "https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50" + (f"&pageToken={tokpage}" if tokpage else "")
                rq = urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}"})
                with urllib.request.urlopen(rq, timeout=60) as r:
                    page = json.load(r)
                hit = [it["id"] for it in page.get("items", []) if it["snippet"]["title"] == want]
                if hit:
                    pl = hit[0]
                    state["playlist_id"] = pl
                    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2))
                    print("reusing existing story playlist:", pl)
                    break
                tokpage = page.get("nextPageToken", "")
                if not tokpage:
                    break
        except Exception as e:
            print(f"playlist lookup failed ({e}); will create a new one")
    if not pl and story:
        body = json.dumps({"snippet": {"title": f"حكاية {story} | حكايات بسبوسة | الموسم 1",
                                        "description": f"كل أجزاء حكاية {story} من حكايات بسبوسة"},
                           "status": {"privacyStatus": "public"}}).encode()
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/playlists?part=snippet,status",
            data=body, method="POST",
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            pl = json.load(r)["id"]
        state["playlist_id"] = pl
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2))
        print("created story playlist:", pl)
    if not pl:
        print("no playlist_id/story in state; skipping playlist add")
        return
    body = json.dumps({"snippet": {"playlistId": pl,
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode()
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
        data=body, method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    import time
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60):
                print("added to playlist:", pl)
            break
        except Exception as e:
            detail = e.read().decode()[:300] if hasattr(e, "read") else ""
            print(f"playlist add attempt {attempt + 1} failed: {e} {detail}")
            if attempt == 3:
                print("playlist add failed (non-fatal)")
            else:
                time.sleep(20)
                req = urllib.request.Request(req.full_url, data=req.data, method="POST", headers=dict(req.header_items()))

if __name__ == "__main__":
    sys.exit(main())
