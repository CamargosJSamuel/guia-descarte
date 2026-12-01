/**
 * Progresso da coleta de fotos - Guia de Descarte
 * Recebe só contagens (nome, resíduo, nº de fotos). Nenhuma foto passa por aqui.
 * Instalação: veja ia_treino/PROGRESSO_LEIA.md
 */
const ABA = 'Progresso';

function aba_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(ABA);
  if (!sh) {
    sh = ss.insertSheet(ABA);
    sh.appendRow(['aparelho', 'quem', 'pasta', 'fotos', 'atualizado']);
    sh.setFrozenRows(1);
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

// Celular do coletor envia a contagem atual dele; substitui as linhas daquele aparelho.
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const d = JSON.parse(e.postData.contents);
    const aparelho = String(d.aparelho || '').slice(0, 40);
    if (!aparelho || typeof d.cont !== 'object') return json_({ ok: false, erro: 'dados' });
    const sh = aba_();
    const dados = sh.getDataRange().getValues();
    for (let i = dados.length - 1; i >= 1; i--) {
      if (dados[i][0] === aparelho) sh.deleteRow(i + 1);
    }
    const agora = new Date();
    const linhas = [];
    Object.keys(d.cont).forEach(quem => {
      const porPasta = d.cont[quem] || {};
      Object.keys(porPasta).forEach(pasta => {
        const n = Math.max(0, Math.min(10000, parseInt(porPasta[pasta], 10) || 0));
        if (n > 0) linhas.push([aparelho, String(quem).slice(0, 60), String(pasta).slice(0, 80), n, agora]);
      });
    });
    if (linhas.length) sh.getRange(sh.getLastRow() + 1, 1, linhas.length, 5).setValues(linhas);
    return json_({ ok: true });
  } finally {
    lock.releaseLock();
  }
}

// Painel do guia (?ia=1) lê o resumo por pessoa.
function doGet() {
  const dados = aba_().getDataRange().getValues().slice(1);
  const p = {};
  dados.forEach(([, quem, pasta, fotos, quando]) => {
    if (!quem) return;
    const x = p[quem] = p[quem] || { quem, total: 0, ultimo: 0, res: {} };
    x.res[pasta] = (x.res[pasta] || 0) + Number(fotos);
    x.total += Number(fotos);
    x.ultimo = Math.max(x.ultimo, new Date(quando).getTime());
  });
  return json_({ ok: true, pessoas: Object.values(p).sort((a, b) => b.total - a.total) });
}
