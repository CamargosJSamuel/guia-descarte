"""Limpeza por validacao cruzada: remove fotos cujo rotulo (a pasta) o modelo contesta com confianca.

Cada foto e avaliada por um classificador que NAO viu aquela foto (5 grupos). Se ele da pouca chance a pasta
da foto e muita chance a outra pasta, a foto vai para '_removidas' em uma COPIA. Limite de 30% por pasta.
Uso: python limpar_fotos2.py ORIGEM DESTINO
"""
import os, re, sys, glob, shutil
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
import numpy as np
from PIL import Image, ImageOps
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG, DEST = sys.argv[1], sys.argv[2]
P_OWN, P_OTHER, MAX_FRAC, MIN_FICAM = 0.20, 0.45, 0.30, 15
import tf_keras as keras
base = keras.applications.MobileNet(input_shape=(224, 224, 3), alpha=1.0, include_top=False, pooling='avg', weights=None)
base.load_weights(os.path.join(RAIZ, 'ia_treino/dados/mobilenet_1_0_224_tf_no_top.h5'), by_name=True)

def emb(f, flip=False):
    im = ImageOps.exif_transpose(Image.open(f)).convert('RGB'); w, h = im.size; z = min(w, h)
    im = im.crop(((w - z) // 2, (h - z) // 2, (w + z) // 2, (h + z) // 2)).resize((224, 224), Image.BICUBIC)
    if flip: im = ImageOps.mirror(im)
    return np.asarray(im, np.float32) / 127.5 - 1

files, y = [], []
for d in sorted(glob.glob(os.path.join(ORIG, '*'))):
    m = re.match(r'(\d+)', os.path.basename(d))
    if m and os.path.isdir(d):
        for f in sorted(glob.glob(os.path.join(d, '*'))):
            if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')): files.append((d, f)); y.append(int(m.group(1)) - 1)
y = np.array(y); NC = y.max() + 1
E = np.concatenate([base.predict(np.stack([emb(f) for _, f in files[i:i + 64]]), verbose=0) for i in range(0, len(files), 64)])
E /= np.linalg.norm(E, axis=1, keepdims=True)
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
oof = np.zeros((len(y), NC))
skf = StratifiedKFold(5, shuffle=True, random_state=0)
for tr, te in skf.split(E, y):
    clf = LogisticRegression(C=20, max_iter=300).fit(E[tr], y[tr])
    pr = np.zeros((len(te), NC)); pr[:, clf.classes_] = clf.predict_proba(E[te]); oof[te] = pr
own = oof[np.arange(len(y)), y]; oth = np.where(np.eye(NC)[y] > 0, 0, oof).max(1)
print('acerto cruzado (pasta = rotulo): %.1f%%' % (100 * np.mean(oof.argmax(1) == y)))
rem = []
for k in range(NC):
    ii = np.where(y == k)[0]
    if len(ii) < 20: continue
    cand = [i for i in ii if own[i] < P_OWN and oth[i] > P_OTHER]
    cand.sort(key=lambda i: own[i] - oth[i])
    lim = min(int(len(ii) * MAX_FRAC), len(ii) - MIN_FICAM)
    rem += cand[:lim]
print('removidas:', len(rem), 'de', len(y))
if os.path.exists(DEST): shutil.rmtree(DEST)
shutil.copytree(ORIG, DEST); os.makedirs(os.path.join(DEST, '_removidas'), exist_ok=True)
for i in rem:
    d, f = files[i]; rel = os.path.relpath(f, ORIG)
    shutil.move(os.path.join(DEST, rel), os.path.join(DEST, '_removidas', rel.replace(os.sep, '__')))
