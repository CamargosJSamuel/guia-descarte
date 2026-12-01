/**
 * Recebe as fotos da pagina coletar.html e salva em uma pasta do Google Drive.
 * Como usar (uma vez, na conta Google que vai guardar as fotos):
 * 1. Crie uma pasta no Drive (ex.: "Fotos Guia Descarte") e copie o ID dela (parte final do link da pasta).
 * 2. Em script.google.com, crie um projeto e cole este codigo. Preencha PASTA_ID e TOKEN (invente uma senha longa).
 * 3. Implantar > Nova implantacao > Tipo: App da Web > Executar como: Eu > Quem tem acesso: Qualquer pessoa.
 * 4. Copie o endereco do App da Web e o TOKEN e me envie para colocar na pagina (UPLOAD_URL e UPLOAD_TOKEN).
 * Atencao: quem souber o endereco e o token consegue enviar arquivos. Nao publique esses dois valores.
 */
const PASTA_ID = 'COLE_AQUI_O_ID_DA_PASTA';
const TOKEN = 'INVENTE_UMA_SENHA_LONGA';
const MAX_BYTES = 3 * 1024 * 1024;

function doPost(e) {
  try {
    const d = JSON.parse(e.postData.contents);
    if (d.token !== TOKEN) return saida({ ok: false, erro: 'token' });
    const bytes = Utilities.base64Decode(d.dados);
    if (bytes.length > MAX_BYTES) return saida({ ok: false, erro: 'grande' });
    const raiz = DriveApp.getFolderById(PASTA_ID);
    const nomePasta = String(d.pasta).replace(/[\\/:*?"<>|]/g, '-').slice(0, 80);
    const it = raiz.getFoldersByName(nomePasta);
    const pasta = it.hasNext() ? it.next() : raiz.createFolder(nomePasta);
    const nome = String(d.nome).replace(/[\\/:*?"<>|]/g, '-').slice(0, 120);
    if (pasta.getFilesByName(nome).hasNext()) return saida({ ok: true, repetido: true });
    pasta.createFile(Utilities.newBlob(bytes, 'image/jpeg', nome));
    return saida({ ok: true });
  } catch (err) {
    return saida({ ok: false, erro: String(err) });
  }
}

function saida(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
