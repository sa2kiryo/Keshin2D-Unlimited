# Keshin2D Unlimited v2

<p align="center"><a href="README.md">日本語</a> | <strong>English</strong></p>

<p align="center"><strong>A 2D avatar that runs in your browser, with tools to build your own model from one character picture.</strong></p>

<p align="center">
  <a href="https://github.com/sa2kiryo/Keshin2D-Unlimited/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/sa2kiryo/Keshin2D-Unlimited/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-blue">
  <img alt="Runs in the browser: WebGL2" src="https://img.shields.io/badge/Browser-WebGL2-0078D6">
  <img alt="Runs offline" src="https://img.shields.io/badge/Runs-offline-brightgreen">
  <a href="https://x.com/kakowara24"><img alt="X: @kakowara24" src="https://img.shields.io/badge/X-%40kakowara24-000000?logo=x&logoColor=white"></a>
</p>

<p align="center">
  <img src="docs/images/keyvisual.jpg" width="100%" alt="Keshin2D Unlimited ver2 — Kuro on the left and Shiro on the right">
</p>

Keshin2D Unlimited ("keshin", 化身, is the Japanese word for avatar) deforms a character's layered artwork with WebGL2 meshes every frame: head turn, gaze, blinks, expressions, mouth shapes, and hair and accessory physics. No dedicated modeling software is needed. All you need to run it is Python and a browser.

Keshin2D Unlimited is based on [Keshin2D](https://github.com/rotejin/Keshin2D) by rotejin (MIT License), with full-body models, soft bouncy motion and face finishing made the standard. The bundled models, usagi, usagi_agy, akuma, kuro and shiro, are full-body models, each built from one of the author's own pictures with the tools and the workflow in this repository.

The control panel and the character-building documents are in Japanese. This page explains what the controls do.

## What you need

- **Python 3.8 or later** (standard library only, nothing to install; tested with 3.10 and 3.12)
- **A browser with WebGL2** (tested with Google Chrome and Microsoft Edge; Firefox and Safari are not tested)
- **Operating system**: made and tested by hand on Windows. **On macOS and Linux it is checked on GitHub Actions machines (headless Chrome, no GPU): starting with `start.sh`, rendering and the control checks pass there.** It has not yet been tried by a person on a real Mac or Linux desktop

To build your own character you also need the following (details in [partsgen/README.md](partsgen/README.md), Japanese):

- Python 3.10 or later (`numpy`, `opencv-python`, `pillow`) and Node.js 22 or later
- **An image-generation backend (either of the following)**:
  - **Codex CLI** (OpenAI; needs an OpenAI plan. Tested with the one that comes with the Codex app for Windows)
  - **A coding agent with built-in image generation** (such as Antigravity; runs without Codex CLI via `pipeline.py prep` / `ingest` and `hairdraw.py prep` / `ingest`)
- Real-ESRGAN for upscaling (needs a Vulkan-capable GPU; not bundled, but one setup command fetches it from its publisher. See [partsgen/UPSCALER.md](partsgen/UPSCALER.md))
- An AI coding agent such as Claude Code or Antigravity, which carries out the work

## Try a bundled model first

Get the files with **Code → Download ZIP** on this page and extract them, or `git clone` the repository. Then start it from that folder:

| OS | How to start |
|---|---|
| Windows | Double-click `start.bat` |
| macOS, Linux | Run `./start.sh` in a terminal (or `sh start.sh` if it is not executable; a ZIP download can drop the permission) |
| Any | `python tools/serve.py` (`python3` on some systems) |

A browser opens and shows usagi. Google Chrome is used if it is installed, otherwise your default browser.
The window that opened (the black console) is a small local server. To stop it, press Ctrl+C in that window or close it.

- **Switching models**: pick one of the bundled models (usagi, usagi_agy, akuma, kuro, shiro) or any model you made with the selector at the top of the panel. To open a specific model first, run `start.bat --model <name>` (`./start.sh --model <name>`).
- Port 8770 is used. If it is taken, the next free port is used (up to 20 ports higher). You can also pass `--port N`.
- Opening `index.html` by double-clicking it does not work, because browsers block loading from local files. Always start it as described above.

![The everyday screen](docs/images/viewer.jpg)

## What it does

- **Three ways to drive it**: the mouse (the character looks at the pointer), a webcam (follows your face) and a scripted idle act
- **Expressions** (22 in the engine; each character picks the ones it uses, usagi and kuro have 12; kuro and shiro use the cool-style set) and microphone lip sync (the mouth shape follows the vowel you say)
- **Full-body, soft bouncy motion**: the body bounces up and down, hips and legs follow, the body twists; hair, bunny ears, the skirt and petticoat, arms and ribbons (on akuma: the wings, the tail and the hoodie strings; on kuro: the cat ears, the ahoge, the fluffy tail and the chains) swing, with adjustable strength
- **Two characters side by side** (pair mode): you drive the main one, and the partner moves by itself, nodding and glancing at the main one ([Two characters side by side](#two-characters-side-by-side-pair))
- A transparent output for an **OBS** browser source
- **A new character from one picture**, using image generation and the bundled tools ([Make your own character](#make-your-own-character))
- Webcam frames and microphone audio are processed inside the browser only and are never uploaded. (Only when you open a room under [Letting a remote partner drive](#letting-a-remote-partner-drive-beta) do **motion values** read from your partner's webcam, expression names and similar settings travel over the internet. Video and audio are not sent then either)
- The webcam picture itself is never shown on screen, so your face cannot end up in a stream by accident. The small check window at the bottom right draws only the tracked points and lines (face in blue, body in green, hands in red). Close it with ✕, and turn it back on with カメラの確認を右下に出す (show the camera check at the bottom right) in the panel
- Each kind of camera tracking (face, body, hands) can be switched on and off under トラッキング (tracking) in the panel. Each time you press カメラ (camera), only the face is switched on. Each one you turn on adds load (the "読み取り ○ ms" figure in the check window is the time spent tracking per frame). Hand tracking is only drawn in the check window for now and does not move the avatar yet
- With 体 (body) switched on, your upper body moves the avatar: turning the body a little, raising your shoulders (one or both), leaning, shifting sideways and sinking down, all kept subtle. The pose you hold for about 0.3 seconds right after switching it on becomes the "front" reference, so face the camera during that time (the check window shows 体の正面を合わせ中…). After you sit differently, 体の正面を合わせ直す (re-set the body front) makes your current pose the reference. When your body leaves the picture, the avatar eases back to the front pose

## Bundled models

<p align="center">
  <img src="docs/images/shiro.png" width="31%" alt="Shiro">
  <img src="docs/images/kuro.png" width="31%" alt="Kuro">
  <img src="docs/images/usagi_agy.png" width="31%" alt="Usagi v2">
</p>

**New in v2** — Select **しろ** (shiro) or **くろ** (kuro) and try おまかせ (demo) for the new `cool` style. It changes the expressions, brows, mouth and demo performance. To build your own model in this style, set `"style": "cool"` in `char.json`. Omit this setting for the original `cute` style.

**shiro (しろ)** pairs white hair and upright ears with a long side ponytail. See `models/shiro/` and `partsgen/chars/shiro/`.

**usagi_agy (うさぎv2)** is a second model built from the same illustration as usagi. Switch between them in the panel. See `models/usagi_agy/` and `partsgen/chars/usagi_agy/`. Both versions share `partsgen/chars/usagi/src.png`. The reference video for its head motion (one full head circle, 9 seconds) is `partsgen/chars/usagi_agy/ref/head_circle_reference.mp4`; usagi's head motion follows it too.

**usagi (うさぎ)** — a full-body model. The bunny ears, the skirt and white petticoat, the arms (shoulders and elbows) and the chest and sleeve ribbons swing, and the body bounces softly. The bunnies on the hair clips look around and blink now and then.

- Model: `models/usagi/`
- Settings (`char.json`), prompts for the image generator (`prompts/`) and the original picture (`src.png`): `partsgen/chars/usagi/` (the example to follow when building a new character)
- The usagi artwork is under its own terms, separate from the MIT License of the code ([License](#license)).

**akuma (あくま)** — a full-body model. The wings, the tail and the hoodie strings swing, and a small fang shows when the mouth opens. The eye height, the closed-eye position, the mouth size and the double-eyelid line are matched to the original picture automatically at export (`"auto_calib": true` in `char.json`).

<p align="center">
  <img src="docs/images/akuma.jpg" width="640" alt="Expressions and head turns of the bundled model akuma">
</p>

- Model: `models/akuma/`
- Settings, prompts and the original picture: `partsgen/chars/akuma/` (an example of a full-body character with drawn-in legs, and of `auto_calib`)
- The akuma artwork is also Kakko's work, under the same terms as the usagi artwork (separate from the MIT License of the code; [License](#license)).

**kuro (くろ)** — a full-body model with the cool-style expressions (`"style": "cool"` in `char.json`: 12 expressions such as a faint smile, a smirk, a half-lidded stare and a blush) and the cool-style mouth, brows and demo script. The cat ears, the ahoge, the fluffy tail (three chained springs that wave in an S shape), the neck and trouser chains and the arm band swing. Like akuma, the eye height and similar values are matched to the original picture when the model is exported.

- Model: `models/kuro/`
- Settings, prompts and the original picture: `partsgen/chars/kuro/` (an example of the `cool` expression style, the fluffy tail `type: "tail"` and the named defaults `"preset"` for standing ears and an ahoge)
- The kuro artwork is also Kakko's work, under the same terms as the usagi and akuma artwork (separate from the MIT License of the code; [License](#license)).

## Controls

The panel on the left has three levels. For everyday use you only need the top one.

**The everyday screen**

| Control (label in the panel) | What it does |
|---|---|
| Model selector (top) | Switches models: the bundled usagi, usagi_agy, akuma, kuro and shiro and any you made (with only one model, its name is shown instead) |
| 動かし方 (drive mode) | マウス = follow the mouse, カメラ = follow your face with a webcam, おまかせ = repeat a scripted act of about 14 seconds. Pressing マウス also resets the expression |
| マイクで口パク (mic lip sync) | Moves the mouth with your voice; the shape follows the vowel. The bar on the right shows the volume |
| 口パクデモ (lip sync demo) | Shows a talking mouth without sound |
| 表情 (expressions) | 22 including neutral. The 8 most used are on top and on the number keys 1–8; the rest are under ほかの表情 |
| 背景 (background) | Light, dark, white, green (chroma key) or transparent |
| Placement | Drag to move, scroll to resize, double-click to reset |
| 隠す (hide) | Hides the panel (the H key toggles it). Move the mouse to get the ☰ button at the top left back |

**好みに合わせる (tune to taste)**, opened by clicking it

| Item | What it does |
|---|---|
| 動きの好み (motion) | Hair and accessory sway, body motion (breathing and sway) and the eye bounce, as a percentage of the model's default. おちついた / ふつう / 元気 (calm / normal / lively) set all three at once. Changing a value makes the head shake once to show the result |
| 飾りごとに決める (per accessory) | Sets each accessory of the model (ribbons, chains, earrings and so on) separately. The list depends on the model |
| 向きの上限 (turn limits) | The nine direction buttons hold the head at the limit in that direction, so you can adjust the left/right, up, down and tilt limits while looking at it |
| マイクの口パク (mic lip sync) | Mouth size, noise gate and voice pitch. If the mouth shapes do not match your voice, use 声を覚えさせる (teach your voice), which walks you through the five vowels |
| 母音の口の大きさ (vowel shapes) | Pressing a vowel holds that mouth shape, so you can set its opening, width and height |

**キャラを作る人向け (for model authors)** holds the detailed values used to set a model's defaults. You do not need to open it for everyday use.

Tuning values and the placement are saved in the browser (per model; a different port number is a separate store). 好みを全部もとに戻す (reset all) restores the model's defaults.

### Two characters side by side (pair)

![kuro (main) and usagi (partner)](docs/images/pair.jpg)

Open ペア (pair) in the panel and choose a character under サブのキャラ (partner). なし (none) goes back to one character.

- You drive the **main** character as before, with the mouse, webcam or microphone.
- The **partner** moves by itself. It slowly drifts between looking around, spacing out and getting sleepy. When the main character talks, it sometimes nods and looks at them. It may also react when the main character turns toward it or smiles.
- Only the upper bodies are shown. You can also pair a character with itself.

| Item | What it does |
|---|---|
| メインの位置, 手前に出す | Which side the main character stands on, and who is in front where they overlap |
| 2 体の距離, 身長, サイズ | Distance, height and size. With a height difference, the shorter one looks up. Dragging and scrolling move both together |
| 2 体の体のゆれ | How strongly the bodies drift with breathing. It starts at 0%, because two bodies drifting separately look out of step |
| サブの反応の多さ, メインを見つめる多さ | How often the partner reacts, and how often it looks at the main character. 0% turns each off |
| サブの描き方 | Choose 軽い (light) if it runs slowly; the partner is then drawn 30 times a second |

The partner decides that the main character is talking from the voice volume when mic lip sync is on, and from the mouth movement otherwise (for example with the webcam).
The settings are saved in the browser. Whether the pair is on is not saved, so the page opens with one character next time. Add `pair=<partner name>` to the URL to start with two. ペアの設定をもとに戻す (reset pair settings) restores the initial placement and settings. Drawing two characters is heavier than drawing one.

### Letting a remote partner drive (beta)

In pair mode, **someone far away can drive the partner character with their own webcam**. This is a beta: it works end to end, and fine tuning is left to you. If you do not use it, nothing changes.

Your partner only needs a computer with a webcam and Chrome. Only motion values and expression names are sent: **no video, no voice and no character art**. Your partner's page does not show the characters, so let them watch your stream or a screen share. Use a call app for voice. The pages are in Japanese.

**Once, before the first use**: get Cloudflare's [cloudflared](https://github.com/cloudflare/cloudflared/releases/latest) (not bundled). On Windows, download `cloudflared-windows-amd64.exe`, rename it to `cloudflared.exe` and put it in the `tools` folder. On other systems, install `cloudflared`.

1. Put two characters side by side, open 離れた相方と動かす（ベータ） at the bottom of ペア (pair), and press 部屋を開く (open the room). It works only when the page was started with `start.bat` or another way of running `tools/serve.py`.
2. Press 招待をコピー (copy the invitation) and send the URL and password to your partner. They are not shown on screen, so they cannot end up in your stream. Do not give them to strangers.
3. When your partner opens the URL and enters the password, 許可する (allow) appears. Press it, and their page offers カメラを始める (start the camera).
4. Press 部屋を閉じる (close the room) when you are done. The URL stops working. The room also closes by itself when you set the partner character to なし (none), or when the control page stays closed for a minute.

- If the mouth moves before the voice in your call, adjust 相方の動きを遅らせる (delay the partner's motion).
- When your partner leaves, the character goes back to moving by itself. To remove your partner while keeping the room open, press 退出してもらう (ask them to leave).
- The page opened with the OBS URL does not show your partner's motion. Capture the browser window you are operating instead.
- The URL is made with Cloudflare's [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/), which Cloudflare intends for testing and development, with no uptime guarantee. Using it means you accept [Cloudflare's terms](https://www.cloudflare.com/website-terms/). For regular streaming, set up your own Cloudflare Tunnel and start with `python tools/serve.py --room-url https://<your URL> --room-port 8771`.

How it works, the safety rules, what is missing and what to tune are in [docs/ONLINE_DESIGN.md](docs/ONLINE_DESIGN.md) (Japanese).

### Using it with OBS

Press **OBS 用の URL をコピー** (copy URL for OBS) at the bottom of the panel to get a URL that carries the current placement, drive mode and tuning values. In pair mode it carries the placement and tuning of both characters. Paste it into the URL of an OBS Browser source, and keep the server running.
Tuning values live only in your browser, and OBS has its own storage, so they are passed in this URL. Copy and paste it again after you change the tuning.

The shortest URL you can write by hand is (`model=` is the model name):

```text
http://127.0.0.1:8770/index.html?model=usagi&ui=0&bg=transparent
```

`ui=0` hides the panel and `bg=transparent` makes the background transparent. Set the width and height to suit your scene.

**What works inside OBS** (checked with OBS 32.2.2 on Windows, with one-character and pair URLs):

| Drive mode | Inside an OBS browser source |
|---|---|
| おまかせ (scripted act), the partner in pair mode | Works as is |
| マウス (mouse) | Does not follow; a browser source does not receive the pointer position |
| カメラ (webcam) | **Blocked by OBS by default.** See the two options below |
| Mic lip sync | Not available; it cannot be started from the OBS URL. With the webcam, the mouth follows your own mouth |

To stream while driving with the webcam, use one of these:

1. **Run it in a normal browser and capture that window.** Use the green background (the green swatch, or `bg=green`), hide the panel, add a Window Capture in OBS and key out the green. The mouse and the microphone work too. The motion may stop if the window is minimized or completely covered. Colours close to green may be keyed out as well, so adjust the filter.
2. **Start OBS with the webcam allowed.** Add a space and `--enable-media-stream` to the end of the target of your OBS shortcut, then paste a URL copied while カメラ is selected. **Started this way, every other browser source in OBS can also use your camera and microphone without asking.** Do not use it if your scenes contain pages you do not trust.

Option 2 was checked with a test video up to the point where the camera starts, not with a real camera. Option 1 has not been checked yet.

### URL parameters

Add them after `index.html?`, joined with `&`.

| Parameter | Example | Meaning |
|---|---|---|
| `model` | `model=usagi` | The model to open (a folder name under `models/`; `usagi` if omitted) |
| `hair` | `hair=0` | Hide the hair (for checking the face; shown by default) |
| `ui` | `ui=0` | Hide the control panel |
| `bg` | `bg=transparent` | Background (`room`, `dark`, `white`, `green`, `transparent`) |
| `mode` | `mode=demo` | Drive mode (`mouse`, `camera`, `demo` = the scripted act) |
| `exp` | `exp=笑顔` | An expression, by its Japanese name; the model is held in it |
| `yaw`, `pitch`, `roll` | `yaw=20` | Head turn, nod and tilt in degrees; the model is held there |
| `cx`, `cy`, `zoom` | `zoom=2&cy=800` | View centre and size (the saved placement is then ignored) |
| `pair` | `pair=usagi` | Start with two characters; the value is the partner's model (`cx`, `cy` and `zoom` then set the frame shared by both) |

The sliders under キャラを作る人向け can also be set by name (for example `yawMax=25`; the names are in `PARAMS` and `TUNE` in `js/presets.js`). `set=`, which carries all tuning values, is produced by the OBS URL button.

## Make your own character

The new template sends part-specific line and color instructions during generation. The final review compares the original, approved reference and rendered model side by side. The new template records full-body or bust framing, legs and required parts before generation. If edits change the face or introduce noise, you can start again from the original image alone. New model checks also flag missing open and closed eye keys needed to render eyelashes. See the [creation checks](partsgen/WORKFLOW.md) and [reference image guide](partsgen/workflow/01_base.md) (Japanese). For narrow eyes, you can trace each eye opening separately when automatic detection includes skin.

From one character picture, an image generator (Codex CLI, or an agent with built-in image generation such as Antigravity) redraws the parts, and the bundled tools cut them out, place them and export a model.

1. **Set up**
   Follow "準備" (setup) in [partsgen/README.md](partsgen/README.md) to prepare the Python environment, Real-ESRGAN and an image-generation backend (Codex CLI, or built-in/external image generation checked with `pipeline.py check --backend external`; the built-in path has been verified end-to-end through expression extras, ear physics, eye/mouth key shapes, layered hair via `HD ingest`/`HD locks`, and WebGL2 rendering — see [partsgen/README.md](partsgen/README.md) for details).
2. **Give the agent the picture and a name**
   Open an AI coding agent (such as Claude Code or Antigravity) in this folder. Paste the prompt in [partsgen/MASTER_PROMPT.md](partsgen/MASTER_PROMPT.md) and change **only two lines: the path of the picture and the name you want (letters and digits)**.
3. **Decide at the stops**
   The agent stops for you at three points: whether the base picture looks like your character, which hair design to use, and how it feels when it moves. It does the rest.

The finished model goes to `models/<name>/` and opens from the selector at the top of the panel or with `start.bat --model <name>`.

- **It is not yet confirmed that one prompt always gives the same quality.** Every character so far was built while the tools and the workflow were still being fixed. What went wrong and how it was fixed is written into the workflow, but no new character has been run from scratch with the fixed workflow alone (what has been checked is listed at the top of `partsgen/MASTER_PROMPT.md`).
- Generated pictures differ every time, so results vary. The agent can only check still frames, so judge the motion by moving the model yourself. Telling the agent what feels wrong in your own words is enough.
- The character tools in `partsgen/` were made and tested on Windows. They are not tested on macOS or Linux (for just running the viewer, see "What you need" above).
- The prompt, the workflow and the notes are in Japanese. An agent that reads Japanese can follow them as they are.
- Use a picture you are allowed to use.
- A new character's settings (`partsgen/chars/<name>/char.json`) use the Unlimited format (`"format": 2`). Anything left out gets the defaults for full-body, soft bouncy motion and face finishing (see "Unlimited の書き方" in `partsgen/WORKFLOW.md`). Writing `"style": "cool"` switches to the cool-style defaults and mouth prompts (wide mouths, a single fang on one side, brows that never slant into a worried "/ \" shape, calmer motion); leave it out for the cute style. Settings in the original Keshin2D format (without `"format"`) are not read.

The settings and prompts of the bundled usagi (`partsgen/chars/usagi/`) and akuma (`partsgen/chars/akuma/`) are the examples for building a full-body character. akuma has legs drawn in that the original picture did not have, and uses `auto_calib`. For the cool style, see `partsgen/chars/kuro/` and `partsgen/chars/shiro/`.

## Documentation

Everything below except this page is in Japanese.

| Purpose | Read |
| --- | --- |
| Building your own character (requirements, setup, flow) | [partsgen/README.md](partsgen/README.md) |
| The prompt to give the agent | [partsgen/MASTER_PROMPT.md](partsgen/MASTER_PROMPT.md) |
| The main workflow: setup, stages 0–8 and the chapter index (Japanese) | [partsgen/WORKFLOW.md](partsgen/WORKFLOW.md) |
| How each part is made, settings and checks, in 8 chapters: reference images, hair, eyes and mouth, full body, swaying parts, `char.json`, checks, external image generation (Japanese) | [partsgen/workflow/](partsgen/workflow/) |
| Quality bar, how to check, failures and fixes | [partsgen/KNOWHOW.md](partsgen/KNOWHOW.md) |
| How the remote partner beta works, and the rules for changing it (Japanese) | [docs/ONLINE_DESIGN.md](docs/ONLINE_DESIGN.md) |
| Rules for coding agents | [AGENTS.md](AGENTS.md) |
| Change history | [CHANGELOG.md](CHANGELOG.md) |
| Contributing | [CONTRIBUTING.md](.github/CONTRIBUTING.md) |
| Third-party notices | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) |

Folder layout:

| Path | Contents |
|---|---|
| `index.html`, `js/avatar.js` | The viewer and the engine (loading, assembly, main loop) |
| `js/presets.js`, `js/gl.js`, `js/rig.js`, `js/rig_leg.js` | Parameter tables, WebGL, head and body pose, leg bending |
| `js/eyes.js`, `js/mouth.js`, `js/sway.js`, `js/hair.js`, `js/physics/` (one file per type), `js/pin_eyes.js`, `js/parts.js` | Eyes and brows, mouth position, hair sway, hair clumps, physics, ornament eyes, per-layer deformers |
| `js/render.js`, `js/input/`, `js/ui.js` | Rendering, input (inside `input/`: blinks and gaze `auto.js`, camera `camera.js`, mic lip sync `mic.js`, demo `demo.js`, tied together by `index.js`), control panel |
| `js/pair/`, `js/input/partner.js` | Pair mode: the partner's window and placement (`host.js`, `layout.js`), its settings (`panel.js`), what the partner does next (`brain.js`) and how it moves (`partner.js`), plus the remote partner panel (`room.js`) and the smoothing of incoming motion (`remote.js`). Design: [docs/PAIR_DESIGN.md](docs/PAIR_DESIGN.md) (Japanese); check: `node partsgen/tools/pair_check.mjs` |
| `js/bodypose.js` | Turns the camera body points into body turn, shoulder raise, lean and weight shift (check: `node partsgen/tools/bodypose_check.mjs`) |
| `js/pose.js` | The body and head pose math that does not touch the screen (motion scale, springs, body targets; check: `node partsgen/tools/pose_check.mjs`) |
| `js/state.js` | The table of the shared state (`ST`): which file writes and which reads each field (check: `node partsgen/tools/state_check.mjs`) |
| `js/urlopts.js`, `js/testhooks.js` | The URL options table and how they are read (check: `node partsgen/tools/urlopts_check.mjs`), and the hooks the check tools read |
| `js/keyshape.js` | Drives the eyes and the mouth by deforming drawn key shapes |
| `js/lipsync.js` | Microphone lip sync (volume and vowels) |
| `models/<name>/` | A model (`model.json` and `parts/*.png`). `usagi`, `usagi_agy`, `akuma`, `kuro` and `shiro` are bundled |
| `models/index.json` | The list for the model selector (`tools/serve.py` adds your own models automatically) |
| `tools/serve.py` | The local server used by `start.bat` and `start.sh` |
| `tools/room.py`, `tools/roomnet.py`, `tools/room_web/` | The remote partner room (beta) and the pages your partner sees. Design: [docs/ONLINE_DESIGN.md](docs/ONLINE_DESIGN.md) (Japanese); check: `python partsgen/tools/room_check.py` |
| `tools/check_repo.py` | Checks that the repository is complete and consistent |
| `tools/release_check.py` | Runs the pre-release checks in order and sums them up in one table (`--quick` takes seconds; the full run needs the characters' work folders) |
| `vendor/mediapipe/` | Webcam face, body and hand tracking (MediaPipe Tasks Vision 0.10.14 and the Face, Pose (lite) and Hand Landmarker models, with checksums in `SHASUMS256.txt`) |
| `partsgen/` | Tools and documents for building a new character; `partsgen/chars/` holds the template (`_template`) and the settings, prompts and original pictures of usagi, usagi_agy, akuma, kuro and shiro |
| `docs/images/` | Pictures used on this page |

It also runs from static hosting such as GitHub Pages, without the server. In that case the selector shows the models listed in `models/index.json`.

## Updating

If you already have a model named `shiro`, `kuro` or `usagi_agy`, back it up before updating. Keep your own models in separate folders to avoid overwriting bundled files.

**If you used git**: stop the server (the black console), run `git pull`, then open `start.bat`.

**If you used the ZIP**: extract the new ZIP into another folder and copy the models you made (`models/<name>/`) and their settings (`partsgen/chars/<name>/`) from the old folder to the same places.

Tuning values are stored in the browser and keep working. Nothing is installed, so to remove it, delete the folder (tuning values go away when you clear the site data in the browser).

## Questions and bug reports

Open an [issue](https://github.com/sa2kiryo/Keshin2D-Unlimited/issues/new/choose) and pick a template. [SUPPORT.md](.github/SUPPORT.md) has fixes for common problems and lists what to include. Do not report vulnerabilities in public issues; follow [SECURITY.md](.github/SECURITY.md).

For anything else, contact the author at <https://unlimited.prompton.io/> or on X: [@kakowara24](https://x.com/kakowara24).

The original Keshin2D is by rotejin ([rotejin/Keshin2D](https://github.com/rotejin/Keshin2D)). Please send questions about Keshin2D Unlimited here, not to rotejin.

## About the name

化身 (keshin) is the Japanese word that the English "avatar" originally translates. The name comes from the original Keshin2D. Keshin2D Unlimited is not a product of Live2D Inc., and it cannot load Live2D models (a model here is a `model.json` in this repository's own format plus PNG parts). It is not an official tool of OpenAI, Anthropic or Google either.

## License

- The code (`js/`, `tools/`, `partsgen/` and the rest) is under the [MIT License](LICENSE) (the copyright notice of the original Keshin2D, rotejin, is kept, and Kakko's is added). Two parts are under the Apache License 2.0: the MediaPipe files bundled in `vendor/mediapipe/`, and the code rewritten from PuruPuru PNGTuber's formulas and constants (the iris bounce in `js/sway.js` and the blink timing in `js/input/auto.js`).
- **The usagi, usagi_agy, akuma, kuro and shiro artwork** (the images in `models/usagi/`, `models/usagi_agy/`, `models/akuma/`, `models/kuro/` and `models/shiro/`, `partsgen/chars/usagi/src.png`, `partsgen/chars/akuma/src.png`, `partsgen/chars/kuro/src.png` and `partsgen/chars/shiro/src.png`, the reference video `partsgen/chars/usagi_agy/ref/head_circle_reference.mp4`, and the pictures in `docs/images/`) is Kakko's work and is under its own terms, separate from the MIT License (the same terms for all five; see [Terms for the artwork of the bundled characters](#terms-for-the-artwork-of-the-bundled-characters) below).
- Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

### Terms for the artwork of the bundled characters

The bundled usagi, usagi_agy, akuma, kuro and shiro (the artwork and the models built from it) may be used under these terms.

**You may**

- run the five models in Keshin2D Unlimited
- use the five models in your own personal streams (monetized streams, with ads, tips or members-only content, are fine too)
- touch them up inside Keshin2D Unlimited, such as adding expressions or improving the models (for your personal use only)

**You may not**

- extract the artwork and redistribute it on its own
- modify the characters (except the personal touch-ups above)
- use them commercially (monetizing your personal streams, as above, is not counted)

**When you publish videos or screenshots**

If you upload videos or screenshots showing any of the five models to YouTube, X or elsewhere, you must credit "Keshin2D Unlimited". A link to the GitHub repository (https://github.com/sa2kiryo/Keshin2D-Unlimited ) would be appreciated.

A character you build from your own picture is yours (subject to the rights in your source picture and the terms of the image generator you used).
