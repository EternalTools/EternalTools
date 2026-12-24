"""
EternalTools_arte.py - as animacoes de cada canal (desenhadas com QPainter, sem imagens prontas).

Cada ferramenta tem a sua "cena", no mesmo estilo dos icones da familia (fundo escuro, verde,
laranja, azul, amarelo e a linha vermelha do cursor de reproducao):

    dub      duas ondas (o original e a dublagem) que se encaixam: "0 ms"
    cut      um pedaco do filme sendo marcado pelos colchetes amarelos
    fanedit  uma cena nova caindo no meio da pelicula, na linha do tempo
    remux    o disco girando e as faixas (video, audio, legenda) saindo dele
    clipes   miniaturas dos clipes (as que a propria pagina de clipes ja gerou)
    ambario  a TV do logotipo do Ambario passando as capas do acervo, com chuvisco e o OSD verde
    acervo   o disco girando e a lista do tracker (LP, CD, VHS, BD) sendo marcada, item por item
    generica o icone da ferramenta, para as que ainda nao tem cena propria

Todas recebem o retangulo onde desenhar e o tempo em segundos; funcionam do tamanho do
quadradinho do menu ate a tela do canal.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

VERDE = QColor(76, 199, 106)
VERDE_CLARO = QColor(112, 230, 140)
LARANJA = QColor(242, 160, 51)
AZUL = QColor(61, 139, 217)
AZUL_PECA = QColor(67, 119, 166)
VERMELHO = QColor(229, 65, 63)
AMARELO = QColor(245, 196, 49)
PRATA = QColor(176, 182, 194)
ESCURO = QColor(21, 21, 23)

FONTES = ["Segoe UI", "Noto Sans", "DejaVu Sans", "Arial"]


def fonte(px: float, peso=QFont.Weight.Normal, italico=False) -> QFont:
    f = QFont()
    f.setFamilies(FONTES)
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(peso)
    f.setItalic(italico)
    return f


def suave(x: float) -> float:
    """Ease in-out (smoothstep) com x limitado a 0..1."""
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def saida(x: float) -> float:
    """Ease out cubico."""
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def com_alfa(cor: QColor, a: float) -> QColor:
    c = QColor(cor)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _ruido(i: int, semente: float) -> float:
    v = math.sin(i * 12.9898 + semente * 78.233) * 43758.5453
    return v - math.floor(v)


def _alturas(n: int, semente: float) -> list:
    """Alturas de barras com cara de fala/musica (0..1), sempre as mesmas."""
    out = []
    for i in range(n):
        envelope = 0.55 + 0.45 * math.sin(i * 0.55 + semente)
        out.append(0.22 + 0.78 * envelope * (0.45 + 0.55 * _ruido(i, semente)))
    return out


ONDA_DUB = _alturas(24, 1.7)
ONDA_CUT = _alturas(30, 4.2)


def caixa_central(r: QRectF, proporcao: float = 1.72) -> QRectF:
    """Area do desenho principal, na proporcao do quadradinho, centrada em r."""
    w = min(r.width(), r.height() * proporcao)
    h = w / proporcao
    if h > r.height():
        h = r.height()
        w = h * proporcao
    return QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)


def fundo(p: QPainter, r: QRectF, cor: QColor, t: float):
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0.0, QColor(44, 44, 49))
    g.setColorAt(1.0, QColor(24, 24, 27))
    p.fillRect(r, g)
    # um brilho bem fraco da cor da ferramenta, que passeia devagar
    cx = r.left() + r.width() * (0.5 + 0.3 * math.sin(t * 0.35))
    rad = QRadialGradient(QPointF(cx, r.top() + r.height() * 0.15), max(r.width(), r.height()) * 0.7)
    rad.setColorAt(0.0, com_alfa(cor, 0.16))
    rad.setColorAt(1.0, com_alfa(cor, 0.0))
    p.fillRect(r, rad)


def cursor_vermelho(p: QPainter, x: float, topo: float, base: float, esc: float):
    """A linha vermelha dos icones da familia, com a 'alca' arredondada em cima."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(VERMELHO)
    largura = max(1.5, 4.2 * esc)
    p.drawRoundedRect(QRectF(x - largura / 2, topo, largura, base - topo), largura / 2, largura / 2)
    p.drawRoundedRect(QRectF(x - 6.5 * esc, topo - 2 * esc, 13 * esc, 7 * esc), 3.5 * esc, 3.5 * esc)


def _barra(p: QPainter, cx: float, cy: float, largura: float, altura: float, cor: QColor):
    p.setBrush(cor)
    p.drawRoundedRect(QRectF(cx - largura / 2, cy - altura / 2, largura, altura), largura / 2, largura / 2)


def _pilula(p: QPainter, r: QRectF, cor: QColor):
    p.setBrush(cor)
    p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


# ----------------------------------------------------------------------------------------------
# Cenas
# ----------------------------------------------------------------------------------------------

def arte_dub(p: QPainter, c: QRectF, t: float):
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    fase = (t % 4.2) / 4.2
    if fase < 0.45:
        desloc = 0.2 * w * (1 - saida(fase / 0.45))
        alfa = 1.0
    elif fase < 0.86:
        desloc, alfa = 0.0, 1.0
    else:
        k = suave((fase - 0.86) / 0.14)
        desloc, alfa = 0.2 * w * k, 1 - k
    n = len(ONDA_DUB)
    x0, x1 = c.left() + 0.09 * w, c.right() - 0.09 * w
    passo = (x1 - x0) / (n - 1)
    larg = passo * 0.55
    p.setPen(Qt.PenStyle.NoPen)
    for i, a in enumerate(ONDA_DUB):
        pulso = 0.88 + 0.12 * math.sin(t * 5.0 + i * 0.9)
        x = x0 + i * passo
        _barra(p, x, c.top() + 0.31 * h, larg, a * 0.36 * h * pulso, VERDE)
    p.save()
    p.setClipRect(c)
    for i, a in enumerate(ONDA_DUB):
        pulso = 0.88 + 0.12 * math.sin(t * 5.0 + i * 0.9)
        x = x0 + i * passo + desloc
        _barra(p, x, c.top() + 0.70 * h, larg, a * 0.36 * h * pulso, com_alfa(LARANJA, alfa))
    p.restore()
    xc = x0 + (x1 - x0) * ((t * 0.23) % 1.0)
    cursor_vermelho(p, xc, c.top() + 0.06 * h, c.bottom() - 0.05 * h, esc)
    # "0 ms" quando as duas ondas se encaixam
    if 0.47 < fase < 0.86:
        a = min(suave((fase - 0.47) / 0.08), 1 - suave((fase - 0.80) / 0.06))
        r = QRectF(c.right() - 0.30 * w, c.top() + 0.47 * h, 0.22 * w, 0.13 * h)
        _pilula(p, r, com_alfa(QColor(20, 70, 36), 0.92 * a))
        p.setPen(com_alfa(VERDE_CLARO, a))
        p.setFont(fonte(0.085 * h, QFont.Weight.Bold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "0 ms")


def _perfuracoes(p: QPainter, faixa: QRectF, desloc: float, esc: float):
    p.setBrush(QColor(15, 15, 17))
    p.drawRect(faixa)
    lado = faixa.height() * 0.5
    passo = lado * 2.1
    x = faixa.left() - (desloc % passo)
    p.setBrush(QColor(64, 64, 70))
    while x < faixa.right():
        p.drawRoundedRect(QRectF(x, faixa.center().y() - lado / 2, lado, lado), 1.5 * esc, 1.5 * esc)
        x += passo


def arte_cut(p: QPainter, c: QRectF, t: float):
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    p.setPen(Qt.PenStyle.NoPen)
    p.save()
    p.setClipRect(c)
    _perfuracoes(p, QRectF(c.left() - 2, c.top() + 0.08 * h, w + 4, 0.1 * h), t * 18 * esc, esc)
    _perfuracoes(p, QRectF(c.left() - 2, c.bottom() - 0.18 * h, w + 4, 0.1 * h), t * 18 * esc, esc)
    p.restore()
    fase = (t % 4.0) / 4.0
    fecha = saida(fase / 0.4)
    some = suave((fase - 0.9) / 0.1)
    esq = c.left() + w * (0.08 + 0.27 * fecha)
    dir_ = c.right() - w * (0.08 + 0.27 * fecha)
    topo, base = c.top() + 0.22 * h, c.bottom() - 0.22 * h
    # trecho escolhido
    brilho = suave((fase - 0.42) / 0.12) * (1 - some)
    p.setBrush(com_alfa(QColor(14, 66, 120), 0.35 + 0.5 * brilho))
    p.drawRect(QRectF(esq, topo, dir_ - esq, base - topo))
    n = len(ONDA_CUT)
    x0, x1 = c.left() + 0.06 * w, c.right() - 0.06 * w
    passo = (x1 - x0) / (n - 1)
    for i, a in enumerate(ONDA_CUT):
        x = x0 + i * passo
        dentro = esq <= x <= dir_
        cor = VERDE_CLARO if dentro and brilho > 0.3 else com_alfa(VERDE, 0.65 if not dentro else 0.9)
        pulso = 0.9 + 0.1 * math.sin(t * 4 + i)
        _barra(p, x, c.center().y(), passo * 0.5, a * 0.5 * h * pulso, cor)
    # colchetes
    grossura = max(2.0, 0.022 * h)
    braco = 0.045 * w
    p.setBrush(com_alfa(AMARELO, 1 - some))
    for x, lado in ((esq, 1), (dir_, -1)):
        p.drawRect(QRectF(x - (grossura if lado < 0 else 0), topo, grossura, base - topo))
        bx = x if lado > 0 else x - braco
        p.drawRect(QRectF(bx, topo, braco, grossura))
        p.drawRect(QRectF(bx, base - grossura, braco, grossura))


def arte_fanedit(p: QPainter, c: QRectF, t: float):
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    fase = (t % 4.4) / 4.4
    p.setPen(Qt.PenStyle.NoPen)
    # pelicula com tres quadros
    pel = QRectF(c.left() + 0.06 * w, c.top() + 0.1 * h, 0.88 * w, 0.42 * h)
    p.setBrush(QColor(14, 14, 16))
    p.drawRoundedRect(pel, 6 * esc, 6 * esc)
    furo = 0.05 * h
    p.setBrush(QColor(60, 60, 66))
    k = 0
    x = pel.left() + 0.03 * w
    while x < pel.right() - furo:
        for y in (pel.top() + 0.02 * h, pel.bottom() - 0.02 * h - furo * 0.6):
            p.drawRoundedRect(QRectF(x, y, furo, furo * 0.6), 1.5 * esc, 1.5 * esc)
        x += furo * 1.9
        k += 1
    larg_q = 0.255 * w
    alt_q = 0.27 * h
    y_q = pel.center().y() - alt_q / 2
    xs = [pel.left() + 0.025 * w, pel.center().x() - larg_q / 2, pel.right() - 0.025 * w - larg_q]
    for i in (0, 2):
        p.setBrush(AZUL_PECA)
        p.drawRoundedRect(QRectF(xs[i], y_q, larg_q, alt_q), 4 * esc, 4 * esc)
    # a cena nova caindo no lugar
    if fase < 0.35:
        k = saida(fase / 0.35)
        y = (c.top() - alt_q * 1.4) + (y_q - (c.top() - alt_q * 1.4)) * k
        quique = math.sin(k * math.pi) * 0.0
        alfa = 1.0
    elif fase < 0.88:
        y, alfa, quique = y_q, 1.0, 0.0
    else:
        y, alfa, quique = y_q, 1 - suave((fase - 0.88) / 0.12), 0.0
    p.save()
    p.setClipRect(c)
    cena = QRectF(xs[1], y + quique, larg_q, alt_q)
    p.setBrush(com_alfa(LARANJA, alfa))
    p.drawRoundedRect(cena, 4 * esc, 4 * esc)
    p.setBrush(com_alfa(QColor(255, 255, 255), alfa))
    braco = alt_q * 0.42
    gross = alt_q * 0.14
    cc = cena.center()
    p.drawRoundedRect(QRectF(cc.x() - braco / 2, cc.y() - gross / 2, braco, gross), gross / 2, gross / 2)
    p.drawRoundedRect(QRectF(cc.x() - gross / 2, cc.y() - braco / 2, gross, braco), gross / 2, gross / 2)
    p.restore()
    # linha do tempo
    cresce = suave((fase - 0.3) / 0.2) * (1 - suave((fase - 0.88) / 0.12))
    for linha, (cor_a, cor_b) in enumerate(((VERDE, LARANJA), (AZUL, QColor(205, 124, 40)))):
        y = c.top() + (0.63 + 0.16 * linha) * h
        alt = 0.085 * h
        meio = 0.25 * w * cresce
        total = 0.88 * w
        lado = (total - meio - (0.04 * w if meio > 1 else 0.02 * w)) / 2
        x = c.left() + 0.06 * w
        _pilula(p, QRectF(x, y, lado, alt), cor_a)
        if meio > 1:
            _pilula(p, QRectF(x + lado + 0.02 * w, y, meio, alt), cor_b)
            _pilula(p, QRectF(x + lado + meio + 0.04 * w, y, lado, alt), cor_a)
        else:
            _pilula(p, QRectF(x + lado + 0.02 * w, y, lado, alt), cor_a)
    xc = c.left() + 0.08 * w + 0.84 * w * ((t * 0.2) % 1.0)
    cursor_vermelho(p, xc, c.top() + 0.06 * h, c.bottom() - 0.03 * h, esc)


def arte_remux(p: QPainter, c: QRectF, t: float):
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    fase = (t % 3.8) / 3.8
    centro = QPointF(c.left() + 0.27 * w, c.center().y())
    raio = 0.38 * h
    p.setPen(Qt.PenStyle.NoPen)
    # disco
    g = QRadialGradient(centro, raio)
    g.setColorAt(0.0, QColor(150, 156, 168))
    g.setColorAt(0.75, PRATA)
    g.setColorAt(1.0, QColor(132, 138, 150))
    p.setBrush(g)
    p.setPen(QPen(QColor(220, 224, 232), max(1.0, 2.2 * esc)))
    p.drawEllipse(centro, raio, raio)
    p.setPen(Qt.PenStyle.NoPen)
    ang = (t * 120.0) % 360.0
    for i, (cor, r) in enumerate(((QColor(78, 92, 140), 0.82), (QColor(112, 80, 120), 0.72), (QColor(60, 110, 130), 0.62))):
        caneta = QPen(com_alfa(cor, 0.85), max(1.0, 3.2 * esc))
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(caneta)
        rr = raio * r
        p.drawArc(QRectF(centro.x() - rr, centro.y() - rr, 2 * rr, 2 * rr),
                  int((ang + i * 25) * 16), int(85 * 16))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(60, 62, 68))
    p.drawEllipse(centro, raio * 0.3, raio * 0.3)
    p.setBrush(QColor(28, 28, 31))
    p.drawEllipse(centro, raio * 0.15, raio * 0.15)
    # linha vermelha e as faixas saindo
    x_linha = c.left() + 0.56 * w
    cursor_vermelho(p, x_linha, c.top() + 0.15 * h, c.bottom() - 0.12 * h, esc)
    some = suave((fase - 0.9) / 0.1)
    faixas = ((VERDE, 0.32, 0.12, 0.0), (LARANJA, 0.5, 0.12, 0.18), (AZUL, 0.66, 0.08, 0.36))
    for cor, yrel, altrel, atraso in faixas:
        k = saida((fase - atraso) / 0.25)
        if k <= 0:
            continue
        larg = 0.33 * w * k
        r = QRectF(x_linha + 0.04 * w, c.top() + yrel * h - altrel * h / 2, larg, altrel * h)
        _pilula(p, r, com_alfa(cor, 1 - some))
        if k < 1:  # pontinhos saindo do disco
            for j in range(3):
                pos = ((t * 1.6 + j / 3.0) % 1.0)
                x = centro.x() + raio * 0.6 + (x_linha - centro.x() - raio * 0.6) * pos
                p.setBrush(com_alfa(cor, 0.8 * (1 - pos)))
                p.drawEllipse(QPointF(x, c.top() + yrel * h), 2.2 * esc, 2.2 * esc)
    if 0.62 < fase < 0.9:
        a = min(suave((fase - 0.62) / 0.06), 1 - suave((fase - 0.84) / 0.06))
        p.setPen(com_alfa(QColor(230, 230, 235), a))
        p.setFont(fonte(0.09 * h, QFont.Weight.Bold))
        p.drawText(QRectF(x_linha + 0.04 * w, c.top() + 0.74 * h, 0.33 * w, 0.14 * h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "MKV ✓")


def arte_clipes(p: QPainter, c: QRectF, t: float, imagens=None):
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    cols, linhas = 3, 2
    margem = 0.05 * w
    gap = 0.025 * w
    larg = (w - 2 * margem - (cols - 1) * gap) / cols
    alt = min((h - 2 * 0.1 * h - (linhas - 1) * gap) / linhas, larg * 0.62)
    topo = c.center().y() - (linhas * alt + (linhas - 1) * gap) / 2
    sel = int(t / 1.3) % (cols * linhas)
    imagens = [im for im in (imagens or []) if im is not None and not im.isNull()]
    cores = (AZUL_PECA, QColor(70, 120, 80), QColor(150, 98, 40), QColor(98, 80, 140), QColor(52, 110, 130), QColor(140, 60, 60))
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(cols * linhas):
        col, lin = i % cols, i // cols
        r = QRectF(c.left() + margem + col * (larg + gap), topo + lin * (alt + gap), larg, alt)
        caminho = QPainterPath()
        caminho.addRoundedRect(r, 4 * esc, 4 * esc)
        p.save()
        p.setClipPath(caminho)
        if imagens:
            troca = 2.6
            k = (t + i * 0.37) / troca
            atual = int(k) + i
            mistura = suave((k % 1.0 - 0.8) / 0.2)
            for idx, opac in ((atual, 1 - mistura), (atual + 1, mistura)):
                if opac <= 0:
                    continue
                im = imagens[idx % len(imagens)]
                alvo = im.size().scaled(int(r.width()) + 1, int(r.height()) + 1, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
                dest = QRectF(r.center().x() - alvo.width() / 2, r.center().y() - alvo.height() / 2, alvo.width(), alvo.height())
                p.setOpacity(opac)
                p.drawPixmap(dest, im, QRectF(im.rect()))
            p.setOpacity(1.0)
        else:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            base = cores[i % len(cores)]
            g.setColorAt(0, base.lighter(125))
            g.setColorAt(1, base.darker(160))
            p.fillRect(r, g)
            tri = QPainterPath()
            m = r.center()
            s = r.height() * 0.18
            tri.moveTo(m.x() - s * 0.7, m.y() - s)
            tri.lineTo(m.x() + s, m.y())
            tri.lineTo(m.x() - s * 0.7, m.y() + s)
            tri.closeSubpath()
            p.fillPath(tri, QColor(255, 255, 255, 170))
        p.restore()
        if i == sel:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(VERMELHO, max(1.5, 3 * esc)))
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), 4 * esc, 4 * esc)
            p.setPen(Qt.PenStyle.NoPen)
            # barrinha de "trecho marcado" embaixo da miniatura
            k = (t % 1.3) / 1.3
            p.setBrush(AMARELO)
            p.drawRoundedRect(QRectF(r.left() + 0.1 * larg, r.bottom() - 0.12 * alt, 0.8 * larg * saida(k), 0.06 * alt), 2, 2)


def arte_ambario(p: QPainter, c: QRectF, t: float, imagens=None):
    """A TV do logotipo do Ambário (prata, tela azul) passando as capas do acervo, como o player de TV antiga."""
    esc = c.height() / 150.0
    h = c.height()
    th = 0.80 * h
    tw = th * 1.34
    cx, cy = c.center().x(), c.center().y() + 0.07 * h
    corpo = QRectF(cx - tw / 2, cy - th / 2, tw, th)
    # antenas
    caneta = QPen(QColor(107, 124, 147), max(1.5, 3.4 * esc))
    caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(caneta)
    p.drawLine(QPointF(corpo.left() + 0.38 * tw, corpo.top() + 1), QPointF(corpo.left() + 0.25 * tw, corpo.top() - 0.15 * th))
    p.drawLine(QPointF(corpo.left() + 0.62 * tw, corpo.top() + 1), QPointF(corpo.left() + 0.75 * tw, corpo.top() - 0.15 * th))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(107, 124, 147))
    for x in (0.25, 0.75):
        p.drawEllipse(QPointF(corpo.left() + x * tw, corpo.top() - 0.15 * th), 2.4 * esc, 2.4 * esc)
    # corpo prateado (o mesmo degradê do logotipo)
    g = QLinearGradient(corpo.topLeft(), corpo.bottomLeft())
    g.setColorAt(0.0, QColor(244, 248, 253))
    g.setColorAt(0.5, QColor(201, 214, 230))
    g.setColorAt(0.501, QColor(179, 196, 217))
    g.setColorAt(1.0, QColor(223, 232, 243))
    p.setPen(QPen(QColor(123, 142, 168), max(1.0, 2.0 * esc)))
    p.setBrush(g)
    p.drawRoundedRect(corpo, 0.15 * th, 0.15 * th)
    # tela
    tela = QRectF(corpo.left() + 0.075 * tw, corpo.top() + 0.1 * th, 0.665 * tw, 0.8 * th)
    caminho = QPainterPath()
    caminho.addRoundedRect(tela, 0.11 * th, 0.11 * th)
    p.save()
    p.setClipPath(caminho)
    imagens = [im for im in (imagens or []) if im is not None and not im.isNull()]
    troca = 2.8
    k = t / troca
    idx = int(k)
    fase = k - idx
    if imagens:
        im = imagens[idx % len(imagens)]
        alvo = im.size().scaled(int(tela.width()) + 1, int(tela.height()) + 1, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
        p.drawPixmap(QRectF(tela.center().x() - alvo.width() / 2, tela.center().y() - alvo.height() / 2, alvo.width(), alvo.height()),
                     im, QRectF(im.rect()))
    else:
        gt = QLinearGradient(tela.topLeft(), tela.bottomRight())
        gt.setColorAt(0.0, QColor(127, 208, 255))
        gt.setColorAt(0.55, QColor(31, 127, 224))
        gt.setColorAt(1.0, QColor(11, 63, 143))
        p.fillRect(tela, gt)
    # chuvisco na troca de canal
    if fase < 0.09 or not imagens:
        forca = 1.0 if imagens else 0.25
        passo = max(2.0, 2.2 * esc)
        semente = int(t * 24)
        y = tela.top()
        i = 0
        while y < tela.bottom():
            x = tela.left()
            while x < tela.right():
                v = _ruido(i, semente)
                if v > 0.45:
                    cinza = int(40 + 215 * _ruido(i + 7, semente))
                    p.fillRect(QRectF(x, y, passo, passo), QColor(cinza, cinza, cinza, int(230 * forca)))
                x += passo
                i += 1
            y += passo
    # linhas de varredura, vinheta e o OSD verde
    linha = QColor(0, 0, 0, 55)
    y = tela.top()
    while y < tela.bottom():
        p.fillRect(QRectF(tela.left(), y, tela.width(), max(1.0, 1.1 * esc)), linha)
        y += max(2.5, 3.2 * esc)
    vin = QRadialGradient(tela.center(), max(tela.width(), tela.height()) * 0.72)
    vin.setColorAt(0.6, QColor(0, 0, 0, 0))
    vin.setColorAt(1.0, QColor(0, 0, 0, 150))
    p.fillRect(tela, vin)
    if imagens and 0.09 <= fase < 0.55:
        p.setPen(QColor(110, 255, 120))
        p.setFont(fonte(0.12 * h, QFont.Weight.Bold))
        p.drawText(tela.adjusted(0.05 * tela.width(), 0.04 * tela.height(), 0, 0),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, "CH %02d" % (idx % 99 + 1))
    # reflexo do vidro
    brilho = QPainterPath()
    brilho.moveTo(tela.left(), tela.top() + 0.12 * tela.height())
    brilho.quadTo(tela.center().x(), tela.top() - 0.02 * tela.height(), tela.right(), tela.top() + 0.12 * tela.height())
    brilho.lineTo(tela.right(), tela.top() + 0.3 * tela.height())
    brilho.quadTo(tela.center().x(), tela.top() + 0.18 * tela.height(), tela.left(), tela.top() + 0.36 * tela.height())
    brilho.closeSubpath()
    p.fillPath(brilho, QColor(255, 255, 255, 50))
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(38, 79, 134), max(1.0, 1.6 * esc)))
    p.drawRoundedRect(tela, 0.11 * th, 0.11 * th)
    # botões: o LED vermelho pisca de leve, o outro é cinza; grade do alto-falante
    bx = corpo.left() + 0.87 * tw
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(com_alfa(QColor(224, 72, 72), 0.75 + 0.25 * math.sin(t * 3.0)))
    p.drawEllipse(QPointF(bx, corpo.top() + 0.28 * th), 0.065 * th, 0.065 * th)
    p.setBrush(QColor(143, 163, 189))
    p.drawEllipse(QPointF(bx, corpo.top() + 0.5 * th), 0.065 * th, 0.065 * th)
    p.setBrush(QColor(85, 103, 127))
    for j in range(3):
        p.drawRoundedRect(QRectF(bx - 0.06 * th, corpo.top() + (0.66 + j * 0.07) * th, 0.12 * th, 0.03 * th), 2, 2)


def arte_acervo(p: QPainter, c: QRectF, t: float):
    """O icone do EternalAcervo em movimento: o LP gira e as linhas do tracker vao sendo marcadas."""
    esc = c.height() / 150.0
    w, h = c.width(), c.height()
    ciclo = 5.6
    fase = (t % ciclo) / ciclo
    some = suave((fase - 0.9) / 0.1)
    # disco de vinil com o rotulo vermelho do Acervo
    centro = QPointF(c.left() + 0.25 * w, c.center().y())
    raio = 0.37 * h
    p.setPen(QPen(QColor(205, 209, 217), max(1.0, 2.2 * esc)))
    p.setBrush(QColor(18, 18, 20))
    p.drawEllipse(centro, raio, raio)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(44, 44, 48), max(0.8, 0.9 * esc)))
    rr = raio * 0.45
    while rr < raio - 2.5 * esc:
        p.drawEllipse(centro, rr, rr)
        rr += max(2.0, 3.2 * esc)
    ang = (t * 70.0) % 360.0
    for k in (0, 180):           # o reflexo que gira com o disco
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawPie(QRectF(centro.x() - raio * 0.95, centro.y() - raio * 0.95, raio * 1.9, raio * 1.9),
                  int((ang + k) * 16), int(38 * 16))
    p.setBrush(QColor(214, 72, 62))
    p.drawEllipse(centro, raio * 0.36, raio * 0.36)
    p.setBrush(QColor(25, 25, 28))
    p.drawEllipse(centro, raio * 0.06, raio * 0.06)
    # linha vermelha da familia
    x_linha = c.left() + 0.53 * w
    cursor_vermelho(p, x_linha, c.top() + 0.1 * h, c.bottom() - 0.08 * h, esc)
    # as linhas do tracker
    linhas = (("LP", VERDE), ("CD", LARANJA), ("VHS", AZUL), ("BD", AMARELO))
    lado = 0.115 * h
    for i, (rotulo, cor) in enumerate(linhas):
        y = c.top() + (0.2 + i * 0.205) * h
        caixa = QRectF(x_linha + 0.045 * w, y - lado / 2, lado, lado)
        k = saida((fase - (0.1 + 0.17 * i)) / 0.09) * (1 - some)
        # caixinha: contorno da cor, enche quando marca
        p.setPen(QPen(cor, max(1.0, 2.2 * esc)))
        p.setBrush(com_alfa(cor, 0.95 * k))
        p.drawRoundedRect(caixa, 0.22 * lado, 0.22 * lado)
        if k > 0:
            visto = QPainterPath()
            visto.moveTo(caixa.left() + 0.22 * lado, caixa.top() + 0.52 * lado)
            visto.lineTo(caixa.left() + 0.42 * lado, caixa.top() + 0.72 * lado)
            visto.lineTo(caixa.left() + 0.80 * lado, caixa.top() + 0.28 * lado)
            caneta = QPen(com_alfa(QColor(250, 250, 250), k), max(1.2, 2.6 * esc))
            caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
            caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(caneta)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(visto)
        # a pilula com o tipo de midia; acende quando o item e marcado
        p.setPen(Qt.PenStyle.NoPen)
        pil = QRectF(caixa.right() + 0.035 * w, y - 0.04 * h, 0.27 * w, 0.08 * h)
        _pilula(p, pil, com_alfa(cor, 0.45 + 0.5 * k))
        p.setPen(com_alfa(QColor(24, 24, 27), 0.6 + 0.4 * k))
        p.setFont(fonte(0.062 * h, QFont.Weight.Bold))
        p.drawText(pil.adjusted(0.08 * pil.height(), 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "  " + rotulo)


def arte_generica(p: QPainter, c: QRectF, t: float, icone=None, cor=QColor(140, 150, 170)):
    h = c.height()
    pulso = 0.5 + 0.5 * math.sin(t * 1.6)
    rad = QRadialGradient(c.center(), h * (0.45 + 0.05 * pulso))
    rad.setColorAt(0, com_alfa(cor, 0.35 + 0.15 * pulso))
    rad.setColorAt(1, com_alfa(cor, 0.0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(rad)
    p.drawEllipse(c.center(), h * 0.5, h * 0.5)
    lado = h * 0.62
    alvo = QRectF(c.center().x() - lado / 2, c.center().y() - lado / 2, lado, lado)
    if icone is not None and not icone.isNull():
        p.drawPixmap(alvo, icone, QRectF(icone.rect()))
    else:
        p.setPen(QColor(230, 230, 235))
        p.setFont(fonte(h * 0.4, QFont.Weight.Bold))
        p.drawText(alvo, Qt.AlignmentFlag.AlignCenter, "E")


def desenhar_arte(p: QPainter, r: QRectF, tipo: str, t: float, cor=None, imagens=None, icone=None):
    """Desenha a cena de um canal em r (fundo + desenho principal centrado)."""
    cor = cor or QColor(140, 150, 170)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    fundo(p, r, cor, t)
    c = caixa_central(r.adjusted(r.width() * 0.02, r.height() * 0.04, -r.width() * 0.02, -r.height() * 0.04))
    if tipo == "dub":
        arte_dub(p, c, t)
    elif tipo == "cut":
        arte_cut(p, c, t)
    elif tipo == "fanedit":
        arte_fanedit(p, c, t)
    elif tipo == "remux":
        arte_remux(p, c, t)
    elif tipo == "clipes":
        arte_clipes(p, c, t, imagens)
    elif tipo == "ambario":
        arte_ambario(p, c, t, imagens)
    elif tipo == "acervo":
        arte_acervo(p, c, t)
    else:
        arte_generica(p, c, t, icone, cor)
    p.restore()


# ----------------------------------------------------------------------------------------------
# Logo do EternalTools (abertura e icone)
# ----------------------------------------------------------------------------------------------

def desenhar_logo(p: QPainter, r: QRectF, t: float = 0.0, com_fundo: bool = True):
    """
    Quatro 'canais' (verde, laranja, azul, amarelo) num quadrado escuro, com a linha vermelha
    da familia passando no meio. Serve para a abertura e para gerar o icone.
    """
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    lado = min(r.width(), r.height())
    q = QRectF(r.center().x() - lado / 2, r.center().y() - lado / 2, lado, lado)
    raio = lado * 0.22
    if com_fundo:
        g = QLinearGradient(q.topLeft(), q.bottomLeft())
        g.setColorAt(0, QColor(48, 48, 54))
        g.setColorAt(1, QColor(24, 24, 28))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(q, raio, raio)
    m = lado * 0.17
    gap = lado * 0.07
    pl = (lado - 2 * m - gap) / 2
    cores = (VERDE, LARANJA, AZUL, AMARELO)
    for i, cor in enumerate(cores):
        col, lin = i % 2, i // 2
        rr = QRectF(q.left() + m + col * (pl + gap), q.top() + m + lin * (pl + gap), pl, pl)
        respira = 0.5 + 0.5 * math.sin(t * 2.0 + i * 1.3)
        g = QLinearGradient(rr.topLeft(), rr.bottomLeft())
        g.setColorAt(0, cor.lighter(118 + int(8 * respira)))
        g.setColorAt(1, cor.darker(125))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(rr, pl * 0.24, pl * 0.24)
        # brilho de vidro
        brilho = QRectF(rr.left() + pl * 0.08, rr.top() + pl * 0.06, pl * 0.84, pl * 0.36)
        gb = QLinearGradient(brilho.topLeft(), brilho.bottomLeft())
        gb.setColorAt(0, QColor(255, 255, 255, 70))
        gb.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(gb)
        p.drawRoundedRect(brilho, pl * 0.18, pl * 0.18)
    esc = lado / 150.0
    cursor_vermelho(p, q.center().x(), q.top() + lado * 0.1, q.bottom() - lado * 0.1, esc)
    p.restore()
