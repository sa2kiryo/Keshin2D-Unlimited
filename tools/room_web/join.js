// 離れた相方の、入室の画面。パスワードを送り、招いた人が「許可する」を押すのを待つ。
const $ = (s) => document.querySelector(s);
const say = (text, bad) => { $('#msg').textContent = text; $('#msg').className = bad ? 'bad' : ''; };
const lock = (on) => { $('#pw').disabled = $('#go').disabled = on; };

async function wait(first) {
  for (let miss = 0; ;) {
    let now = '';
    try { const r = await fetch('wait'); now = r.ok ? await r.text() : ''; } catch (e) { /* 下で数える */ }
    if (now === 'ok') { location.reload(); return; }
    if (now === 'wait') { miss = 0; lock(true); say('相手の「許可する」を待っています…'); } else if (now || ++miss > 5) {
      lock(false);
      if (!first) say(now === 'no' ? '入室が、ことわられました。' : now ? '時間が切れました。もう一度、入れてください。' : '部屋につながりません。相手に、部屋が開いているか聞いてください。', true);
      return;
    }
    first = false;
    await new Promise((r) => setTimeout(r, 1000));
  }
}
$('#f').addEventListener('submit', async (e) => {
  e.preventDefault();
  const pw = $('#pw').value.trim();
  if (!pw) { say('パスワードを入れてください。', true); return; }
  lock(true); say('確かめています…');
  try {
    const r = await fetch('join', { method: 'POST', body: pw });
    if (r.ok) { $('#pw').value = ''; wait(false); return; }
    say(await r.text() || '入れませんでした。URL を開き直してください。', true);
  } catch (err) { say('部屋につながりません。相手に、部屋が開いているか聞いてください。', true); }
  lock(false); $('#pw').select();
});
wait(true);   // 許可待ちの間に、開き直したとき
