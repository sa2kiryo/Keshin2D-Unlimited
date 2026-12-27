# 変更履歴 / Changelog

このプロジェクトの主な変更を記録します。
All notable changes to this project are recorded here.

## 未公開 / Unreleased

- **2 体を並べて配信できる「ペア」**を足しました。メインは、今までどおり自分で動かします。サブは自動で動き、まわりを見たり、眠そうにしたり、メインが話すと頷いたり見つめたりします。距離・身長・サイズ・左右・手前と奥を変えられます。1 体のときの動きは変わりません。/ **Pair mode puts two characters side by side.** You drive the main one as before. The partner moves by itself: it looks around, gets sleepy, and nods or glances at the main one while they talk. Distance, height, size, sides and overlap are adjustable. Single-character use is unchanged.
- **離れた相方に、サブを動かしてもらえる「部屋」**を、ベータとして足しました。相方は、URL を開くだけで、自分のカメラでサブを動かせます。送るのは動きの数字と表情の名前だけで、映像・声・キャラの絵は送りません。初めは切です。使うには cloudflared が要ります（同梱していません）。しくみと、調整する所は `docs/ONLINE_DESIGN.md` にあります。 / **A remote partner can now drive the second character (beta).** They open a URL and use their own webcam. Only motion values and expression names are sent: no video, voice or character art. It is off until you open a room, and needs cloudflared (not bundled). `docs/ONLINE_DESIGN.md` (Japanese) explains the design and what to tune.
- **「OBS 用の URL をコピー」**が、2 体の配置と調整にも対応しました。OBS で開いた直後に、操作パネルと背景が 0.7 秒ほど映っていたのも直しました。OBS 32.2.2 の中での動きを確かめ、カメラの使い方を README に書きました。 / **The OBS URL** now carries the placement and tuning of both characters. The control panel and background no longer flash for about 0.7 seconds when OBS opens the page. Behaviour inside OBS 32.2.2 was checked, and the README explains how to use the webcam there.
- **上を向いたときの顔の輪郭**を、3D のモデルで測った奥行きに合わせました。ほおと顎の線がつぶれず、なめらかにつながります。横・上下を向いたときの目・眉・口にも、顔の丸みに沿った遠近が付きます。どのモデルでも、いつも効きます。 / The face outline now follows depth measured from 3D models, so the cheeks and jaw stay smooth when looking up. Eyes, brows and mouth also follow the curve of the face. Always on for every model.
- **口を開くと、顎が下がる**ようにしました。口パク・カメラ・表情・手動のどれでも、口の開きに合わせて動きます。歯を合わせた口（食いしばり・歯を見せた笑い）では動きません。どのモデルでも、いつも効きます。 / The jaw now drops as the mouth opens, for lip sync, camera, expressions and manual control. It stays put when the teeth are together. Always on for every model.
- **うさぎ・うさぎv2・あくまの頭が、丸く立体に動く**ようにしました。下を向くと頭のてっぺんが見えてきて、上を向くと前髪の分け目が頭のふちへ寄ります。横を向いたとき、奥の目のまつ毛が顔の輪郭から出なくなり、うさ耳やツノも頭と一緒に動きます。頭を 1 周まわしたお手本の動画（`partsgen/chars/usagi_agy/ref/head_circle_reference.mp4`）から、部品ごとの奥行きを逆算して合わせました。前髪の後ろに**後頭部の丸み**を足したので、下や斜め下を向いても頭が卵形に伸びず、耳と髪飾りの後ろから丸い後頭部が見えます。横髪の間に見えていた薄い横線と、うさぎの髪の左右に見えていた薄い四角い跡も消しました。あくまは、ツノの付け根を、横を向いても切り口が見えない形に整え、上を向いたときにあごの下からのぞいていた耳も消しました。ツノの脇の髪のふちも、横を向いたとき・髪が揺れたときに角ばらず、丸くつながります。向きの上限も、3 体とも左右 23・上 20.5・下 22 に変えました。`char.json` に `"headRound"` を書いたモデルだけに効きます（くろ・しろは前と同じ）。 / **The heads of usagi, usagi_agy and akuma now turn like rounded solids.** Looking down reveals the crown, looking up brings the parting toward the hairline, the far eye's lashes stay inside the face outline, and the rabbit ears and horns follow the head. Depths were recovered from a reference video of a full head circle (`partsgen/chars/usagi_agy/ref/head_circle_reference.mp4`). A separate rounded back of the head now sits behind the front hair, so the head no longer stretches into an egg shape when looking down or diagonally down. A faint horizontal line between the side locks and faint square patches in usagi's hair are gone too. Akuma's horns now taper into the hair, so no flat cut edge shows when the head turns, and the human ears that peeked out below the jaw when looking up are gone. The hair edge beside her horn also stays round when the head turns or the hair swings. The turn limits of all three models are now 23 left/right, 20.5 up and 22 down. Only models with `"headRound"` in `char.json` use it; kuro and shiro are unchanged.
- **新しいキャラを作るときも、頭が丸く立体に動く**ようになりました。ひな形（`partsgen/chars/_template/`）に `"headRound": {"auto": true}` が入り、後頭部の丸み・てっぺんの線・前髪の奥行き・頭の上の耳の動かし方を、書き出しが絵から決めます（`char.json` に書いた値が優先）。`pipeline.py verify` は、設定の入れ忘れと、頭のふちのへこみを見つけて、直し方を出します。向きの上限のひな形も、左右 23・上 20.5・下 22 に変えました。同梱のモデルの動きは変わりません。 / **New characters get the rounded head too.** The template now contains `"headRound": {"auto": true}`: at export, the back of the head, the crown line, the depth of the fringe and the motion of ears on top of the head are derived from the character's own art (values written in `char.json` take priority). `pipeline.py verify` reports missing settings and dents in the head outline, with suggested fixes. The template turn limits are now 23 left/right, 20.5 up and 22 down. The bundled models are unchanged.
- **くろが上を向いたとき**、緑の前髪の先の下に見えていた、小さな緑の切れ端を消しました。 / Removed a small green fragment that showed below kuro's green bang when looking up.

## [2.0.0] - 2026-12-19 — Keshin2D Unlimited ver2

- **イケメン系の表情スタイル `cool`** を追加しました。しろとくろで、眉、口、表情、おまかせの動きを試せます。 / The new `cool` style gives shiro and kuro their own brows, mouth shapes, expressions and demo performances.
- しろ（`shiro`）、くろ（`kuro`）、うさぎv2（`usagi_agy`）を追加し、従来のうさぎとあくまを含む5体を同梱しました。 / Three new models join usagi and akuma. Choose between five models in the viewer.
- **Web カメラで、上半身の動きも付けられる**ようにしました。パネルの「トラッキング」で「体」を入れると、体の向き・肩・傾きがアバターに付きます。カメラの映像は画面に出さず、読み取った点だけを右下の小窓に描きます。 / **Upper-body tracking:** with 体 (body) switched on under トラッキング (tracking), your body turn, shoulders and lean move the avatar. The webcam picture is never shown; the small check window draws only the tracked points.
- 外部の画像生成ツール向けに見本の準備と取り込みを整えました。全身の組み立て、目や口の差分、絵柄を確認する手順を追加しました。 / Updated reference preparation and import for external image generators. Added checks for full-body assembly, eye and mouth shapes, and visual consistency.
- 書き出し時に各パーツの範囲だけを保持するようにし、公開前の検査を同梱モデル全体に広げました。 / Export keeps cropped alpha masks for subsequent processing. Release checks now cover every model in the bundled list.

## [1.0.0] - 2026-12-03 — Keshin2D Unlimited ver1

Keshin2D Unlimited の最初の公開版です。もとにした Keshin2D 0.1.0（下）から分けた版です。 / The first public release of Keshin2D Unlimited, split from Keshin2D 0.1.0 (below).

- 全身のモデル・ふわふわの動き・顔の仕上げを、標準（`char.json` の `"format": 2` の初期値）にした。 / Full-body models, soft bouncy motion and face finishing are the standard (`"format": 2` defaults).
- エンジン（`js/`）と書き出しの道具（`partsgen/tools/build/`）を、役割ごとのファイルに分けた。レイヤーの後処理は `layer_ops`、揺れ物は名前つきの初期値（`"preset"`）。 / The engine and the export tools are split into files by role; layer post-processing is `layer_ops`, physics uses named presets.
- 同梱のモデルを、うさぎ（`usagi`）とあくま（`akuma`）にした（もとの kurage02・chiwa は入れていない）。 / The bundled models are usagi and akuma (kurage02 and chiwa are not included).
- 2 体とも使っていない、前の作り方を外した: 清書した閉じ目と途中のコマで動かす目、式で描く口（`mouthVector`）、毛束 1 つ = レイヤー 1 枚の髪、房で作る髪の手順（`hairlocks.py`・`hairclumps.py`・`hairseeds.py`・`hairpick.py`・`haircover.py`）。目と口はキーの形、髪は重ねる層だけになった（キーの形の無いモデルは開けない）。 / Removed the older methods neither bundled model uses (frame/closed-eye images, vector mouth, hair locks, the clump hair workflow); eyes and mouths are key shapes only, hair is layers only.
- 表情の標準を、ふんわり丸い口・やさしい目・12 個の表情にした。基準画像とモデルを数字で照らし合わせる `pipeline.py calib` と、書き出しのとき基準画像に合わせて値を決める `auto_calib` を足した。 / Softer default expressions (round mouths, gentle eyes, 12 expressions); added `pipeline.py calib` (numeric check against the base picture) and `auto_calib` (values matched to the base picture at export).
- 公開の前の確かめを、まとめて走らせる `tools/release_check.py` を足した（JS の文法・リポジトリの検査・git の衛生・`calib`・書き出しの比べ・64 姿勢・画面の操作・撮影の処理の残り）。 / Added `tools/release_check.py`, which runs the pre-release checks in order (JS syntax, repository checks, git hygiene, calib, re-export comparison, 64 poses, UI check, leftover processes).
- 追加で描かせた絵の仕上げ `extras.jobs.<番号>.bg_key`（単色の背景を抜く）と `patch`（もとの絵の一部だけを置き換える）を足した。あくまのパーカーの紐が、道具だけで作り直せるようになった。 / Added `bg_key` (remove a flat background) and `patch` (replace only part of the original picture) to `extras.jobs`; akuma's hoodie strings can now be rebuilt with the tools alone.
- 使われていない、前の作り方の指示文（髪のデザイン・房、全体の涙、閉じた目・笑った目の絵）と、書き出しの道具の中の、どこからも通らない髪の通り道・項目（`hair_drop`・`bangs_tip_y` など）を外した（2 体の書き出しは変わらない）。手順書の中の、エンジンのファイルの場所を、分けたあとの物に直した。 / Removed unused prompts and dead hair code paths and settings from older methods (the bundled models export unchanged), and updated engine file references in the guides.
- `char.json` の知らない項目の名前（つづりのまちがいなど）を、書き出しのときに、近い名前と一緒に知らせるようにした（一番上の名前の一覧 `partsgen/tools/build/char_keys.json`。`tools/check_repo.py` が、同梱の設定と登録もれを確かめる）。 / `pipeline.py` now warns about unknown `char.json` keys (typos) and suggests the closest name; the known top-level keys live in `partsgen/tools/build/char_keys.json`, and `tools/check_repo.py` checks the bundled settings and missing registrations.

## もとにした版 / Original

以下は、ろてじんさんの [Keshin2D](https://github.com/rotejin/Keshin2D) の記録です。 / The entries below are from rotejin's Keshin2D.

## [0.1.0] - 2026-11-25

最初の公開版です。 / First public release.

### ビューア

- キャラクターの絵を、ブラウザ（WebGL2）で動かす 2D アバター。顔の向き・視線・まばたき・表情 22 個・口・髪と飾りの揺れ。
- 動かし方は 3 つ: マウス、Web カメラ（同梱の MediaPipe。インターネットなしで動く）、おまかせ（約 14 秒のひとり芝居）。
- マイクの口パク（声の母音で、口の形が変わる）と、口パクデモ。
- 操作パネルは 3 層（ふだんの画面・好みに合わせる・キャラを作る人向け）。パネルの上の欄で、モデルを切り替える。
- OBS のブラウザソース用の URL（透過・パネルなし・調整した値つき）。
- 外への通信なし。調整した値は、ブラウザに保存する。
- 起動は `start.bat`・`start.sh`・`python tools/serve.py`（Python の標準ライブラリだけ）。ファイルを置くだけの場所（GitHub Pages など）でも動く。

### 同梱のモデル

- クラゲちゃん（`kurage02`）と、チワちゃん（`chiwa`）。どちらも MIT License。
- チワちゃんは、絵 1 枚から、このリポジトリの道具と手順で、最後まで通して作ったモデル（記録は `partsgen/chars/chiwa/NOTES.md`）。

### キャラを作る道具（partsgen）

- キャラクターの絵 1 枚から、画像生成（Codex CLI）と道具で、モデルを作る手順書・指示文・道具（Windows で確かめた）。
- 目と口を、描かせた差分シートから「キーの形」にして動かす作り。髪を、大きな房のパーツで揺らす作り。飾り・帽子・動物の耳などの揺れ物。
- 確かめる道具: 画面の操作の自動確認（40 項目）、決まった姿勢の撮影と画素での比較、実際の時間の録画、揺れの回数を数える道具。

### 文書と検証

- README（日本語・英語）、新しいキャラを作る手順書（日本語）、AI のコーディングエージェント向けの手引き（`AGENTS.md`）。
- セキュリティポリシー、サポート、開発への参加の案内、Issue と Pull Request のテンプレート。
- リポジトリの検査（`tools/check_repo.py`）と、GitHub Actions での自動検査。

### English

- A 2D avatar that runs in the browser (WebGL2): head turn, gaze, blinks, 22 expressions, mouth shapes, hair and accessory physics.
- Three ways to drive it: the mouse, a webcam (bundled MediaPipe, works offline) and a scripted idle act. Microphone lip sync that picks mouth shapes from vowels.
- A three-level control panel, a model selector, and a URL for an OBS browser source. No outside network access; tuning values stay in the browser.
- Starts with `start.bat`, `start.sh` or `python tools/serve.py` (Python standard library only), and also runs from static hosting such as GitHub Pages.
- Bundled models: kurage02 and chiwa, both under the MIT License. chiwa was built end to end from a single character image with the tools in this repository.
- `partsgen/`: tools, a workflow and an agent prompt for building a model from a single character image with an image-generating Codex CLI (documentation in Japanese; tested on Windows).
- Japanese and English READMEs, a guide for coding agents (`AGENTS.md`), security, support and contributing guides, issue and pull request templates.
- Repository checks (`tools/check_repo.py`) and CI on GitHub Actions.

[2.0.0]: https://github.com/sa2kiryo/Keshin2D-Unlimited/releases/tag/v2.0.0
[1.0.0]: https://github.com/sa2kiryo/Keshin2D-Unlimited/releases/tag/v1.0.0
[0.1.0]: https://github.com/rotejin/Keshin2D/releases/tag/v0.1.0
