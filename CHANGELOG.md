# Novidades / Changelog

## 1.6.5

**Português**

- Corrigido: uma ferramenta que acabou de sair podia levar até 4 horas para aparecer, mesmo depois de atualizar o EternalTools. Agora ele confere a loja ao abrir e sempre que muda de versão.

**English**

- Fixed: a tool that had just been released could take up to 4 hours to show up, even after updating EternalTools. It now checks the store when it opens and whenever its own version changes.

## 1.6.4

**Português**

- O **EternalFlash** agora se chama **OldWebSounding**. Quem já tinha recebe a versão nova como atualização, no mesmo canal.
- Publicar no GitHub: quando uma ferramenta muda de nome, o repositório dela é renomeado (as estrelas, as versões e o histórico ficam, e os endereços antigos continuam abrindo) e os arquivos do nome antigo já vêm marcados para sair.
- Nos canais, um nome comprido não passa mais por baixo do botão **Instalar**.

**English**

- **EternalFlash** is now called **OldWebSounding**. If you already had it, the new version arrives as an update, in the same channel.
- Publishing to GitHub: when a tool changes its name, its repository is renamed (stars, versions and history stay, and the old addresses keep working) and the files with the old name come checked for removal.
- In the channels, a long name no longer runs under the **Install** button.

## 1.6.3

**Português**

- Publicar no GitHub: o botão **Social preview** ganhou um passo a passo que fica por cima do navegador. Ele abre a página na parte certa, deixa o caminho da imagem copiado, percebe sozinho quando a imagem entrou e passa para a próxima ferramenta que ainda não tem.
- O README ganhou imagens do programa.

**English**

- Publishing to GitHub: the **Social preview** button now has a step-by-step that stays on top of the browser. It opens the page at the right spot, copies the image path, notices by itself when the image is in and moves on to the next tool without one.
- The README now has pictures of the program.

## 1.6.2

**Português**

- Publicar no GitHub: dá para trocar o texto de uma Release que já saiu, em **Texto da Release**. A opção já vem marcada quando o texto da pasta é diferente do que está no GitHub, ou quando a página ainda não indica o EternalTools como o jeito mais fácil de instalar.

**English**

- Publishing to GitHub: the text of an already published release can be replaced, under **Text of release**. The option comes checked when the text in the folder differs from the one on GitHub, or when the page does not yet point to EternalTools as the easiest way to install.

## 1.6.1

**Português**

- Corrigido: num computador que já tinha o EternalTools rodando pelo código, a versão instalada abria com a pasta e as opções dele, ou só trazia a outra janela para a frente. Agora a versão instalada é independente e mostra só as ferramentas publicadas.

**English**

- Fixed: on a computer already running EternalTools from source, the installed version opened with that copy's folder and options, or just brought the other window forward. The installed version is now independent and only shows the released tools.

## 1.6

**Português**

- **O EternalTools agora instala as ferramentas.** As que você ainda não tem aparecem como canais apagados: um clique em **⬇ Instalar** e pronto. Não precisa de Python nem de baixar nada no site.
- **O FFmpeg entra sozinho** quando a ferramenta precisa e o computador não tem.
- **Atualizações com um clique.** O canal mostra ↑ quando sai versão nova; a seta para baixo atualiza tudo, inclusive o próprio EternalTools.
- **Instalador para Windows** (`EternalTools-Instalador.exe`), sem senha de administrador. Cria o atalho no Menu Iniciar e, se você quiser, na Área de Trabalho.
- Desinstalar uma ferramenta pelo botão direito no canal. Só é apagado o que o EternalTools instalou.
- Se a internet cair no meio, o download continua de onde parou. Tudo é conferido antes de instalar, e a versão antiga só sai depois que a nova está pronta.
- Publicar no GitHub: o GitHub gera o `.exe` de cada ferramenta, inclusive de uma versão que já saiu sem ele. O botão da nuvem aparece só para quem publica (Opções ▸ **Publicar**, ou com a chave já salva).

**English**

- **EternalTools now installs the tools.** The ones you do not have yet appear as dimmed channels: click **⬇ Install** and that is it. No Python and nothing to download from the website.
- **FFmpeg is installed by itself** when a tool needs it and the computer does not have it.
- **One-click updates.** The channel shows ↑ when there is a new version; the down arrow updates everything, EternalTools included.
- **Windows installer** (`EternalTools-Instalador.exe`), with no administrator password. It creates the Start menu shortcut and, if you want, one on the Desktop.
- Uninstall a tool by right-clicking its channel. Only what EternalTools installed is deleted.
- If the connection drops halfway, the download continues from where it stopped. Everything is verified before installing, and the old version is only removed once the new one is ready.
- Publishing to GitHub: GitHub builds the `.exe` of each tool, even for a version already released without one. The cloud button only shows for people who publish (Options ▸ **Publish**, or with the key already saved).

## 1.5

**Português**

- **Publicar no GitHub pelo EternalTools.** O botão da nuvem (ao lado do envelope), ou **Publicar…** no "⋯" de cada canal, envia ferramentas novas e atualizações para o GitHub, sem precisar do Git nem do site.
  - A lista mostra cada ferramenta com a versão da pasta e a que está no GitHub. Ao escolher uma, aparece o que mudaria: arquivos novos, mudados e os que só existem lá (esses ficam como estão, a não ser que você marque para apagar).
  - Se o repositório não existir, ele é criado, público ou privado.
  - A **Release** sai junto, com as novidades do CHANGELOG que ainda não foram publicadas (em português e inglês: um resumo, os detalhes numa seção que abre e fecha, e como usar) e com o `.exe` num zip, se ele estiver em dia com o código. No EternalDub, o próprio GitHub gera o `.exe`.
  - As novidades aparecem formatadas, como vão ficar no GitHub; **Editar** abre o texto.
  - **Social preview ↗** abre a página do GitHub onde se envia a imagem do repositório (`docs/social-preview.png`) e copia o caminho dela.
  - Tudo é conferido: cada arquivo gravado no GitHub é comparado com o do computador antes de aparecer para os outros, e a Release só fica visível depois que o zip terminou de subir.
  - Um arquivo com chave ou senha dentro é bloqueado; um caminho do seu computador (`C:\Users\...`) ganha um aviso. Vídeos, ISOs, `build`, `dist` e o que o `.gitignore` manda nunca vão.
  - A chave de acesso fica no Gerenciador de Credenciais do Windows.

**English**

- **Publish to GitHub from EternalTools.** The cloud button (next to the envelope), or **Publish…** in each channel's "⋯", sends new tools and updates to GitHub, with no need for Git or the website.
  - The list shows each tool with the folder's version and the one on GitHub. Choosing one shows what would change: new files, changed files and the ones that only exist there (those stay as they are unless you check them for deletion).
  - If the repository does not exist, it is created, public or private.
  - The **release** goes along, with the changelog notes not published yet (in Portuguese and English: a summary, the details in a collapsible section, and how to use it) and the `.exe` in a zip, if it is up to date with the code. For EternalDub, GitHub itself builds the `.exe`.
  - The notes are shown formatted, as they will look on GitHub; **Edit** opens the text.
  - **Social preview ↗** opens the GitHub page where the repository's image (`docs/social-preview.png`) is uploaded and copies its path.
  - Everything is verified: each file stored on GitHub is compared with the one on the computer before anyone can see it, and the release only becomes visible after the zip has finished uploading.
  - A file with a key or password inside is blocked; a path from your computer (`C:\Users\...`) gets a warning. Videos, ISOs, `build`, `dist` and whatever `.gitignore` excludes are never sent.
  - The access key is kept in Windows Credential Manager.

## 1.4

**Português**

- **Interface em inglês.** O programa inteiro (janelas, avisos, registro e relatórios) agora existe em português e inglês. A escolha fica em **Opções** (o botão redondo) e vale para todas as ferramentas EternalTools; na primeira vez, segue o idioma do Windows. O EternalDub e o EternalSite continuam com a opção deles.
- Em inglês, os canais mostram o README e as novidades em inglês das ferramentas que têm.

**English**

- **English interface.** The whole program (windows, messages, log and reports) is now available in Portuguese and English. The choice is in **Options** (the round button) and applies to all EternalTools; the first time, it follows the Windows language. EternalDub and EternalSite keep their own option.
- In English, the channels show the English README and release notes of the tools that have them.

## 1.3

**Português**

- **Interface com texto mínimo (22/12/2026):** rótulos de 1 ou 2 palavras; explicações, codecs e regras aparecem ao parar o mouse (e no leitor de tela). Nada mudou no funcionamento.
- Novo canal: **Acervo** (o EternalAcervo, o site/tracker Acervo transformado em programa). A cena do canal é o ícone dele em movimento: o LP girando e a lista do tracker (LP, CD, VHS, BD) sendo marcada item por item.

## 1.2

**Português**

- Novo canal: **Ambário**, o acervo de videoclipes (o site do Ambário transformado em programa). A cena do canal é a TV do logotipo do Ambário passando as capas do acervo, com chuvisco na troca de canal, linhas de varredura e o OSD verde.
- O EternalTools passa a reconhecer programas da família cujo nome não começa com "Eternal" (a pasta `Ambario-1.0`).

## 1.1

**Português**

- **Atalho de teclado: Ctrl+Alt+E abre o EternalTools** de qualquer lugar do Windows, mesmo com ele fechado. Na primeira abertura o EternalTools cria sozinho o atalho "EternalTools" no Menu Iniciar com essa tecla (é o próprio Windows que cuida da combinação: nada fica rodando escondido) e avisa no topo da tela. O EternalTools também passa a aparecer na busca do Menu Iniciar.
- Se o EternalTools já estiver aberto (ou minimizado), o atalho só traz a janela para a frente, sem abrir outra cópia.
- Nas Opções, "Atalho de teclado": escolher Ctrl / Alt / Shift + uma letra, número ou F1-F12, aplicar ou remover. Avisa quando a combinação já é usada por outro programa e quando o Windows ainda não registrou a nova. Com Ctrl+Alt sem Shift, lembra que Ctrl+Alt é o AltGr (no ABNT2, o AltGr+E é o "°").
- O atalho aponta para o `EternalTools.exe` quando ele existe e está em dia com o código; senão, para o `pythonw` com o `EternalTools_gui.py` (sem janela preta). Se o programa mudar de pasta ou ganhar o `.exe`, o atalho é refeito sozinho na abertura seguinte (com a mesma tecla). Um atalho apagado à mão não é recriado.
- Caixas de marcar com a borda visível no tema escuro.

## 1.0

**Português**

- Primeira versão. Tela inicial da família Eternal no estilo dos Canais do Wii, com tema escuro: grade de canais animados (EternalDub, EternalCut, EternalFanEdit, EternalRemux e os Clipes do EternalFanEdit), tela do canal com "Menu" e "Iniciar", setas para trocar de canal, relógio e data, balão com o nome ao passar o mouse.
- Acha as ferramentas sozinho e abre sempre a versão mais nova de cada uma (pela numeração). Abre pelo `.exe` quando ele está em dia com o código; senão, pelo `Iniciar_*.bat`. Versões antigas no botão "⋯" e no botão direito.
- Mural de novidades (o CHANGELOG de cada ferramenta, só a parte em português), com o envelope brilhando quando há versão nova não lida.
- Efeitos sonoros e música de fundo originais (sintetizados pelo `gerar_sons.py`), em loop sem emenda e em FLAC; música própria opcional; a música para quando uma ferramenta abre e quando a janela sai da frente.
- Canais podem ser arrastados para mudar a ordem; teclado (setas, Enter, Esc) e F11 para tela cheia.
- Abertura com o aviso de integridade dos arquivos (pode ser desligada).
