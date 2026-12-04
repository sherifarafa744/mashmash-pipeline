# Loose tools

Not part of a build. They sit here for the days they beat what the pipeline
already does.

- `cut.py` (rembg): cut a character out of its background.
  `python tools/cut.py scene1.png cat_cut.png`
- `thumb.py` (Pillow): 1280x720 thumbnail, character cutout on the right, big
  Arabic title on the left, one line per `|` in the text.
  `python tools/thumb.py cat_cut.png "بسبوسة والفرن الطاير|حارة المنصورة" thumb.jpg`
  Needs Noto Naskh Arabic Bold and a Pillow built with raqm (Arabic shaping);
  `pipeline/gen_thumbnail.py` does the same job today through libass, which
  always shapes Arabic correctly, so the build keeps using that one.

Checks that do run in every build: `pipeline/checks.sh`, a report-only pass for
black frames, silence, loudness and frozen video.
