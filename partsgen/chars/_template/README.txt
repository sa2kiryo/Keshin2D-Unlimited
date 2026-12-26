新しいキャラの出発点。このフォルダを chars/<キャラ名>/ へ写して使う（キャラ名は英数字。モデル名にもなる）。

同梱名 usagi / usagi_agy / akuma / kuro / shiro は新規キャラに使わない。cool の手本は kuro と shiro。

新規作成は WORKFLOW.md 冒頭の「新規作成で抜かさない確認」に従う。生成前に creation で範囲と特徴を決め、原画と照合し、全身なら段階2で脚やしっぽを計画し6aで組み立てる。ノイズが増えたら workflow/01_base.md の --source-only を使い、悪化した案を繰り返し編集しない。base・eyes・final の目視結果を PY review に記録し、止まる所2の前に PY ready を通す。
置き直す項目と、どの段階で決めるかは、pipeline.py todo <キャラ名> が出す（一覧は partsgen/tools/build/todo.json。前は char.json の _todo に書いていた）。

prompts/（このフォルダには無い。chars/<キャラ名>/prompts/ を作って書く）:
  - 自分で書く物: prompt_00・01・03・03b・04・11（あるキャラは 05・12・13。全身のキャラは 00f）、hair_key.txt。
    chars/usagi/prompts・chars/akuma/prompts の同じ名前の物を手本に、このキャラの髪型・服・飾りの言葉で書く（WORKFLOW.md の「絵の番号」と「髪」の章）。
  - prompt_00f（元の絵 → 全身の基準画像。元の絵の最小限の手直し。頭身・ポーズ・服のしわと陰影は元の絵のまま）の手本は、このフォルダの prompt_example_00f.txt。
    元の絵が 2:3 でなければ、道具が、元の絵を縮めずに 2:3 のまん中に置いた見本を src.png として渡す（char.json の "full_pad": false でやめる）。
  - prompt_00（元の絵 1 枚 → 正面の基準画像）の手本は、このフォルダの prompt_example_00.txt（もとの Keshin2D の kurage02 の物）。
    00f を描かせたときは、その中の「full.png」の段落を足す（00f の上の部分を、比率を変えずに大きく清書させる）。
    usagi の prompt_00.txt は、小物を拡大した見本（items.png）も渡す形（char.json の job_inputs）。小物が小さい全身の絵なら、こちらを手本にする。
  - hair_key.txt は、保存する名前を {OUT}.png と書く（道具が、key_1・key_2 に置き換える）。
  - 書かなくてよい物: 21〜36（顔のパーツ・表情差分）と 61〜68（キーの形のシート）は、partsgen/tools/codex の共通の指示文が自動で使われる。
    キャラ特有の事情（眼帯、ケモ耳、顔の印など）を書き足すときだけ、同じ番号の prompt_<番号>.txt を置く（そちらが優先される）。
  - 揺れ物・飾り・全身の服と脚（40 以降）の手本は、chars/usagi/prompts/prompt_42〜58（char.json の extras.jobs と組で読む）。
    頭の上の、動物の耳（ケモ耳）の手本は、このフォルダの prompt_example_kemomimi.txt（WORKFLOW.md の「揺れ物」の章の「ケモ耳」）。
  - 外部・内蔵の画像生成（Codex CLI を使わない方式）を使うときは、pipeline.py prep / hairdraw.py prep が指示文の末尾に「透過 PNG 優先・透過できないツールのみ単色背景フォールバック」の案内を自動で足す（緑系のキャラなどで緑以外が選ばれた場合も、上の #00FF00 を読み替える案内が付く）。

書き方は Unlimited（"format": 2）。書かない項目は、partsgen/tools/build/format2_defaults.json の初期値（usagi で決めた、全身・ふわふわの動き・顔の仕上げ）になる。
変えたい所だけ書く（使わない項目は null）。レイヤーの後処理は layer_ops、揺れ物は "preset"（todo.json の t09〜t12。WORKFLOW.md の「Unlimited の書き方」）。

中身は、今の作り方（目と口はキーの形、頭は丸く立体に動かす、向きの上限は広く）の値:
  - headRound: {"auto": true}（消さない）: 頭を、球に近い 1 つの丸みとして動かす（usagi・usagi_agy・akuma と同じしくみ）。後頭部の丸みを作るか・てっぺんの線を分ける範囲・
    前髪の奥行き front などは、書き出しのとき、このキャラの絵から決まる（model_out.log の「head_dome（auto）」「headRound（auto）」と、_check/auto_calib.json）。書いた値が勝つ。段階 6 で必ず見る（todo の t55）
  - tune: 向きの上限 左右 23・上 20.5・下 22・かしげ 25（headRound と組の値）、lash・browBounce・faceFit・mouthFit・eyeFit・headTilt・faceDown が 1
  - params.browShow、browAmp、lashOver 0、lidShadow
  - extras.jobs の 61〜68（キーの形のシート。範囲 box は kurage02 の値なので、段階 5c で必ず置き直す）
  - hair（重ねる層の方式。akuma の値。back の box・size は段階 2、layers・center_x などは段階 5b で置き直す）
値は、もとの Keshin2D の kurage02 の char.json から写した（このリポジトリには入っていない）。このひな形と MASTER_PROMPT.md で、開発中に 5 体を通している（確かめてある範囲は、MASTER_PROMPT.md の冒頭）。

段階5cで左右の開き目と閉じ目（open・closed）の線と絵を確認する。閉じ目が欠けると通常のまつげも消える。

style_review は有効。style_notes の common と該当部位に線・色・影の特徴を書き、最後に比較表を見て review style を記録する。設定は workflow/05_char_json.md を参照。

白目の判定に肌や二重の線が混ざる場合は、eye_open_simple.opening に L・R ごとに目の開きを囲む点列を指定できる。各点は eyeL.box・eyeR.box の左上からの整数 [x,y]。R は左右反転後に測る。未指定の側は自動判定。PY face 後に eye/eyeL_mask.png と eye/eyeR_mask.png で原画と領域を見比べる。
