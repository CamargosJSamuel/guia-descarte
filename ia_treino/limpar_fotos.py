"""Remove das pastas de treino as fotos que parecem de outro objeto (busca da web com resultados errados).

Para cada foto, compara a imagem com o "centro" da propria pasta e com o centro das demais.
Se ela se parece mais com outra pasta (ou e muito atipica), vai para '_removidas' dentro de uma COPIA da pasta.
Uso: python limpar_fotos.py ORIGEM DESTINO
"""
import os, re, sys, glob, shutil
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
import numpy as np
from PIL import Image, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG, DEST = sys.argv[1], sys.argv[2]
MAX_FRAC, MIN_FICAM, LIM = 0.25, 12, -0.02
import tf_keras as keras
base = keras.applications.MobileNet(input_shape=(224, 224, 3), alpha=1.0, include_top=False, pooling='avg', weights=None)
base.load_weights(os.path.join(RAIZ, 'ia_treino/dados/mobilenet_1_0_224_tf_no_top.h5'), by_name=True)


def emb(f):
    im = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
    w, h = im.size; z = min(w, h)
    im = im.crop(((w - z) // 2, (h - z) // 2, (w + z) // 2, (h + z) // 2)).resize((224, 224), Image.BICUBIC)
    return np.asarray(im, np.float32) / 127.5 - 1


pastas = {}
for d in sorted(glob.glob(os.path.join(ORIG, '*'))):
    m = re.match(r'(\d+)', os.path.basename(d))
    if m and os.path.isdir(d):
        pastas[d] = sorted(f for f in glob.glob(os.path.join(d, '*')) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')))
E_, K = [], []
files = [(d, f) for d, fs in pastas.items() for f in fs]
for i in range(0, len(files), 64):
    E_.append(base.predict(np.stack([emb(f) for _, f in files[i:i + 64]]), verbose=0))
E_ = np.concatenate(E_); E_ /= np.linalg.norm(E_, axis=1, keepdims=True)
ds = list(pastas); idx = np.array([ds.index(d) for d, _ in files])
cent = np.stack([E_[idx == j].mean(0) for j in range(len(ds))])
cn = cent / np.linalg.norm(cent, axis=1, keepdims=True)
rem = []
for j, d in enumerate(ds):
    ii = np.where(idx == j)[0]
    if len(ii) < 14: continue
    n = len(ii); own = np.array([(cent[j] * n - E_[i]) / (n - 1) for i in ii]); own /= np.linalg.norm(own, axis=1, keepdims=True)
    s_own = (own * E_[ii]).sum(1)
    oth = np.delete(cn, j, axis=0); s_oth = (E_[ii] @ oth.T).max(1)
    score = s_own - s_oth
    ordem = np.argsort(score)
    lim_n = min(int(n * MAX_FRAC), n - MIN_FICAM)
    for k in ordem[:lim_n]:
        if score[k] < LIM: rem.append(files[ii[k]])
print('removidas:', len(rem), 'de', len(files))
if os.path.exists(DEST): shutil.rmtree(DEST)
shutil.copytree(ORIG, DEST)
rs = {f for _, f in rem}
os.makedirs(os.path.join(DEST, '_removidas'), exist_ok=True)
for d, f in rem:
    rel = os.path.relpath(f, ORIG)
    dst = os.path.join(DEST, '_removidas', rel.replace(os.sep, '__'))
    shutil.move(os.path.join(DEST, rel), dst)
from collections import Counter
for d, c in Counter(d for d, _ in rem).most_common(12): print(c, os.path.basename(d))
