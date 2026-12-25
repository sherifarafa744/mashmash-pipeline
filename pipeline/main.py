import shutil, subprocess, sys, pathlib, os, time
HERE = pathlib.Path(__file__).parent
STEPS = ["vote.py", "gen_script.py", "gen_voice.py", "gen_images.py", "assemble.py",
         "loop_check.py", "gen_thumbnail.py", "upload.py"]
if os.environ.get("STANDALONE") == "1":
    # Self-contained episode (Sherif 2026-12-03): no arc, no vote, no part number.
    STEPS = [("standalone.py" if s == "gen_script.py" else
              "gen_silence.py" if s == "gen_voice.py" else s) for s in STEPS if s != "vote.py"]
sys.path.insert(0, str(HERE))
import mode as _mode
if os.environ.get("STANDALONE") == "1" and _mode.is_speaking():
    # Long mystery slot (Sherif 2026-12-05): Arabic voiceover (Gemini TTS, no weaker fallback).
    STEPS = [("gen_voice.py" if s == "gen_silence.py" else s) for s in STEPS]
static_flag = False
for step in STEPS:
    if step == "assemble.py" and os.environ.get("STANDALONE") == "1":
        # Story check (Sherif 2026-12-04): want, obstacle, turn, ending visible in the
        # frames. One rework (rewrite the scenes, redraw) on a fail; a second fail is left
        # in story_check_report.json and checklist.py flags it (never parks).
        sc = subprocess.run([sys.executable, str(HERE / "storycheck.py")], check=False)
        # Sherif 2026-12-07: a story-check fail (now including a clue line whose frame does not
        # show its clue) spends the ONE rework attempt before publishing, then publishes with
        # whatever flag remains. The rework is quota-safe: the first script and its frames are
        # kept aside and only replaced when the whole new set arrived, so a quota wall in the
        # middle of a rework still publishes tonight's episode instead of dropping the slot.
        if sc.returncode != 0 and os.environ.get("STORY_REWORK", "1") != "0":
            print("== story rework (once)", flush=True)
            ep_p, ep_bak = pathlib.Path("episode.json"), pathlib.Path("episode.pre_rework.json")
            sc_p, sc_bak = pathlib.Path("scenes"), pathlib.Path("scenes.pre_rework")
            shutil.copy2(ep_p, ep_bak)
            shutil.rmtree(sc_bak, ignore_errors=True)
            shutil.copytree(sc_p, sc_bak)
            # Sherif 2026-12-08: a transient model outage must not cost the fix. The rewrite
            # only spends Gemini text calls, so it gets a retry budget of about six minutes
            # before the first version goes out with its flag. The image set is still drawn
            # at most once (the redraw below), and the insert redraw is off for this draw.
            deadline, attempt, rw = time.time() + 6 * 60, 0, None
            while True:
                attempt += 1
                rw = subprocess.run([sys.executable, str(HERE / "standalone.py"), "rework"], check=False)
                if rw.returncode == 0 or time.time() >= deadline:
                    break
                print(f"== rework attempt {attempt} failed, retrying in 45s", flush=True)
                time.sleep(45)
            gi = None
            if rw.returncode == 0:
                gi = subprocess.run([sys.executable, str(HERE / "gen_images.py")], check=False,
                                    env={**os.environ, "INSERT_FIX": "0"})
            else:
                print(f"== rework gave up after {attempt} attempt(s)", flush=True)
            if rw.returncode == 0 and gi is not None and gi.returncode == 0:
                print("== rework drew a new set, checking it again", flush=True)
                subprocess.run([sys.executable, str(HERE / "storycheck.py")], check=False)
                shutil.rmtree(sc_bak, ignore_errors=True)
                ep_bak.unlink(missing_ok=True)
            else:
                print("== rework did not finish, publishing the first version with its flag", flush=True)
                shutil.rmtree(sc_p, ignore_errors=True)
                shutil.copytree(sc_bak, sc_p)
                shutil.copy2(ep_bak, ep_p)
                shutil.rmtree(sc_bak, ignore_errors=True)
                ep_bak.unlink(missing_ok=True)
                subprocess.run([sys.executable, str(HERE / "storycheck.py")], check=False)
    if step == "loop_check.py":
        # Measure the actual MP4; any >2s freeze flags. A long gets one faster render
        # only if a single freeze exceeds 3s; failed retries keep the playable original.
        stc = subprocess.run([sys.executable, str(HERE / "static_check.py")], check=False)
        static_flag = stc.returncode != 0
        retry = stc.returncode == 3 if _mode.is_long() else static_flag
        if retry:
            print("== static frames: rebuilding the assembly once with faster cuts", flush=True)
            vid, ep = pathlib.Path("episode_final.mp4"), pathlib.Path("episode.json")
            vid_bak, ep_bak = pathlib.Path("episode.pre_static.mp4"), pathlib.Path("episode.pre_static.json")
            shutil.copy2(vid, vid_bak)
            shutil.copy2(ep, ep_bak)
            asm = subprocess.run([sys.executable, str(HERE / "assemble.py")], check=False,
                                 env={**os.environ, "STATIC_RETRY": "1"})
            if asm.returncode != 0:
                shutil.move(vid_bak, vid)
                shutil.move(ep_bak, ep)
                print("tighter assembly failed; keeping the original render", flush=True)
            else:
                vid_bak.unlink(missing_ok=True)
                ep_bak.unlink(missing_ok=True)
                stc = subprocess.run([sys.executable, str(HERE / "static_check.py")], check=False)
                static_flag = stc.returncode != 0
        if static_flag:
            print("STATIC FLAG: publishing the checked render with a stillness flag", flush=True)
    if step == "upload.py":
        # Pre-publish similarity gate (Sherif 2026-12-03): a stop is not a skipped
        # slot - park at the manual gate and let the user decide via go-/nogo- tag.
        sim = subprocess.run([sys.executable, str(HERE / "similarity.py")], check=False)
        # Character consistency (Sherif 2026-12-03): one Basbusa, scarf on her, no
        # second orange cat. A violation stops the publish the same way.
        chk = subprocess.run([sys.executable, str(HERE / "charcheck.py")], check=False)
        # Pre-publish checklist (playbook/PLAYBOOK.md): the agreed format rules, checked
        # on the built episode. A failure parks the slot exactly like a gate stop.
        cl = subprocess.run([sys.executable, str(HERE / "checklist.py")], check=False)
        # Sherif 2026-12-05: continuity beats strict review. Nobody answers a go/nogo tag,
        # so a gate stop NEVER parks a slot: the stops become flags in the log and in the
        # run output, the episode publishes, and review happens after. Only a hard rule
        # (checklist exit 2, e.g. framing it as for children) keeps an episode off. GATE=1
        # (an explicit manual dispatch) still pauses for a go/nogo tag.
        import json as _json
        flags = []
        try:
            if _json.loads(pathlib.Path("episode.json").read_text(encoding="utf-8")).get("title_fallback"):
                flags.append("title_fallback")
        except (OSError, ValueError):
            pass
        if static_flag:
            flags.append("static")
        if sim.returncode != 0:
            flags.append("similarity")
        if chk.returncode != 0:
            flags.append("character")
        try:
            identity = _json.loads((pathlib.Path("scenes") / "character_state.json").read_text(encoding="utf-8"))
            _v = identity.get("verdicts", {}) or {}
            # main 2026-12-25: a flag must mean something the review can see. A scene the vision
            # call could not read ("unverified") is not a defect: it gets its own flag and does
            # not raise character_identity.
            if any(v not in ("clean", "detail") and not str(v).startswith("unverified")
                   for v in _v.values()):
                flags.append("character_identity")
            if any(str(v).startswith("unverified") for v in _v.values()):
                flags.append("character_unverified")
        except (OSError, ValueError):
            flags.append("character")
        # main 2026-12-21: one world per day. The script step re-asks when a premise or a setting
        # was already used by today's other slot; if it survived, the review must see it.
        try:
            _sd = _json.loads((pathlib.Path("same_day_world.json")).read_text(encoding="utf-8"))
            if _sd.get("problems"):
                flags.append("same_world")
        except Exception:
            pass
        # main 2026-12-21: every cat in a scene must be Basbusa (orange coat, blue scarf). The
        # rule flags and never stops; a note in the log is not enough, because a note does not
        # reach the review that reads the flags.
        try:
            _cc = _json.loads((pathlib.Path("charcheck_report.json")).read_text(encoding="utf-8"))
            if _cc.get("cast_flags"):
                flags.append("cast")
        except Exception:
            pass
        if cl.returncode == 2:
            raise SystemExit("hard checklist rule broken: the episode is not uploaded")
        if cl.returncode != 0:
            flags.append("checklist")
        # main 2026-12-15: the art-style check names its outliers in the log; put the same fact in
        # the flags the review reads, so a set that never settled on one style is not silent.
        try:
            _st = _json.loads((pathlib.Path("scenes") / "style_state.json").read_text(encoding="utf-8"))
            if (_st.get("still_off") or _st.get("outliers") and not _st.get("reference")
                    or (_st.get("final") or {}).get("still_off")):
                flags.append("style")
        except Exception:
            pass
        # main 2026-12-24: a caption that still names what its final frame does not show, after the
        # rewrite and the one redraw. The pass repairs what it can; what is left must reach the
        # review in the flags it reads, not only in the log.
        try:
            _cm = _json.loads((pathlib.Path("scenes") / "caption_match_state.json")
                              .read_text(encoding="utf-8"))
            if _cm.get("still_off"):
                flags.append("caption_match")
        except Exception:
            pass
        pathlib.Path("gate_flags.json").write_text(_json.dumps({"flags": flags}), encoding="utf-8")
        if flags:
            print("GATE FLAGS (publishing anyway, review after):", ", ".join(flags), flush=True)
        if os.environ.get("GATE") == "1":
            subprocess.run([sys.executable, str(HERE / "gate.py")], check=True)
    if step == "gen_thumbnail.py":
        # Report-only ffmpeg checks (black frames, silence, loudness, frozen video).
        # Never fails a build: the thresholds are guesses until they are tuned on real
        # episodes, so this only puts the numbers in the run log.
        subprocess.run(["bash", str(HERE / "checks.sh"), "episode_final.mp4"], check=False)
    print("==", step, flush=True)
    subprocess.run([sys.executable, str(HERE / step)], check=True)
