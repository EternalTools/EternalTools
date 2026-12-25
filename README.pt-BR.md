<p align="center">
  <img src="icone.png" alt="EternalTools" width="128">
</p>

# EternalTools

> Um programa só para instalar, atualizar e abrir todas as ferramentas EternalTools: dublagens, cortes, Blu-ray,
> YouTube e mais, sempre **sem perder qualidade**. Cada ferramenta é um **canal**, como no Nintendo Wii. Tudo grátis.

🇺🇸 **[Read in English](README.md)**

<p align="center">
  <a href="https://github.com/EternalTools/EternalTools/releases/latest/download/EternalTools-Instalador.exe"><b>⬇ Baixar o EternalTools para Windows</b></a>
</p>

<p align="center">
  <img src="docs/demo.gif" alt="Instalando e abrindo uma ferramenta no EternalTools" width="760">
</p>

## Como instalar

1. Baixe o **EternalTools-Instalador.exe** no link acima e abra.
2. Se aparecer **"O Windows protegeu o computador"**, clique em **Mais informações** e depois em
   **Executar assim mesmo**. O Windows mostra isso para programas novos sem assinatura paga.
3. Na tela do EternalTools, clique em **⬇ Instalar** na ferramenta que você quer.

Não precisa de Python, de senha de administrador nem de baixar o FFmpeg: quando uma ferramenta precisa dele, o
EternalTools instala junto. Funciona no Windows 10 e 11 (64 bits).

## As ferramentas

| Canal | O que faz |
|---|---|
| **EternalDub** | junta dublagens (ou o áudio de um disco) a um vídeo de alta qualidade, sem recodificar |
| **EternalCut** | salva trechos de filmes MKV sem perda (também em MP4) |
| **EternalFanEdit** | monta a versão definitiva de um filme com cenas de outras fontes |
| **EternalRemux** | Blu-ray (ISO, pasta ou disco) para MKV sem perda |
| **EternalTube** | baixa vídeos do YouTube na maior qualidade, com a página guardada junto |
| **EternalQuality** | compara cópias do mesmo vídeo e aponta a de melhor imagem |
| **OldWebSounding** | músicas FLAC para o MP3 clássico da era dos jogos em Flash (antes, EternalFlash) |
| **EternalAtalhos** | combinações de teclas que abrem os seus programas |
| **Acervo** | o tracker de digitalizações, fitas VHS, remuxes e vídeos recuperados |

Uma ferramenta nova aparece sozinha na tela quando é lançada.

## Atualizações

- Quando sai uma versão nova, o canal mostra **↑** e o botão **Atualizar**. A seta para baixo, embaixo da tela,
  atualiza tudo de uma vez, inclusive o próprio EternalTools.
- A versão antiga só sai depois que a nova foi baixada, conferida e instalada.
- Para desinstalar uma ferramenta: botão direito no canal ▸ **Desinstalar**. Só é apagado o que o EternalTools instalou.
- As ferramentas ficam em `%LOCALAPPDATA%\EternalTools\Ferramentas` (dá para trocar nas **Opções**).

**Internet:** o EternalTools só conversa com o GitHub, para ver o que há de novo e baixar. Não há conta, propaganda nem
coleta de dados.

---

## Usando

| | |
|---|---|
| Clique num canal | abre a tela do canal |
| **Iniciar** / Enter | abre a ferramenta (a música para e o EternalTools é minimizado) |
| **Menu** / Esc | volta para os canais |
| Setas na tela do canal | canal anterior / próximo |
| Arrastar um canal | muda a ordem (fica salva) |
| Botão direito num canal | outras versões, abrir a pasta, novidades, desinstalar |
| Botão redondo "Eternal" | Opções (música, efeitos, pasta, como abrir) |
| Pastinha | abre a pasta das ferramentas |
| Seta para baixo | atualizar tudo, instalar todas, procurar atualizações |
| Envelope | **Mural de novidades** (o CHANGELOG de cada uma, no idioma da tela); brilha quando há versão nova que você ainda não leu |
| F11 | tela cheia |
| Ctrl+Alt+E (em qualquer lugar) | abre o EternalTools / traz a janela para a frente |

## Atalho de teclado (Ctrl+Alt+E)

Na primeira vez que o EternalTools abre, ele cria o atalho **EternalTools** no Menu Iniciar com a tecla
**Ctrl+Alt+E**: depois disso, Ctrl+Alt+E abre o EternalTools de qualquer lugar do Windows (ou traz a janela para a
frente, se ele já estiver aberto). Quem cuida da combinação é o próprio Windows, então nada fica rodando escondido.

- Para trocar a combinação ou tirar o atalho: Opções ▸ "Atalho de teclado".
- Ctrl+Alt é o mesmo que **AltGr** no Windows: com Ctrl+Alt+E, o AltGr+E (o "°" do teclado ABNT2) passa a abrir o
  EternalTools. Se isso atrapalhar, marque também o Shift (Ctrl+Alt+Shift+E).
- Se a combinação não responder logo depois de criada, saia da conta e entre de novo uma vez. Com um jogo ou vídeo em
  tela cheia, o Windows ignora esses atalhos de propósito.

---

# Para quem desenvolve

## Rodar pelo código

- `Iniciar_EternalTools.bat` abre pelo Python (na primeira vez ele instala o PySide6); `Gerar_EXE.bat` gera
  `dist\EternalTools\EternalTools.exe`.
- O EternalTools também reconhece as pastas das ferramentas ao lado da dele (`EternalDub-1.8.2`, `EternalCut-1.8.1`...).
- O instalador é feito pelo GitHub a cada versão: `.github/workflows/build-windows.yml` e `EternalTools.iss` (Inno Setup).

## Qual versão é aberta

- De cada ferramenta, a **mais nova** pela numeração (`1.6.10` é mais nova que `1.6.9`). As antigas continuam no
  botão "⋯" e no clique com o botão direito ("Iniciar outra versão").
- Abre pelo **`.exe`** da pasta `dist` quando ele existe **e está em dia com o código** (não é mais velho que os
  `.py` da mesma pasta). Senão, abre pelo **`Iniciar_<Nome>.bat`**. A tela do canal diz qual vai ser usado. Nas
  Opções dá para forçar sempre o `.exe` ou sempre o código.
- Quando você descompacta uma versão nova com o EternalTools aberto, ela aparece ao voltar para a janela.

## Publicar no GitHub

Primeiro, marque **Publicar** nas Opções. O botão da nuvem (ou "⋯" ▸ **Publicar…** num canal) envia uma ferramenta nova ou uma atualização para o GitHub.

1. **Conectar…** (só na primeira vez): o botão "Criar chave" abre a página do GitHub já preenchida. Marque
   **All repositories**, gere a chave e cole. Ela vale só para a organização, por 1 ano, e fica no Gerenciador de
   Credenciais do Windows.
2. Escolha a ferramenta. O EternalTools compara a pasta da versão mais nova com o repositório; até aqui, nada é gravado.
3. Confira os arquivos, as novidades e o `.exe`, e clique em **Publicar**. Uma pergunta mostra o que vai acontecer.

| Na lista | |
|---|---|
| `1.7.0 → 1.8.2` | há versão nova para publicar |
| `★ 1.0 · nova` | ainda não tem repositório: ele é criado |
| `✓ 1.8.2` | a versão já está publicada |

- **Só no GitHub:** arquivos que não existem mais na pasta. Ficam lá, a não ser que você marque.
- **Mudança de nome:** se a ferramenta trocou de nome, o repositório é renomeado (estrelas, versões e histórico ficam, e os
  endereços antigos continuam abrindo), e os arquivos do nome antigo já vêm marcados para sair.
- **Release:** sai como `v<versão>`, com um resumo das novidades desde a última publicada, o texto completo do
  CHANGELOG numa seção que abre e fecha, e como usar. Na primeira publicação, vem a descrição do README. Se a pasta
  tiver um `RELEASE-<versão>.md`, o texto dele é usado no lugar. Para trocar o texto de uma versão
  que já saiu, marque **Texto da Release**.
- **.exe:** se a ferramenta tem a receita `.github/workflows/build-windows.yml`, o GitHub gera o programa em alguns
  minutos, inclusive para uma versão que já saiu sem ele. Sem a receita, vai a pasta `dist\<Nome>` num zip, se ela não
  for mais velha que o código. É o `<Nome>-Windows-pasta.zip` que o EternalTools instala no computador das pessoas.
- **Social preview ↗:** a imagem que aparece quando alguém compartilha o link. O GitHub só aceita pelo site; com um
  `docs/social-preview.png` (1280×640) na pasta, o botão abre um passo a passo por cima do navegador: leva à parte certa
  da página, deixa o caminho copiado, avisa quando a imagem entrou e passa para a próxima ferramenta sem imagem.
- **Nunca vão:** `build`, `dist`, cache, vídeos, ISOs, executáveis soltos, arquivos de chave e o que estiver no `.gitignore`
  da ferramenta.

## Sons

Os efeitos e a música de fundo foram **sintetizados do zero** pelo `gerar_sons.py` (nada tirado de jogos ou
outros programas): a música é um loop lounge/bossa em Fá maior, 96 BPM, 80 segundos, **sem emenda** (a cauda do
fim volta para o começo) e guardada em **FLAC**. Para usar uma música sua, vá em Opções ▸ "Usar uma música
minha...". Para refazer os sons: `python gerar_sons.py` (precisa do numpy; com o FFmpeg no PATH, a música sai em
FLAC).

## Testes

```
python -m unittest discover -s tests -t .
python EternalTools_gui.py --autoteste
```

## Licença

MIT. Veja [LICENSE](LICENSE).
