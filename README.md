# adforge

**From one ad brief to a full set of finished, captioned video ad variants.**

`adforge` is a production pipeline for AI video ads on paid social.
A brief goes in. Out come several hook variants in every placement format,
with burned-in animated captions, a loudness-normalised audio track, a
contact sheet for quick review, and an automated QC report for each file.

```
brief.yaml ──► shot list ──► AI clip generation ──► FFmpeg edit ──► captions ──► variants ──► QC
 (Claude)     hooks + body    fal.ai (Kling…)        crop / trim      safe-zone    hooks × aspects  specs, black frames,
                              cached, parallel       concat, audio    word pop                     duration, audio
```

## Showcase

Spec work for **Memoria**, a fictional brand of crystal Christmas ornaments.
One finished 30-second ad becomes a full test matrix: hook variants,
placement formats and languages.

### Pipeline breakdown

Every step from brief to delivery in 50 seconds: brief, generation, edit,
hooks, formats, then localisation, including an AI-dubbed voice-over.

[![Pipeline breakdown: click to watch the full video](docs/showcase/adforge_breakdown.gif)](docs/showcase/adforge_breakdown.mp4)

**[▶ Watch the full breakdown with sound (MP4, 50 s)](docs/showcase/adforge_breakdown.mp4)**

### 5 hooks, 1 body

Only the first 3 seconds change: reveal, emotion, POV, contrast, urgency.
Each hook keeps the sound of its own shots, then cuts into the same body,
so the hook is the only variable in an A/B test.

![Memoria: five hook variants on the same body](docs/showcase/memoria_hooks_grid.gif)

### 16:9, 1:1, 9:16

Reframed shot by shot rather than centre-cropped. In vertical and square,
the end card is rebuilt so that the logo, tagline and product all fit.

![Memoria: the same ad in 16:9, 1:1 and 9:16](docs/showcase/memoria_formats.gif)

### FR / EN / PL

Hook captions and end-card tagline adapted for each language. The
original French tagline is removed from the frame and re-set in a
matching serif.

![Memoria: hook and end card in French, English and Polish](docs/showcase/memoria_localisation.gif)

### ASMR unboxing

**Lumory**, a fictional brand of holographic Christmas ornaments. Four
macro shots generated from stills of the original ad (ribbon, tissue,
glass, hologram). No music: every sound is generated foley, synced to
the exact frame of each touch.

[![Lumory: ASMR unboxing, click to watch with sound](docs/showcase/lumory_asmr.gif)](docs/showcase/lumory_asmr.mp4)

**[▶ Watch with sound (MP4, 18 s, 9:16)](docs/showcase/lumory_asmr.mp4)**

## Why it exists

Performance creative is a volume game. A brand does not need one beautiful
ad, it needs ten hooks on the same body, in 9:16 and 4:5, by tomorrow, so
media buyers can find the winner. Done by hand that is mostly repetitive
editing. `adforge` automates the repetitive part so the human time goes into
the parts that make an ad work: the angle, the hooks, the art direction and
the final judgement.

| Step | What happens | Who decides |
|---|---|---|
| `write` | Claude turns product notes into a brief: 3 hooks with different angles, a shared body, per-shot prompts and caption copy | Human reviews and edits the brief |
| `plan` | Lists every shot, cache hits and the **estimated generation cost** before spending anything | Human approves the budget |
| `render` | Generates missing clips in parallel, edits every hook × aspect, burns captions, adds audio, runs QC | Machine |
| Review | Contact sheets + `manifest.json` (QC results per file) | Human picks what ships |

## Quick start

Requires Python 3.10+ and FFmpeg (with libass).

```bash
git clone https://github.com/Adv13/adforge && cd adforge
pip install -r requirements.txt          # only PyYAML; everything else is the standard library

# 1. Offline: full pipeline with placeholder clips, no API key, no cost
python -m adforge plan   briefs/luxury_perfume.yaml
python -m adforge render briefs/luxury_perfume.yaml -o output/

# 2. Real generation through fal.ai
export FAL_KEY=...                       # fal.ai/dashboard/keys
python -m adforge plan   briefs/luxury_perfume.yaml --backend fal --price-per-second <USD per second>
python -m adforge render briefs/luxury_perfume.yaml --backend fal -o output/ --hooks hook_drop

# 3. Draft a new brief from product notes
export ANTHROPIC_API_KEY=...
python -m adforge write "Ceramic pour-over coffee set, matte black, for home baristas" -o briefs/coffee.yaml
```

The `--price-per-second` value is yours to set from fal's current pricing for
the model you use; `adforge` does not guess prices.

## Output

For the perfume example (3 hooks × 2 aspects):

```
output/
  maison-aurele-ambre-nocturne_hook_drop_9x16.mp4
  maison-aurele-ambre-nocturne_hook_drop_9x16_sheet.jpg     # one frame per shot
  maison-aurele-ambre-nocturne_hook_drop_4x5.mp4
  ...
  manifest.json                                              # plan, cost, QC per file
```

![Contact sheet from a demo render](docs/demo_contact_sheet.jpg)

*Demo backend shown: each placeholder frame displays the exact prompt that is sent to the video model.*

## Brief format

```yaml
name: Maison Aurele - Ambre Nocturne
product: "Eau de parfum, amber glass bottle with a brass cap"
style: "Cinematic luxury commercial, 35mm anamorphic look, warm amber palette..."
negative_prompt: "text, logo, watermark, distorted hands"

hooks:                      # interchangeable openings - one output per hook
  - id: hook_drop
    duration: 2.5
    prompt: "Extreme macro of a single drop of amber perfume falling..."
    camera: "locked-off macro, slight rack focus"
    caption: "One drop *changes* the night"     # *word* = accent colour

body:                       # shared by every hook; last shot is the CTA
  - id: bottle_reveal
    duration: 3.0
    prompt: "..."
    caption: "Ambre Nocturne"

output:
  aspects: ["9:16", "4:5"]  # also 1:1
  fps: 30
  accent_color: "#E8B04A"
  music: assets/track.mp3   # optional, looped, faded, normalised to -14 LUFS
```

Two complete spec briefs are in [`briefs/`](briefs/) (fictional brands): a
cinematic fragrance spot and a 3D-animated pet supplement ad.

## Design choices

- **Generate once, deliver many.** Clips are generated in 9:16 and
  centre-cropped for 4:5 and 1:1, and the body is shared across hooks, so ten
  variants cost the same generation budget as one ad plus nine hook shots.
- **Content-addressed cache.** A clip's cache key is the hash of backend,
  model, full prompt, duration and negative prompt. Re-rendering after a
  caption or timing change costs nothing; changing one prompt regenerates one
  shot.
- **Cost before compute.** `plan` shows what will be generated and what it
  should cost before any API call.
- **Captions for muted autoplay.** Chunks of up to three words pop in one by
  one, and keywords get the accent colour. On 9:16 the bottom 36% of the frame
  is left clear for platform UI.
- **Delivery-safe files.** H.264, yuv420p, AAC 48 kHz, `+faststart`. A silent
  stereo track is added when there is no music, because some ad uploaders
  reject video-only files.
- **Machine QC, human taste.** Every file is checked for resolution,
  duration, fps, codec, audio and black gaps. Creative judgement stays human.
- **No SDKs.** fal.ai and Claude are called over plain HTTPS with the standard
  library. Both are injectable, so the test suite runs fully offline.

## Project layout

```
adforge/
  brief.py          brief schema + validation
  scriptwriter.py   Claude: product notes -> brief (strict JSON, validated)
  backends/
    fal.py          fal.ai queue API (submit, poll, download)
    demo.py         offline FFmpeg placeholder clips
  pipeline.py       plan, cost estimate, cache, parallel generation, orchestration
  assemble.py       normalise, concat, captions, audio, export, contact sheet
  captions.py       animated ASS captions with safe zones
  qc.py             automated delivery checks
tests/              unit tests + offline end-to-end render
```

## Tests

```bash
python -m unittest discover -s tests -v
```

CI runs the suite, including a real FFmpeg render, on every push.

## Roadmap

- Image-to-video mode (consistent product shots from a packshot)
- Voice-over via TTS with automatic caption timing from the audio
- Per-platform presets (TikTok, Meta, YouTube Shorts)
- Hook performance feedback loop from ad-platform exports

## Licence

MIT
