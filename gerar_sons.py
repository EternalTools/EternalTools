"""
gerar_sons.py - cria os efeitos sonoros e a musica de fundo do EternalTools.

Tudo aqui e sintetizado do zero com numpy (nenhum som de outro jogo ou programa): os efeitos sao
pequenos sinos e "pips" feitos com senoides e FM, e a musica e um loop lounge/bossa original em
Fa maior (piano eletrico, baixo, vibrafone, shaker e aro), 96 BPM, 32 compassos (80 s).

Uso:
    python gerar_sons.py            -> grava tudo na pasta "sons" ao lado deste arquivo
    python gerar_sons.py --pasta X  -> grava em X

A musica sai em WAV e, se o FFmpeg estiver no PATH, tambem em FLAC (sem perda e menor). O loop e
"sem emenda": a cauda do reverb e das notas do fim e somada ao comeco, entao o fim encaixa no
comeco amostra por amostra.

Precisa so de numpy (que as outras ferramentas Eternal ja usam).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

TAXA = 44100
RNG = np.random.default_rng(20261128)


# ----------------------------------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------------------------------

def hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def tempo(segundos: float) -> np.ndarray:
    return np.arange(int(round(segundos * TAXA))) / TAXA


def gravar_wav(caminho: Path, estereo: np.ndarray):
    """estereo: (n, 2) em -1..1 -> WAV 16 bits."""
    x = np.clip(estereo, -1.0, 1.0)
    dados = (x * 32767.0).round().astype("<i2")
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(dados.tobytes())


def para_estereo(mono: np.ndarray, pan: float = 0.0) -> np.ndarray:
    """pan -1 (esquerda) .. 1 (direita), lei de potencia constante."""
    ang = (pan + 1.0) * np.pi / 4.0
    return np.stack([mono * np.cos(ang), mono * np.sin(ang)], axis=1)


def passa_alta_simples(x: np.ndarray) -> np.ndarray:
    return np.diff(x, prepend=x[:1])


def resposta_reverb(rt60: float, semente: int) -> np.ndarray:
    """Resposta ao impulso estereo: ruido com decaimento exponencial, mais escura no fim."""
    rng = np.random.default_rng(semente)
    n = int(rt60 * 1.1 * TAXA)
    t = np.arange(n) / TAXA
    env = np.exp(-6.91 * t / rt60)
    canais = []
    for _ in range(2):
        ruido = rng.standard_normal(n)
        # duas camadas: uma clara no comeco e uma escura que dura mais
        claro = ruido * np.exp(-6.91 * t / (rt60 * 0.35))
        escuro = np.convolve(ruido, np.ones(9) / 9.0, mode="same") * env
        ir = 0.45 * claro + escuro
        ir[: int(0.012 * TAXA)] *= np.linspace(0, 1, int(0.012 * TAXA))  # pre-delay macio
        canais.append(ir)
    ir = np.stack(canais, axis=1)
    return ir / np.sqrt(np.sum(ir ** 2) / 2.0)


def convolver(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Convolucao pela FFT, canal a canal. x: (n,2), ir: (m,2) -> (n+m-1, 2)."""
    n = len(x) + len(ir) - 1
    tam = 1 << (n - 1).bit_length()
    saida = np.zeros((n, 2))
    for c in range(2):
        X = np.fft.rfft(x[:, c], tam)
        H = np.fft.rfft(ir[:, c], tam)
        saida[:, c] = np.fft.irfft(X * H, tam)[:n]
    return saida


def normalizar(x: np.ndarray, pico_db: float) -> np.ndarray:
    pico = np.max(np.abs(x)) or 1.0
    return x * (10 ** (pico_db / 20.0) / pico)


def adicionar(destino: np.ndarray, sinal: np.ndarray, inicio_s: float):
    i = int(round(inicio_s * TAXA))
    if i < 0:                      # humanizacao antes do zero: a nota comeca no zero
        i = 0
    if i >= len(destino):
        return
    fim = min(len(destino), i + len(sinal))
    destino[i:fim] += sinal[: fim - i]


# ----------------------------------------------------------------------------------------------
# Instrumentos
# ----------------------------------------------------------------------------------------------

def piano_eletrico(midi: float, dur: float, vel: float) -> np.ndarray:
    """Piano eletrico por FM (carrier:modulador 1:1) com o 'tine' agudo do ataque. Mono."""
    f = hz(midi)
    t = tempo(dur + 1.3)
    indice = (1.1 * vel + 0.35) * np.exp(-t / 0.32) + 0.12
    mod = np.sin(2 * np.pi * f * t)
    corpo = np.sin(2 * np.pi * f * t + indice * mod)
    tine = 0.18 * vel * np.sin(2 * np.pi * f * 7.0 * t) * np.exp(-t / 0.045)
    queda = 1.9 * (261.6 / f) ** 0.35
    env = np.exp(-t / queda)
    env *= np.minimum(1.0, t / 0.004)
    solto = t > dur
    env[solto] *= np.exp(-(t[solto] - dur) / 0.16)
    return (corpo + tine) * env * vel


def baixo(midi: float, dur: float, vel: float) -> np.ndarray:
    f = hz(midi)
    t = tempo(dur + 0.4)
    fase = 2 * np.pi * f * t + 0.8 * np.exp(-t / 0.02)  # pequeno "toque" no ataque
    som = np.sin(fase) + 0.28 * np.sin(2 * fase) + 0.08 * np.sin(3 * fase)
    env = np.exp(-t / 1.1) * np.minimum(1.0, t / 0.008)
    solto = t > dur
    env[solto] *= np.exp(-(t[solto] - dur) / 0.07)
    return som * env * vel


def vibrafone(midi: float, dur: float, vel: float) -> np.ndarray:
    """Barras de metal: parciais 1, 4 e 10, com o 'motor' do vibrafone (tremolo)."""
    f = hz(midi)
    t = tempo(dur + 1.8)
    som = (np.sin(2 * np.pi * f * t)
           + 0.22 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t / 0.25)
           + 0.05 * np.sin(2 * np.pi * f * 10.0 * t) * np.exp(-t / 0.05))
    env = np.exp(-t / 1.5) * np.minimum(1.0, t / 0.002)
    motor = 1.0 - 0.22 * (0.5 + 0.5 * np.sin(2 * np.pi * 5.2 * t))
    solto = t > dur + 0.5
    env[solto] *= np.exp(-(t[solto] - dur - 0.5) / 0.35)
    return som * env * motor * vel


def shaker(vel: float) -> np.ndarray:
    t = tempo(0.09)
    ruido = passa_alta_simples(passa_alta_simples(RNG.standard_normal(len(t))))
    env = np.minimum(1.0, t / 0.006) * np.exp(-t / 0.022)
    return ruido * env * vel * 0.25


def aro(vel: float) -> np.ndarray:
    t = tempo(0.08)
    ruido = passa_alta_simples(RNG.standard_normal(len(t))) * np.exp(-t / 0.006)
    tom = np.sin(2 * np.pi * 1650 * t) * np.exp(-t / 0.018)
    return (0.5 * ruido + tom) * vel


def bumbo(vel: float) -> np.ndarray:
    t = tempo(0.35)
    freq = 46 + 70 * np.exp(-t / 0.035)
    fase = 2 * np.pi * np.cumsum(freq) / TAXA
    return np.sin(fase) * np.exp(-t / 0.16) * np.minimum(1.0, t / 0.002) * vel


def sino(midi: float, dur: float, vel: float, brilho: float = 1.0, razao: float = 2.0) -> np.ndarray:
    """Sino de FM curto, para os efeitos."""
    f = hz(midi)
    t = tempo(dur)
    indice = 1.8 * brilho * np.exp(-t / 0.09)
    som = np.sin(2 * np.pi * f * t + indice * np.sin(2 * np.pi * f * razao * t))
    env = np.exp(-t / (dur * 0.35)) * np.minimum(1.0, t / 0.0015)
    return som * env * vel


# ----------------------------------------------------------------------------------------------
# Musica de fundo
# ----------------------------------------------------------------------------------------------

BPM = 96
BATIDA = 60.0 / BPM
COMPASSO = 4 * BATIDA

# (baixo, vozes do piano) - Fa maior; acordes sem a fundamental no piano (o baixo faz).
ACORDES = [
    (41, [57, 60, 64, 67]),   # 1  Fmaj9
    (41, [57, 62, 64, 67]),   # 2  F6/9
    (43, [58, 62, 65, 69]),   # 3  Gm9
    (36, [58, 62, 64, 69]),   # 4  C13
    (45, [60, 64, 67, 71]),   # 5  Am9
    (38, [54, 60, 63, 69]),   # 6  D7(b9)
    (43, [58, 62, 65, 69]),   # 7  Gm9
    (36, [58, 62, 65, 67]),   # 8  C9sus
    (41, [57, 60, 64, 67]),   # 9  Fmaj9
    (34, [62, 65, 69, 72]),   # 10 Bbmaj9
    (40, [55, 58, 62, 64]),   # 11 Em7(b5)
    (33, [55, 61, 65, 67]),   # 12 A7(b13)
    (38, [60, 64, 65, 69]),   # 13 Dm9
    (43, [53, 59, 64, 69]),   # 14 G13
    (43, [58, 62, 65, 69]),   # 15 Gm9
    (36, [58, 64, 69, 74]),   # 16 C13
]

# Melodia A (compassos 1-16): (compasso, batida, nota, duracao em batidas)
MELODIA_A = [
    (0, 0.5, 69, 0.5), (0, 1.0, 72, 1.0), (0, 2.5, 76, 1.5),
    (1, 0.0, 74, 1.5), (1, 1.5, 72, 0.5), (1, 2.0, 69, 2.0),
    (2, 0.5, 70, 1.0), (2, 1.5, 74, 0.5), (2, 2.0, 77, 1.5),
    (3, 0.0, 76, 1.0), (3, 1.0, 74, 0.5), (3, 1.5, 69, 2.5),
    (4, 0.5, 67, 0.5), (4, 1.0, 69, 0.5), (4, 1.5, 72, 1.0), (4, 2.5, 76, 1.5),
    (5, 0.0, 75, 1.0), (5, 1.0, 72, 0.5), (5, 1.5, 69, 0.5), (5, 2.0, 66, 2.0),
    (6, 0.0, 67, 0.5), (6, 0.5, 70, 0.5), (6, 1.0, 74, 1.0), (6, 2.0, 81, 1.0), (6, 3.0, 77, 1.0),
    (7, 0.0, 74, 1.5), (7, 1.5, 72, 0.5), (7, 2.0, 70, 2.0),
    (8, 0.0, 69, 1.5), (8, 1.5, 72, 0.5), (8, 2.0, 76, 1.0), (8, 3.0, 79, 1.0),
    (9, 0.0, 77, 1.0), (9, 1.0, 74, 0.5), (9, 1.5, 72, 2.5),
    (10, 0.0, 70, 1.0), (10, 1.0, 74, 0.5), (10, 1.5, 76, 1.0), (10, 2.5, 74, 1.5),
    (11, 0.0, 73, 1.0), (11, 1.0, 77, 1.0), (11, 2.0, 76, 2.0),
    (12, 0.5, 76, 1.0), (12, 1.5, 77, 0.5), (12, 2.0, 81, 1.5), (12, 3.5, 79, 0.5),
    (13, 0.0, 77, 1.0), (13, 1.0, 76, 1.0), (13, 2.0, 74, 0.5), (13, 2.5, 71, 1.5),
    (14, 0.0, 70, 0.5), (14, 0.5, 74, 0.5), (14, 1.0, 77, 1.0), (14, 2.0, 81, 2.0),
    (15, 0.0, 79, 1.0), (15, 1.0, 76, 0.5), (15, 1.5, 74, 0.5), (15, 2.0, 69, 2.0),
]

# Melodia B (resposta, compassos 17-24): notas longas
MELODIA_B = [
    (0, 0.0, 72, 3.0), (0, 3.0, 69, 1.0),
    (1, 0.0, 76, 4.0),
    (2, 0.0, 74, 3.0), (2, 3.0, 77, 1.0),
    (3, 0.0, 76, 2.0), (3, 2.0, 74, 2.0),
    (4, 0.0, 72, 3.0), (4, 3.0, 67, 1.0),
    (5, 0.0, 69, 2.0), (5, 2.0, 66, 2.0),
    (6, 0.0, 70, 2.0), (6, 2.0, 74, 2.0),
    (7, 0.0, 77, 2.0), (7, 2.0, 74, 2.0),
]

# Ritmo do piano: clave 3-3-2 (batida, velocidade, duracao em batidas)
RITMO_PIANO = [(0.0, 0.78, 1.4), (1.5, 0.52, 1.3), (3.0, 0.58, 0.9)]
# Baixo: fundamental, quinta e uma nota de passagem para o proximo acorde
RITMO_BAIXO = [(0.0, 1.0, 1.4, "f"), (2.0, 0.8, 1.3, "5"), (3.5, 0.45, 0.45, "p")]
# Aro (clave da bossa, em semicolcheias, dois compassos)
ARO = [[0, 3, 6, 10, 12], [2, 6, 10]]


def musica_de_fundo() -> np.ndarray:
    voltas = 2                                   # 16 compassos x 2 = 32 compassos
    n_compassos = len(ACORDES) * voltas
    duracao = n_compassos * COMPASSO
    cauda = 4.0
    total = int(round((duracao + cauda) * TAXA))
    seco = {nome: np.zeros(total) for nome in ("piano", "baixo", "vibra", "shaker", "aro", "bumbo")}
    pan_piano = np.zeros((total, 2))

    def j():
        return RNG.normal(0, 0.004)              # pequena humanizacao do tempo

    for c in range(n_compassos):
        inicio = c * COMPASSO
        nota_baixo, vozes = ACORDES[c % len(ACORDES)]
        prox_baixo = ACORDES[(c + 1) % len(ACORDES)][0]
        # piano eletrico
        for batida, vel, dur in RITMO_PIANO:
            vel *= RNG.uniform(0.92, 1.05)
            for k, v in enumerate(vozes):
                s = piano_eletrico(v, dur * BATIDA, vel * (0.85 + 0.05 * k))
                adicionar(seco["piano"], s, inicio + batida * BATIDA + j() + 0.006 * k)
        # baixo
        for batida, vel, dur, tipo in RITMO_BAIXO:
            if tipo == "f":
                nota = nota_baixo
            elif tipo == "5":
                nota = nota_baixo + 7
            else:
                nota = prox_baixo + (1 if prox_baixo < nota_baixo else -1)
            adicionar(seco["baixo"], baixo(nota, dur * BATIDA, vel), inicio + batida * BATIDA + j())
        # shaker: semicolcheias, acento nos contratempos
        for s16 in range(16):
            acento = [0.45, 0.22, 0.8, 0.3][s16 % 4] * RNG.uniform(0.85, 1.1)
            adicionar(seco["shaker"], shaker(acento), inicio + s16 * BATIDA / 4 + j())
        # aro
        for s16 in ARO[c % 2]:
            adicionar(seco["aro"], aro(RNG.uniform(0.75, 1.0)), inicio + s16 * BATIDA / 4 + j())
        # bumbo
        for batida, vel in ((0.0, 0.9), (1.5, 0.35), (2.0, 0.7)):
            adicionar(seco["bumbo"], bumbo(vel), inicio + batida * BATIDA)

    # melodia: A nos compassos 1-16, B nos 17-24, a segunda metade de A nos 25-32
    def tocar(melodia, desloc_compassos, so_a_partir=0):
        for compasso, batida, nota, dur in melodia:
            if compasso < so_a_partir:
                continue
            t0 = (desloc_compassos + compasso) * COMPASSO + batida * BATIDA + j()
            adicionar(seco["vibra"], vibrafone(nota, dur * BATIDA, RNG.uniform(0.8, 0.95)), t0)

    tocar(MELODIA_A, 0)
    tocar(MELODIA_B, 16)
    tocar([m for m in MELODIA_A if m[0] >= 8], 16)    # compassos 9-16 de A caem nos 25-32

    # piano com o "autopan" classico do piano eletrico
    t = np.arange(total) / TAXA
    lfo = 0.28 * np.sin(2 * np.pi * (1 / 2.5) * t)
    pan_piano[:, 0] = seco["piano"] * np.cos((lfo + 1) * np.pi / 4)
    pan_piano[:, 1] = seco["piano"] * np.sin((lfo + 1) * np.pi / 4)

    mix = (0.20 * pan_piano
           + 0.28 * para_estereo(seco["baixo"], 0.0)
           + 0.26 * para_estereo(seco["vibra"], 0.18)
           + 0.35 * para_estereo(seco["shaker"], 0.45)
           + 0.27 * para_estereo(seco["aro"], -0.3)
           + 0.22 * para_estereo(seco["bumbo"], 0.0))
    envio = (0.20 * pan_piano + 0.34 * para_estereo(seco["vibra"], 0.18)
             + 0.25 * para_estereo(seco["aro"], -0.3) + 0.12 * para_estereo(seco["shaker"], 0.45))
    rev = convolver(envio, resposta_reverb(2.2, 7))[:total]
    mix = mix + 0.55 * rev

    # loop sem emenda: a cauda volta para o comeco
    n = int(round(duracao * TAXA))
    loop = mix[:n].copy()
    resto = mix[n:]
    loop[: len(resto)] += resto
    # compressao suave + normalizacao
    loop = np.tanh(loop * 0.9) / np.tanh(0.9)
    return normalizar(loop, -4.0)


# ----------------------------------------------------------------------------------------------
# Efeitos
# ----------------------------------------------------------------------------------------------

def com_reverb(mono_ou_estereo: np.ndarray, quanto: float, rt60: float = 0.9, cauda: float = 0.8) -> np.ndarray:
    x = mono_ou_estereo
    if x.ndim == 1:
        x = para_estereo(x)
    x = np.concatenate([x, np.zeros((int(cauda * TAXA), 2))])
    rev = convolver(x, resposta_reverb(rt60, 3))[: len(x)]
    y = x + quanto * rev
    # fim macio
    n = int(0.05 * TAXA)
    y[-n:] *= np.linspace(1, 0, n)[:, None]
    return y


def efeito_passar() -> np.ndarray:
    """Passar o mouse por um canal: um 'pip' curto e macio."""
    t = tempo(0.07)
    f = 2350 - 450 * (1 - np.exp(-t / 0.012))
    fase = 2 * np.pi * np.cumsum(f) / TAXA
    som = (np.sin(fase) + 0.25 * np.sin(1.5 * fase)) * np.exp(-t / 0.013) * np.minimum(1, t / 0.001)
    return normalizar(com_reverb(som, 0.12, 0.4, 0.15), -9.0)


def efeito_escolher() -> np.ndarray:
    x = np.zeros(int(0.5 * TAXA))
    adicionar(x, sino(88, 0.45, 0.8), 0.0)     # E6
    adicionar(x, sino(93, 0.42, 0.9), 0.065)   # A6
    return normalizar(com_reverb(x, 0.25, 0.8, 0.5), -5.0)


def efeito_voltar() -> np.ndarray:
    x = np.zeros(int(0.45 * TAXA))
    adicionar(x, sino(93, 0.35, 0.7, 0.7), 0.0)
    adicionar(x, sino(86, 0.4, 0.75, 0.7), 0.06)
    return normalizar(com_reverb(x, 0.22, 0.7, 0.4), -6.0)


def efeito_iniciar() -> np.ndarray:
    """Iniciar uma ferramenta: arpejo subindo, com brilho e um acorde por baixo."""
    x = np.zeros(int(1.6 * TAXA))
    for i, nota in enumerate((72, 76, 79, 84, 88)):
        adicionar(x, sino(nota, 0.9, 0.7 + 0.05 * i, 0.8), 0.055 * i)
    t = tempo(1.4)
    acorde = sum(np.sin(2 * np.pi * hz(n) * t) for n in (60, 67, 72, 76))
    acorde *= np.minimum(1, t / 0.25) * np.exp(-t / 0.5) * 0.18
    adicionar(x, acorde, 0.05)
    brilho = RNG.standard_normal(int(0.9 * TAXA)) * np.exp(-tempo(0.9) / 0.25) * 0.05
    adicionar(x, passa_alta_simples(passa_alta_simples(brilho)), 0.25)
    return normalizar(com_reverb(x, 0.35, 1.4, 0.9), -4.0)


def efeito_deslizar(direcao: int) -> np.ndarray:
    """Trocar de canal pelas setas: um 'vento' que passa de um lado para o outro."""
    t = tempo(0.26)
    ruido = RNG.standard_normal(len(t))
    centro = 900 + 2600 * (t / t[-1])
    # banda que sobe: modulacao de um ruido filtrado por uma senoide de frequencia variavel
    portadora = np.sin(2 * np.pi * np.cumsum(centro) / TAXA)
    filtrado = np.convolve(ruido, np.ones(24) / 24, mode="same") * portadora
    env = np.sin(np.pi * t / t[-1]) ** 2
    mono = filtrado * env
    pan = np.linspace(-0.7, 0.7, len(t)) * direcao
    ang = (pan + 1) * np.pi / 4
    estereo = np.stack([mono * np.cos(ang), mono * np.sin(ang)], axis=1)
    return normalizar(com_reverb(estereo, 0.2, 0.5, 0.2), -8.0)


def efeito_pegar() -> np.ndarray:
    t = tempo(0.11)
    f = 520 + 380 * (t / t[-1])
    fase = 2 * np.pi * np.cumsum(f) / TAXA
    som = np.sin(fase) * np.exp(-t / 0.05) * np.minimum(1, t / 0.003)
    return normalizar(com_reverb(som, 0.15, 0.4, 0.15), -7.0)


def efeito_soltar() -> np.ndarray:
    t = tempo(0.14)
    f = 880 - 420 * (t / t[-1])
    fase = 2 * np.pi * np.cumsum(f) / TAXA
    som = np.sin(fase) * np.exp(-t / 0.05) * np.minimum(1, t / 0.003)
    som += 0.6 * bumbo(0.5)[: len(som)]
    return normalizar(com_reverb(som, 0.15, 0.4, 0.15), -7.0)


def efeito_abrir_painel() -> np.ndarray:
    t = tempo(0.12)
    f = 420 + 900 * (1 - np.exp(-t / 0.03))
    fase = 2 * np.pi * np.cumsum(f) / TAXA
    som = np.sin(fase) * np.exp(-t / 0.035) * np.minimum(1, t / 0.002)
    return normalizar(com_reverb(som, 0.2, 0.5, 0.2), -7.0)


def efeito_fechar_painel() -> np.ndarray:
    t = tempo(0.12)
    f = 1300 - 900 * (1 - np.exp(-t / 0.03))
    fase = 2 * np.pi * np.cumsum(f) / TAXA
    som = np.sin(fase) * np.exp(-t / 0.035) * np.minimum(1, t / 0.002)
    return normalizar(com_reverb(som, 0.2, 0.5, 0.2), -8.0)


def efeito_erro() -> np.ndarray:
    x = np.zeros(int(0.42 * TAXA))
    for i in range(2):
        t = tempo(0.13)
        f = hz(52)
        som = np.tanh(2.5 * np.sin(2 * np.pi * f * t)) * np.exp(-t / 0.06) * np.minimum(1, t / 0.004)
        adicionar(x, som, 0.15 * i)
    return normalizar(com_reverb(x, 0.15, 0.4, 0.2), -8.0)


def efeito_abertura() -> np.ndarray:
    """Logo do EternalTools aparecendo: notas subindo sobre um acorde que cresce."""
    dur = 3.2
    x = np.zeros(int(dur * TAXA))
    t = tempo(dur)
    pad = np.zeros_like(t)
    for n, a in ((53, 0.5), (57, 0.4), (60, 0.45), (67, 0.35), (72, 0.25)):
        f = hz(n)
        pad += a * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 1.003 * t + 1.0))
    pad *= np.minimum(1, t / 1.1) * np.exp(-np.maximum(0, t - 1.2) / 0.7) * 0.18
    x += pad
    for i, (nota, quando) in enumerate(((72, 0.25), (79, 0.5), (84, 0.75), (88, 1.05))):
        adicionar(x, vibrafone(nota, 0.6, 0.55 + 0.08 * i), quando)
    return normalizar(com_reverb(x, 0.45, 2.0, 1.0), -4.0)


EFEITOS = {
    "passar": efeito_passar,
    "escolher": efeito_escolher,
    "voltar": efeito_voltar,
    "iniciar": efeito_iniciar,
    "deslizar_direita": lambda: efeito_deslizar(+1),
    "deslizar_esquerda": lambda: efeito_deslizar(-1),
    "pegar": efeito_pegar,
    "soltar": efeito_soltar,
    "abrir_painel": efeito_abrir_painel,
    "fechar_painel": efeito_fechar_painel,
    "erro": efeito_erro,
    "abertura": efeito_abertura,
}


def gerar(pasta: Path, com_musica: bool = True):
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, funcao in EFEITOS.items():
        som = funcao()
        if som.ndim == 1:
            som = para_estereo(som)
        gravar_wav(pasta / f"{nome}.wav", som)
        print("  ", nome + ".wav")
    if com_musica:
        print("   musica_fundo (uns segundos)...")
        wav = pasta / "musica_fundo.wav"
        gravar_wav(wav, musica_de_fundo())
        ff = shutil.which("ffmpeg")
        if ff:
            flac = pasta / "musica_fundo.flac"
            subprocess.run([ff, "-v", "error", "-y", "-i", str(wav), "-c:a", "flac",
                            "-compression_level", "8", str(flac)], check=True)
            wav.unlink()  # o FLAC tem as mesmas amostras e e metade do tamanho
            print("   musica_fundo.flac")
        else:
            print("   musica_fundo.wav (sem FFmpeg no PATH, ficou em WAV)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", default=str(Path(__file__).resolve().parent / "sons"))
    ap.add_argument("--sem-musica", action="store_true")
    args = ap.parse_args()
    gerar(Path(args.pasta), not args.sem_musica)
    print("Pronto.")
