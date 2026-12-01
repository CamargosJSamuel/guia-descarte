r"""Baixa imagens da internet para cada residuo do Guia de Descarte e salva nas pastas de treino.

Como usar (Windows, na pasta onde estao este arquivo e o requirements.txt):
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python baixar_fotos.py

Coloque este arquivo ao lado da pasta "Guia Descarte - fotos para treino" (a do ZIP):
as imagens entram nas pastas que ja existem. Se a pasta nao existir, ela e criada.

Opcoes:
    --pasta CAMINHO    pasta de destino (padrao: "Guia Descarte - fotos para treino" ao lado deste arquivo)
    --max N            maximo de imagens por pasta, contando as que ja existem (padrao 24)
    --so-prioridade    so as pastas marcadas (PRIORIDADE)
    --sem-google       usa so o Bing (padrao: Bing + Google)
    --maos             busca so fotos com o residuo na mao/bancada (use com --max maior, ex.: --max 100)
    --so NUM [NUM ...] so estes numeros de pasta (ex.: --so 14 40 77)

Pode parar (Ctrl+C) e rodar de novo: continua de onde parou, sem repetir imagens.
As imagens baixadas ficam com nome "web_*.jpg". Suas proprias fotos nao sao alteradas.
Uso interno: as imagens sao de terceiros, ficam so no seu computador e nao devem ser publicadas.
"""
import argparse
import logging
import re
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps

# Redes corporativas com proxy que inspeciona HTTPS: usa o repositorio de certificados do Windows.
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# (numero da pasta, nome, prioridade, termos de busca)
RESIDUOS = [
    (1, 'Folha de papel', True, ['folha sulfite amassada', 'papel A4 impresso', 'folha de caderno']),
    (2, 'Papelão', False, ['caixa de papelão desmontada', 'papelão ondulado', 'caixa de papelão amassada']),
    (3, 'Tubete de papelão', False, ['tubete de papelão', 'tubo de papelão bobina', 'rolo vazio papel toalha']),
    (4, 'Plástico stretch', False, ['filme stretch usado', 'bobina stretch', 'plástico filme palete']),
    (5, 'Tubete de plástico', False, ['tubete plástico bobina', 'tubo plástico industrial']),
    (6, 'Resto de comida', False, ['resto de comida prato', 'sobras de alimento', 'maçã mordida']),
    (7, 'Película do café', False, ['película de café torrado', 'chaff café', 'casca prata café']),
    (8, 'Descarte de café', False, ['borra de café', 'grãos de café torrado', 'pó de café derramado']),
    (9, 'Embalagem aluminizada', True, ['embalagem de café vazia', 'pacote de café a vácuo', 'embalagem metalizada amassada']),
    (10, 'Teflon', False, ['fita veda rosca', 'fita teflon seladora', 'fita PTFE']),
    (11, 'Etiqueta adesiva', False, ['rolo de etiqueta adesiva', 'liner etiqueta', 'etiquetas térmicas']),
    (12, 'Fita adesiva transparente', False, ['fita adesiva embolada', 'rolo durex largo', 'fita crepe usada']),
    (13, 'Isopor (poliestireno)', True, ['isopor de embalagem', 'bandeja de isopor', 'pedaços de isopor']),
    (14, 'Copo de poliestireno', True, ['copo descartável plástico amassado', 'copinho de café descartável', 'copo plástico 200ml']),
    (15, 'Talher de plástico', False, ['talher descartável', 'garfo plástico', 'colher descartável']),
    (16, 'Ribbon', False, ['ribbon impressora etiqueta usado', 'ribbon cera']),
    (17, 'Folha de papel plastificada', True, ['folha plastificada', 'papel laminado', 'aviso plastificado']),
    (18, 'Papel toalha', False, ['papel toalha usado amassado', 'papel toalha interfolha']),
    (19, 'Cordão de crachá', True, ['cordão de crachá', 'cordão porta crachá']),
    (20, 'Touca', False, ['touca descartável TNT', 'touca sanfonada']),
    (21, 'EPI usado', True, ['máscara PFF2 usada', 'protetor auricular plug', 'luva de segurança usada']),
    (22, 'Pano Perfex contaminado', False, ['pano perfex sujo de óleo', 'estopa suja', 'pano multiuso contaminado']),
    (23, 'EPI contaminado com produto químico', False, ['luva suja de graxa', 'luva nitrílica contaminada', 'avental PVC sujo']),
    (24, 'Embalagem vazia de produto químico', False, ['bombona plástica 20 litros', 'galão produto químico vazio', 'frasco de produto de limpeza industrial']),
    (25, 'Embalagem com resto de produto químico', True, ['galão com produto químico', 'frasco com líquido']),
    (26, 'Travesseiro e manta de absorção', False, ['manta absorvente derramamento', 'travesseiro absorvente', 'kit mitigação derramamento']),
    (27, 'Kit mouse e teclado', False, ['teclado de computador usado', 'mouse de computador', 'teclado quebrado']),
    (28, 'Headset', False, ['headset com microfone', 'fone de ouvido com fio']),
    (29, 'Envelope', True, ['envelope pardo', 'envelope branco carta', 'envelope kraft']),
    (30, 'Saco de papel limpo', True, ['saco de papel kraft', 'sacola de papel', 'saco de pão']),
    (31, 'Divisória de papelão', False, ['divisória de papelão colmeia', 'separador de papelão caixa']),
    (32, 'Sacola plástica', True, ['sacola plástica amassada', 'saco plástico transparente']),
    (33, 'Pote e tampa de plástico', True, ['pote descartável PP marmita', 'pote de sorvete vazio', 'pote de margarina']),
    (34, 'Garrafa PET', False, ['garrafa PET amassada', 'garrafa de refrigerante vazia', 'garrafa de água 500ml']),
    (35, 'Garrafa de polietileno (leite e suco)', False, ['garrafa de iogurte vazia', 'frasco PEAD', 'garrafinha de leite']),
    (36, 'Pote de vidro', True, ['pote de vidro vazio', 'pote de palmito', 'pote de geleia vidro']),
    (37, 'Garrafa de vidro', False, ['garrafa de cerveja vazia', 'garrafa long neck', 'garrafa de vinho vazia']),
    (38, 'Cacos de vidro', False, ['cacos de vidro no chão', 'vidro quebrado']),
    (39, 'Frasco de laboratório limpo', False, ['frasco âmbar vidro', 'vidraria de laboratório', 'béquer']),
    (40, 'Lata de bebida', False, ['lata de alumínio amassada', 'latinha de refrigerante vazia']),
    (41, 'Peça metálica de manutenção', False, ['sucata metálica', 'peças de ferro usadas', 'rolamento usado']),
    (42, 'Parafuso, porca e arruela', False, ['parafusos e porcas soltos', 'arruelas']),
    (43, 'Ferramenta quebrada', False, ['ferramenta quebrada', 'chave de boca velha', 'alicate velho']),
    (44, 'Arame', False, ['arame retorcido', 'rolo de arame', 'arame de amarração']),
    (45, 'Copo de papel', True, ['copo de papel descartável café', 'copo de papel amassado']),
    (46, 'Avental descartável (TNT)', False, ['avental descartável TNT', 'avental descartável branco']),
    (47, 'Macacão descartável', False, ['macacão descartável branco', 'macacão de proteção tyvek']),
    (48, 'Guardanapo', False, ['guardanapo de papel amassado', 'guardanapo usado']),
    (49, 'Cápsula de café usada', False, ['cápsula de café usada', 'cápsula nespresso usada', 'cápsula dolce gusto usada']),
    (50, 'Palete quebrado', False, ['palete de madeira quebrado', 'pallet velho']),
    (51, 'Caixote', False, ['caixote de madeira', 'caixote de feira']),
    (52, 'Filtro de óleo', False, ['filtro de óleo usado']),
    (53, 'Lata de tinta', False, ['lata de tinta vazia usada', 'galão de tinta usado']),
    (54, 'Pincel com tinta', False, ['pincel sujo de tinta', 'rolo de pintura usado']),
    (55, 'Filtro de papel com borra', False, ['filtro de papel com borra', 'coador de papel usado']),
    (56, 'Saquinho de chá', False, ['saquinho de chá usado']),
    (57, 'Big bag', False, ['big bag vazio', 'big bag dobrado', 'bag de ráfia']),
    (58, 'Marmita de alumínio', False, ['marmitex de alumínio usada', 'quentinha de alumínio']),
    (59, 'Marmita de isopor', True, ['marmitex de isopor', 'quentinha de isopor']),
    (60, 'Cascas de fruta', False, ['casca de banana', 'casca de laranja', 'restos de frutas']),
    (61, 'Podas e folhas', False, ['folhas secas e galhos', 'resto de poda']),
    (62, 'Curativo usado', False, ['curativo usado', 'gaze usada', 'band-aid usado']),
    (63, 'Luva de procedimento', False, ['luva de procedimento usada', 'luva nitrílica azul descartável']),
    (64, 'Papel higiênico', False, ['papel higiênico']),
    (65, 'Pilha', False, ['pilhas usadas', 'pilha AA AAA', 'bateria 9V', 'pilha botão CR2032']),
    (66, 'Bateria de lítio (celular e ferramenta)', False, ['bateria de celular', 'bateria de parafusadeira', 'bateria 18650']),
    (67, 'Monitor', False, ['monitor de computador usado', 'monitor quebrado']),
    (68, 'Cabo e carregador', False, ['carregador de celular', 'cabo USB', 'fonte de notebook']),
    (69, 'Calculadora', False, ['calculadora de mesa', 'calculadora científica']),
    (70, 'Extensão elétrica', False, ['extensão elétrica', 'régua de tomadas', 'filtro de linha']),
    (71, 'Placa eletrônica', False, ['placa eletrônica', 'placa de circuito', 'placa-mãe']),
    (72, 'Lâmpada fluorescente tubular', False, ['lâmpada fluorescente tubular', 'lâmpada tubular queimada']),
    (73, 'Lâmpada fluorescente compacta', False, ['lâmpada fluorescente compacta espiral', 'lâmpada eletrônica 3U']),
    (74, 'Lâmpada de LED', False, ['lâmpada LED bulbo', 'lâmpada tubular LED', 'lâmpada dicroica']),
    (75, 'Lâmpada de emergência', False, ['luminária de emergência LED']),
    (76, 'Lata de aerossol (spray em geral)', False, ['lata de spray vazia', 'tinta spray', 'desengripante spray', 'aerossol usado']),
    (77, 'Nenhum resíduo', False, ['mesa vazia', 'piso industrial', 'lixeiras coloridas vazias']),
]

# Termos extras (variacoes de cada residuo), para mais variedade de fotos
EXTRA = {
"1": [
"Folha de papel sulfite branca",
"Folha de papel folha amassada",
"Folha de papel dobrada",
"Folha de papel impressa",
"Folha de papel rasgada"
],
"2": [
"Papelão caixa fechada",
"Papelão aberta",
"Papelão desmontada/achatada",
"Papelão rasgada",
"Papelão ondulado visto de lado"
],
"3": [
"Tubete de papelão tubo de bobina",
"Tubete de papelão rolo de papel higiênico/toalha vazio",
"Tubete de papelão tubete grosso industrial",
"Tubete de papelão cortado",
"Tubete de papelão amassado"
],
"4": [
"Plástico stretch filme stretch embolado",
"Plástico stretch bobina usada",
"Plástico stretch filme enrolado em palete",
"Plástico stretch pedaços amassados",
"Plástico stretch filme preto"
],
"5": [
"Tubete de plástico tubo plástico de bobina (branco",
"Tubete de plástico cinza",
"Tubete de plástico preto)",
"Tubete de plástico cortado",
"Tubete de plástico em pilha"
],
"6": [
"Resto de comida arroz e feijão no prato",
"Resto de comida restos misturados",
"Resto de comida cascas e sobras",
"Resto de comida maçã mordida",
"Resto de comida pão"
],
"7": [
"Película do café película solta (casquinha clara) em monte",
"Película do café na mão",
"Película do café no chão perto do torrador",
"Película do café em saco"
],
"8": [
"Descarte de café borra molhada",
"Descarte de café grãos torrados",
"Descarte de café pó",
"Descarte de café grãos derramados",
"Descarte de café café no chão"
],
"9": [
"Embalagem aluminizada pacote de café almofada",
"Embalagem aluminizada a vácuo (tijolinho)",
"Embalagem aluminizada stand up com válvula",
"Embalagem aluminizada sachê",
"Embalagem aluminizada aberto"
],
"10": [
"Teflon fita de teflon (veda rosca) branca",
"Teflon fita PTFE marrom de seladora",
"Teflon rolo",
"Teflon pedaços"
],
"11": [
"Etiqueta adesiva rolo de etiquetas",
"Etiqueta adesiva etiquetas soltas",
"Etiqueta adesiva papel de fundo (liner) com sobras",
"Etiqueta adesiva etiqueta colada em caixa",
"Etiqueta adesiva embolada"
],
"12": [
"Fita adesiva transparente rolo de fita larga",
"Fita adesiva transparente fita embolada",
"Fita adesiva transparente pedaços grudados",
"Fita adesiva transparente fita crepe",
"Fita adesiva transparente fita marrom"
],
"13": [
"Isopor (poliestireno) placas",
"Isopor (poliestireno) blocos de proteção de embalagem",
"Isopor (poliestireno) bolinhas",
"Isopor (poliestireno) bandeja",
"Isopor (poliestireno) pedaços quebrados"
],
"14": [
"Copo de poliestireno copinho branco ou transparente de água/café (50 a 300 ml)",
"Copo de poliestireno amassado",
"Copo de poliestireno empilhado",
"Copo de poliestireno com resto",
"Copo de poliestireno na mesa"
],
"15": [
"Talher de plástico garfo",
"Talher de plástico faca",
"Talher de plástico colher descartável (branco",
"Talher de plástico transparente",
"Talher de plástico preto)"
],
"16": [
"Ribbon rolo de ribbon de impressora de etiqueta",
"Ribbon ribbon usado (filme preto com \"negativo\")",
"Ribbon tubete com sobra"
],
"17": [
"Folha de papel plastificada crachá ou aviso plastificado",
"Folha de papel plastificada folha laminada",
"Folha de papel plastificada cardápio plastificado",
"Folha de papel plastificada dobrada",
"Folha de papel plastificada cortada"
],
"18": [
"Papel toalha folha de papel toalha usada e amassada",
"Papel toalha interfolha",
"Papel toalha rolo",
"Papel toalha bolinhas de papel no lixo do banheiro"
],
"19": [
"Cordão de crachá cordão com e sem crachá",
"Cordão de crachá cores variadas",
"Cordão de crachá enrolado",
"Cordão de crachá presilha e gancho visíveis"
],
"20": [
"Touca touca TNT branca",
"Touca azul",
"Touca sanfonada",
"Touca usada",
"Touca amassada"
],
"21": [
"EPI usado máscara PFF2",
"EPI usado máscara descartável",
"EPI usado luva de pano/PU usada",
"EPI usado protetor auricular plug",
"EPI usado luva nitrílica limpa"
],
"22": [
"Pano Perfex contaminado pano perfex manchado de óleo/produto",
"Pano Perfex contaminado estopa suja",
"Pano Perfex contaminado pano dobrado e embolado"
],
"23": [
"EPI contaminado com produto químico luva nitrílica/PVC suja de produto",
"EPI contaminado com produto químico avental de PVC sujo",
"EPI contaminado com produto químico respirador sujo",
"EPI contaminado com produto químico luva de mecânico com graxa"
],
"24": [
"Embalagem vazia de produto químico galão",
"Embalagem vazia de produto químico bombona (azul",
"Embalagem vazia de produto químico branca)",
"Embalagem vazia de produto químico frasco",
"Embalagem vazia de produto químico balde"
],
"25": [
"Embalagem com resto de produto químico galão ou frasco com líquido dentro",
"Embalagem com resto de produto químico bombona com resto",
"Embalagem com resto de produto químico frasco de laboratório com produto"
],
"26": [
"Travesseiro e manta de absorção manta absorvente branca/cinza",
"Travesseiro e manta de absorção travesseiro absorvente",
"Travesseiro e manta de absorção cordão absorvente",
"Travesseiro e manta de absorção kit de derramamento",
"Travesseiro e manta de absorção usados"
],
"27": [
"Kit mouse e teclado teclado com e sem fio",
"Kit mouse e teclado mouse",
"Kit mouse e teclado teclado quebrado",
"Kit mouse e teclado sem teclas",
"Kit mouse e teclado com fio enrolado"
],
"28": [
"Headset headset com microfone",
"Headset fone de ouvido com fio",
"Headset fone intra-auricular",
"Headset quebrado"
],
"29": [
"Envelope envelope pardo (kraft)",
"Envelope branco",
"Envelope ofício",
"Envelope aberto",
"Envelope amassado"
],
"30": [
"Saco de papel limpo saco kraft de pão ou lanche",
"Saco de papel limpo sacola de papel com alça",
"Saco de papel limpo dobrado",
"Saco de papel limpo amassado"
],
"31": [
"Divisória de papelão divisória colmeia de caixa",
"Divisória de papelão folhas de papelão separadoras",
"Divisória de papelão chapas em pilha"
],
"32": [
"Sacola plástica sacola de mercado (branca",
"Sacola plástica colorida)",
"Sacola plástica saco plástico transparente",
"Sacola plástica embolada",
"Sacola plástica rasgada"
],
"33": [
"Pote e tampa de plástico pote de marmita fit transparente",
"Pote e tampa de plástico pote de sorvete",
"Pote e tampa de plástico pote de margarina",
"Pote e tampa de plástico tampa solta",
"Pote e tampa de plástico pote redondo/retangular"
],
"34": [
"Garrafa PET garrafa de água",
"Garrafa PET refrigerante (transparente",
"Garrafa PET verde)",
"Garrafa PET amassada",
"Garrafa PET sem rótulo"
],
"35": [
"Garrafa de polietileno (leite e suco) garrafinha de iogurte",
"Garrafa de polietileno (leite e suco) leite fermentado",
"Garrafa de polietileno (leite e suco) suco",
"Garrafa de polietileno (leite e suco) frasco branco opaco",
"Garrafa de polietileno (leite e suco) frasco de shampoo/detergente"
],
"36": [
"Pote de vidro pote de conserva",
"Pote de vidro palmito",
"Pote de vidro geleia",
"Pote de vidro azeitona",
"Pote de vidro com e sem tampa"
],
"37": [
"Garrafa de vidro garrafa de cerveja (âmbar",
"Garrafa de vidro verde)",
"Garrafa de vidro vinho",
"Garrafa de vidro long neck",
"Garrafa de vidro azeite"
],
"38": [
"Cacos de vidro cacos de copo",
"Cacos de vidro garrafa ou janela",
"Cacos de vidro no chão",
"Cacos de vidro em pá",
"Cacos de vidro embrulhados"
],
"39": [
"Frasco de laboratório limpo frasco âmbar",
"Frasco de laboratório limpo béquer",
"Frasco de laboratório limpo frasco reagente",
"Frasco de laboratório limpo tubo de ensaio",
"Frasco de laboratório limpo vidraria vazia"
],
"40": [
"Lata de bebida latinha de refrigerante",
"Lata de bebida cerveja",
"Lata de bebida energético",
"Lata de bebida amassada",
"Lata de bebida aberta"
],
"41": [
"Peça metálica de manutenção engrenagem",
"Peça metálica de manutenção rolamento",
"Peça metálica de manutenção eixo",
"Peça metálica de manutenção chapa",
"Peça metálica de manutenção cantoneira"
],
"42": [
"Parafuso, porca e arruela parafusos soltos",
"Parafuso, porca e arruela porcas",
"Parafuso, porca e arruela arruelas",
"Parafuso, porca e arruela punhado na mão",
"Parafuso, porca e arruela em caixa"
],
"43": [
"Ferramenta quebrada chave de boca",
"Ferramenta quebrada alicate",
"Ferramenta quebrada chave de fenda",
"Ferramenta quebrada martelo",
"Ferramenta quebrada ferramenta enferrujada ou quebrada"
],
"44": [
"Arame rolo de arame",
"Arame arame retorcido",
"Arame pedaços",
"Arame arame de fardo/amarração"
],
"45": [
"Copo de papel copo de papel branco",
"Copo de papel kraft",
"Copo de papel estampado",
"Copo de papel de café",
"Copo de papel com tampa plástica"
],
"46": [
"Avental descartável (TNT) avental TNT branco",
"Avental descartável (TNT) azul",
"Avental descartável (TNT) amassado",
"Avental descartável (TNT) usado",
"Avental descartável (TNT) dobrado"
],
"47": [
"Macacão descartável macacão branco tipo Tyvek",
"Macacão descartável amassado",
"Macacão descartável dobrado",
"Macacão descartável vestido"
],
"48": [
"Guardanapo guardanapo amassado com e sem sujeira",
"Guardanapo de papel branco",
"Guardanapo em pilha",
"Guardanapo em suporte"
],
"49": [
"Cápsula de café usada cápsula de alumínio (várias cores)",
"Cápsula de café usada cápsula de plástico (tipo Dolce Gusto)",
"Cápsula de café usada usada",
"Cápsula de café usada com borra",
"Cápsula de café usada amassada"
],
"50": [
"Palete quebrado palete de madeira quebrado",
"Palete quebrado tábuas soltas",
"Palete quebrado palete inteiro velho"
],
"51": [
"Caixote caixote de feira",
"Caixote caixa de madeira",
"Caixote quebrado",
"Caixote empilhado"
],
"52": [
"Filtro de óleo filtro de óleo automotivo/industrial usado",
"Filtro de óleo sujo",
"Filtro de óleo cores variadas"
],
"53": [
"Lata de tinta lata de tinta 18 L e 3",
"Lata de tinta 6 L",
"Lata de tinta galão de tinta",
"Lata de tinta com tinta escorrida",
"Lata de tinta aberta"
],
"54": [
"Pincel com tinta pincel e trincha sujos de tinta",
"Pincel com tinta rolo de pintura sujo"
],
"55": [
"Filtro de papel com borra filtro de papel nº 102/103 com borra",
"Filtro de papel com borra filtro grande de máquina industrial",
"Filtro de papel com borra molhado",
"Filtro de papel com borra dobrado"
],
"56": [
"Saquinho de chá saquinho usado com e sem etiqueta",
"Saquinho de chá molhado",
"Saquinho de chá em pires",
"Saquinho de chá vários juntos"
],
"57": [
"Big bag big bag branco",
"Big bag bege",
"Big bag dobrado",
"Big bag vazio",
"Big bag com alças"
],
"58": [
"Marmita de alumínio marmitex de alumínio com e sem tampa de papel",
"Marmita de alumínio com divisórias",
"Marmita de alumínio amassada",
"Marmita de alumínio com resto de comida"
],
"59": [
"Marmita de isopor marmitex de isopor com tampa articulada",
"Marmita de isopor aberta",
"Marmita de isopor com resto de comida",
"Marmita de isopor empilhada"
],
"60": [
"Cascas de fruta casca de banana",
"Cascas de fruta laranja",
"Cascas de fruta mexerica",
"Cascas de fruta abacaxi",
"Cascas de fruta melancia"
],
"61": [
"Podas e folhas folhas secas",
"Podas e folhas galhos",
"Podas e folhas grama cortada",
"Podas e folhas poda de arbusto"
],
"62": [
"Curativo usado gaze",
"Curativo usado curativo adesivo (band-aid)",
"Curativo usado algodão",
"Curativo usado esparadrapo",
"Curativo usado usados"
],
"63": [
"Luva de procedimento luva de látex",
"Luva de procedimento nitrílica azul ou roxa",
"Luva de procedimento vinil",
"Luva de procedimento usadas",
"Luva de procedimento viradas do avesso"
],
"64": [
"Papel higiênico papel higiênico usado",
"Papel higiênico rolo",
"Papel higiênico folhas soltas",
"Papel higiênico lixeira de banheiro"
],
"65": [
"Pilha pilhas AA",
"Pilha AAA",
"Pilha C",
"Pilha D",
"Pilha 9V"
],
"66": [
"Bateria de lítio (celular e ferramenta) bateria de celular",
"Bateria de lítio (celular e ferramenta) de notebook",
"Bateria de lítio (celular e ferramenta) de parafusadeira",
"Bateria de lítio (celular e ferramenta) power bank",
"Bateria de lítio (celular e ferramenta) 18650"
],
"67": [
"Monitor monitor LCD",
"Monitor tela quebrada",
"Monitor de lado",
"Monitor de costas",
"Monitor monitor antigo de tubo"
],
"68": [
"Cabo e carregador carregador de celular",
"Cabo e carregador cabo USB",
"Cabo e carregador cabo de força",
"Cabo e carregador fonte de notebook",
"Cabo e carregador embolados"
],
"69": [
"Calculadora calculadora de mesa",
"Calculadora científica",
"Calculadora de bolso",
"Calculadora quebrada"
],
"70": [
"Extensão elétrica extensão/régua de tomadas",
"Extensão elétrica filtro de linha",
"Extensão elétrica cabo enrolado",
"Extensão elétrica tomada"
],
"71": [
"Placa eletrônica placa verde de circuito",
"Placa eletrônica placa de controlador",
"Placa eletrônica placa-mãe",
"Placa eletrônica módulo eletrônico"
],
"72": [
"Lâmpada fluorescente tubular tubular T5",
"Lâmpada fluorescente tubular T8",
"Lâmpada fluorescente tubular T10 (60 e 120 cm)",
"Lâmpada fluorescente tubular circular",
"Lâmpada fluorescente tubular inteira"
],
"73": [
"Lâmpada fluorescente compacta compacta espiral",
"Lâmpada fluorescente compacta em U (2U",
"Lâmpada fluorescente compacta 3U)",
"Lâmpada fluorescente compacta com base de rosca E27"
],
"74": [
"Lâmpada de LED LED bulbo",
"Lâmpada de LED tubular LED",
"Lâmpada de LED spot",
"Lâmpada de LED dicroica",
"Lâmpada de LED filamento"
],
"75": [
"Lâmpada de emergência luminária de emergência de LED (branca",
"Lâmpada de emergência retangular)",
"Lâmpada de emergência com e sem bateria",
"Lâmpada de emergência de sobrepor"
],
"76": [
"Lata de aerossol (spray em geral) tinta spray",
"Lata de aerossol (spray em geral) desengripante",
"Lata de aerossol (spray em geral) lubrificante",
"Lata de aerossol (spray em geral) inseticida",
"Lata de aerossol (spray em geral) ar comprimido"
]
}
# Cenas do dia a dia (menos foto de catalogo)
MAOS = ["{n} segurando na mão", "mão segurando {n}", "pessoa segurando {n}", "{n} sobre a bancada"]
CENAS = ["{n} jogado no lixo", "{n} usado em cima da mesa", "{n} descartado na lixeira"]

EXT = ('.jpg', '.jpeg', '.png', '.webp', '.jfif')


def seguro(s):
    return re.sub(r'[\\/:*?"<>|]', '-', s).strip()


def achar_pasta(raiz, num, nome, prio):
    """Usa a pasta que ja comeca com o numero (ex.: '14 - ...'); senao cria."""
    raiz.mkdir(parents=True, exist_ok=True)
    pref = f'{num:02d} - '
    for d in sorted(raiz.iterdir()):
        if d.is_dir() and d.name.startswith(pref):
            return d
    d = raiz / (f'{num:02d} - {seguro(nome)}' + (' (PRIORIDADE)' if prio else ''))
    d.mkdir(parents=True, exist_ok=True)
    return d


def imagens(pasta):
    return [f for f in pasta.rglob('*') if f.is_file() and f.suffix.lower() in EXT]


def abrir_rgb(f):
    with Image.open(f) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info):
            im = im.convert('RGBA')
            fundo = Image.new('RGB', im.size, 'white')
            fundo.paste(im, mask=im.split()[3])
            return fundo
        return im.convert('RGB')


def dhash(im):
    """Impressao digital simples da imagem, para achar copias e quase-copias."""
    p = list(im.convert('L').resize((9, 8), Image.LANCZOS).getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | int(p[r * 9 + c] > p[r * 9 + c + 1])
    return bits


def parecidas(a, b):
    return bin(a ^ b).count('1') <= 5


def hashes_existentes(pasta):
    hs = []
    for f in imagens(pasta):
        try:
            hs.append(dhash(abrir_rgb(f)))
        except Exception:
            pass
    return hs


def processar(origem, destino, hashes, limite):
    """Confere cada arquivo baixado (abre, tamanho minimo, sem copias) e salva ate 'limite' em 'destino'."""
    n = 0
    for f in sorted(x for x in origem.rglob('*') if x.is_file()):
        if n >= limite:
            break
        try:
            im = abrir_rgb(f)
            if min(im.size) < 160:
                continue
            im.thumbnail((900, 900))
            h = dhash(im)
            if any(parecidas(h, x) for x in hashes):
                continue
            hashes.append(h)
            im.save(destino / f'web_{h:016x}.jpg', 'JPEG', quality=88)
            n += 1
        except Exception:
            continue
    return n


GOOGLE = True


def baixar(termo, tmp, n):
    from icrawler.builtin import BingImageCrawler
    c = BingImageCrawler(storage={'root_dir': str(tmp)}, feeder_threads=1, parser_threads=1,
                         downloader_threads=4, log_level=logging.CRITICAL)
    c.crawl(keyword=termo, max_num=n, min_size=(200, 200))
    if GOOGLE:  # segunda fonte; se o Google mudar o formato, segue so com o Bing
        try:
            from icrawler.builtin import GoogleImageCrawler
            g = GoogleImageCrawler(storage={'root_dir': str(tmp / 'google')}, feeder_threads=1, parser_threads=1,
                                   downloader_threads=4, log_level=logging.CRITICAL)
            g.crawl(keyword=termo, max_num=n, min_size=(200, 200))
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser(description='Baixa imagens para o treino do identificador de residuos.')
    ap.add_argument('--pasta', default=str(Path(__file__).resolve().parent / 'Guia Descarte - fotos para treino'))
    ap.add_argument('--max', type=int, default=80)
    ap.add_argument('--so-prioridade', action='store_true')
    ap.add_argument('--maos', action='store_true', help='busca so fotos com o residuo na mao ou em bancada')
    ap.add_argument('--sem-google', action='store_true', help='usa so o Bing')
    ap.add_argument('--so', type=int, nargs='+')
    a = ap.parse_args()
    global GOOGLE
    GOOGLE = not a.sem_google
    raiz = Path(a.pasta)
    sel = [r for r in RESIDUOS if (not a.so_prioridade or r[2]) and (not a.so or r[0] in a.so)]
    print(f'{len(sel)} pastas em: {raiz}')
    total, zeros, baixou_algo = 0, 0, False
    for i, (num, nome, prio, termos) in enumerate(sel, 1):
        termos = list(termos) + EXTRA.get(num, []) + [c.format(n=nome.lower()) for c in CENAS]
        if a.maos:
            termos = [m.format(n=nome.lower()) for m in MAOS]
        pasta = achar_pasta(raiz, num, nome, prio)
        hs = hashes_existentes(pasta)
        falta = a.max - len(hs)
        if falta <= 0:
            print(f'[{i}/{len(sel)}] {nome}: ja tem {len(hs)}, pulando')
            continue
        por_termo = max(10, -(-falta // len(termos)) + 8)
        novas = 0
        for t in termos:
            if novas >= falta:
                break
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    baixar(t, Path(tmp), por_termo)
                except Exception as e:
                    print(f'   falha em "{t}": {type(e).__name__}')
                novas += processar(Path(tmp), pasta, hs, falta - novas)
            time.sleep(1.5)
        total += novas
        baixou_algo = baixou_algo or novas > 0
        zeros = 0 if novas else zeros + 1
        print(f'[{i}/{len(sel)}] {nome}: +{novas} (total na pasta: {len(hs)})', flush=True)
        if zeros >= 3 and not baixou_algo:
            print('\nNenhuma imagem baixada nas 3 primeiras pastas. Provavel bloqueio de rede/proxy da empresa '
                  'ou mudanca no buscador. Parei para nao perder tempo.')
            return 1
    print(f'\nPronto: {total} imagens novas.')
    poucas = [(n, nome) for n, nome, _, _ in sel if len(imagens(achar_pasta(raiz, n, nome, False))) < 10]
    if poucas:
        print('Pastas com menos de 10 imagens (vale fotografar ou buscar a mao):')
        for n, nome in poucas:
            print(f'  {n:02d} - {nome}')
    print('\nProximo passo: confira rapido as pastas (apague o que nao for o residuo), compacte a pasta '
          'inteira em .zip e envie no chat.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
