# Genshin Skip

Background dialogue skipper for Genshin Impact that sends input straight to the game window
and fakes focus, leaving your mouse and keyboard free.

**[English](#english)** · **[Português (Brasil)](#português-brasil)**

---

## English

### Risk of account ban

> [!WARNING]
> HoYoverse forbids this kind of tool, and using it can get your account suspended
> or banned. This project is not affiliated with HoYoverse. Use it at your own risk.

- In November 2025, HoYoverse named "mouse macros and automation scripts" as
  unauthorized third-party tools. It warned that penalties "may include, but are
  not limited to, account suspension and removal of illicitly obtained rewards",
  and said it would keep improving its "detection and enforcement systems"
  ([official notice on HoYoLAB](https://www.hoyolab.com/article/42217517); [news coverage by iXBT.games](https://ixbt.games/en/news/2025/11/08/igrokam-genshin-impact-prigrozili-banom-i-udaleniem-nagrad-mihoyo-uzestocila-pravila-bezopasnosti.html)).
- An earlier HoYoverse statement lists "permanent banning of accounts" among the
  penalties, decided "based on the seriousness and number of violations"
  ([as republished by Animon Life](https://www.animonlifeofficial.com/genshin-impact-info/09qypaft79qenet1568um44avyx4bk)).
- In January 2025, a player said on TikTok that their account was banned for
  50 years for using an auto-clicker to skip dialogue. HoYoverse did not confirm
  the case ([Mein-MMO](https://mein-mmo.de/en/player-reportedly-banned-for-50-years-for-wanting-to-skip-dialogues-in-genshin-impact,1217486)).
- HoYoverse does not disclose how it detects these tools. The tool working without
  errors does not mean it went unnoticed: bans can come later.

#### How this tool talks to the game

Everything goes through standard Windows APIs (called from Python with `ctypes`),
the same ones any program uses to talk to another window:

- **Input:** `PostMessageW` puts `WM_LBUTTONDOWN`/`WM_LBUTTONUP` (a click at the
  center of the window) and `WM_KEYDOWN`/`WM_KEYUP` (the F key) in the message
  queue of Genshin's window. In **Focused only** mode the key goes through
  `SendInput` instead, like a key on a real keyboard.
- **Fake focus:** after an alt-tab it posts `WM_ACTIVATEAPP`, `WM_ACTIVATE` and
  `WM_SETFOCUS` to Genshin's window, so the game keeps reading that input.
  Windows itself does not change which window is really in front.
- **Mouse:** `GetClipCursor` and `ClipCursor` read and free the area the game
  confines the cursor to; this is how it knows the dialogue ended.
- **Hotkey:** `RegisterHotKey` asks Windows to report the start/stop key.

It does **not** touch the game itself: it does not modify game files, inject code
(DLLs) into the game process, read or write the game's memory, hook its functions
or tamper with its network traffic. Those are the things anti-cheat systems most
commonly look for, so this tool is less exposed than mods or cheats.

**That does not make it safe.** The anti-cheat runs with high privileges and can,
in principle, still notice:

- the timing: a click and an F every ~0.2 s at an exact, regular interval, for
  minutes, while the game is in the background, is not how a person plays;
- that posted messages skip the system's own input state: they do not update
  `GetAsyncKeyState` or raw input, and they arrive while `GetForegroundWindow`
  says another window is in front;
- that `SendInput` marks its events as injected (`LLKHF_INJECTED`);
- that this program is running at all (its process or its "Genshin Skip" window).

HoYoverse does not say which of these it checks, if any, so assume it can see them.

### How it works

- It finds Genshin's window and posts clicks and key presses straight to it, so your
  real mouse and keyboard are never touched.
- Genshin ignores input while it knows it is unfocused. After you alt-tab, the tool
  tells only Genshin's window that it is focused again ("fake focus"). Real focus
  never changes.
- When the dialogue ends, the game tries to lock the camera by grabbing the mouse.
  The tool frees your mouse, undoes the fake focus and stops on its own.

### Requirements

- Windows 10 or 11 (the rounded window corners need Windows 11).
- Nothing else for the `.exe`. To run from source: Python 3.8 or newer from
  [python.org](https://www.python.org/downloads/windows/), with no extra packages.

### Step-by-step

#### 1. Get the tool

**Option A: the `.exe` (recommended).** Download `GenshinSkip.exe` from the
[latest release](https://github.com/leoc0104/genshin-skip/releases/latest) and put it in any folder. Python is not needed.

**Option B: from source.**

1. Download the Windows installer from [python.org](https://www.python.org/downloads/windows/).
2. In the installer, tick **Add python.exe to PATH** and click **Install Now**.
   The default options already include Tkinter (the interface) and the `py` launcher
   that opens `.pyw` files.
3. Clone the repository, or download it as a ZIP and extract it to any folder.

#### 2. Prepare the game

In Genshin, go to **Settings → Graphics → Display Mode** and pick a windowed or
borderless option. In fullscreen the game holds on to the mouse more aggressively,
which matters when you use a second monitor.

#### 3. Open the tool

1. Double-click `GenshinSkip.exe` (or `genshin_skip.pyw` when running from source).
2. Windows asks for administrator permission: click **Yes**. Genshin runs as
   administrator, so Windows blocks input from regular programs into it.
3. The window opens on the monitor where your mouse is. Drag it by any empty area;
   the round buttons at the top right minimize and close it.
4. It shows **Genshin found** once the game is open. If you open the game later, it
   is detected within a couple of seconds.

The first time you open the `.exe`, Windows SmartScreen may show **Windows protected
your PC**, because the file is not signed with a paid certificate. Click
**More info** → **Run anyway**. Antivirus programs sometimes flag executables made
with PyInstaller by mistake; the source is all here, and you can build the `.exe`
yourself (see [Building the .exe](#building-the-exe)).

If double-clicking `genshin_skip.pyw` does not open it, right-click the file →
**Open with** → **Python**.

#### 4. Skip dialogue

1. Start a conversation with an NPC in Genshin.
2. Press **F8** (or click **Start**). The status changes to **Skipping dialogue…**.
3. Alt-tab and use your PC normally; the dialogue keeps advancing on its own.
4. When the conversation ends, the tool stops by itself and shows
   **Stopped on its own: the dialogue ended.** Press **F8** again at the next dialogue.

Press **F8** at any time to stop.

#### 5. Customize

| Option | How to use it |
| --- | --- |
| **Mode** | **Background** keeps skipping while you use other windows. **Focused only** pauses whenever Genshin is not the active window. |
| **Send** | What each tick sends: **Click + F** (default), **Click**, **F** or **Space**. Try another one if a dialogue does not advance. |
| **Interval** | Time between ticks. Use **−** / **+** or the mouse wheel; lower is faster. |
| **Start / stop key** | Click the key box, then press a new key or combination (Ctrl, Alt and Shift work). **Esc** cancels. |
| **EN / PT** | Interface language, top right. |

Everything you change is remembered for the next time.

### Troubleshooting

| What you see | What to do |
| --- | --- |
| **Genshin not found** | Open the game. It is detected automatically. |
| **Couldn't send input. Is it running as admin?** | Close the tool, open it again and accept the administrator prompt. |
| The start/stop key turns red, or **is already used by another program** | Another program owns that key. Click the key box and pick another one. |
| It stops right after you alt-tab, or the mouse jumps to the game | Switch the game to a windowed mode (step 3), or use **Focused only**. |
| Something else | Click **Open log** at the bottom of the window and share the log when reporting the problem. |

### Files

- `settings.json`: your preferences.
- `genshin_skip.log`: what happened during the last session (**Open log** opens it).

The `.exe` keeps them in `%APPDATA%\Genshin Skip`. From source, they are created
next to the script and ignored by git.

### Building the .exe

On Windows, from the repository folder:

```
py build.py
```

It installs PyInstaller (pinned in `requirements-build.txt`) into a local `.venv`
folder, so your own Python stays untouched, and writes `dist\GenshinSkip.exe`.
Releases are built the same way by GitHub Actions
([`release.yml`](.github/workflows/release.yml)) when a version tag such as `v1.0.0`
is pushed.

### Tests

From the repository folder:

```
py -m unittest discover -s tests -v
```

They only use hidden test windows and never touch the game.

[↑ Back to top](#genshin-skip)

---

## Português (Brasil)

### Risco de banimento

> [!WARNING]
> A HoYoverse proíbe este tipo de ferramenta, e usá-la pode levar à suspensão ou ao
> banimento da sua conta. Este projeto não tem vínculo com a HoYoverse. Use por sua
> conta e risco.

- Em novembro de 2025, a HoYoverse classificou "mouse macros and automation
  scripts" (macros de mouse e scripts de automação) como ferramentas de terceiros
  não autorizadas. Avisou que as punições podem incluir, entre outras, a suspensão
  da conta e a remoção de recompensas obtidas indevidamente, e disse que vai
  continuar melhorando os seus sistemas de detecção e punição
  ([aviso oficial no HoYoLAB](https://www.hoyolab.com/article/42217517); [notícia do iXBT.games](https://ixbt.games/en/news/2025/11/08/igrokam-genshin-impact-prigrozili-banom-i-udaleniem-nagrad-mihoyo-uzestocila-pravila-bezopasnosti.html)).
- Um comunicado anterior da HoYoverse inclui o banimento permanente de contas
  entre as punições, decididas conforme a gravidade e o número de violações
  ([reproduzido pela Animon Life](https://www.animonlifeofficial.com/genshin-impact-info/09qypaft79qenet1568um44avyx4bk)).
- Em janeiro de 2025, um jogador disse no TikTok que a conta dele foi banida por
  50 anos por usar um auto-clicker para pular diálogos. A HoYoverse não confirmou
  o caso ([Hardware.com.br](https://www.hardware.com.br/noticias/genshin-impact-jogador-leva-ban-de-50-anos-apos-pular-dialogos/amp/); [Mein-MMO](https://mein-mmo.de/en/player-reportedly-banned-for-50-years-for-wanting-to-skip-dialogues-in-genshin-impact,1217486)).
- A HoYoverse não divulga como detecta essas ferramentas. A ferramenta funcionar
  sem erro não quer dizer que passou despercebida: o banimento pode vir depois.

#### Como esta ferramenta conversa com o jogo

Tudo passa por funções padrão do Windows (chamadas pelo Python com `ctypes`), as
mesmas que qualquer programa usa para conversar com outra janela:

- **Comandos:** `PostMessageW` coloca `WM_LBUTTONDOWN`/`WM_LBUTTONUP` (um clique no
  centro da janela) e `WM_KEYDOWN`/`WM_KEYUP` (a tecla F) na fila de mensagens da
  janela do Genshin. No modo **Só com foco**, a tecla vai por `SendInput`, como
  uma tecla de um teclado de verdade.
- **Foco falso:** depois do alt-tab, manda `WM_ACTIVATEAPP`, `WM_ACTIVATE` e
  `WM_SETFOCUS` para a janela do Genshin, para o jogo continuar lendo esses
  comandos. O próprio Windows não muda qual janela está de fato na frente.
- **Mouse:** `GetClipCursor` e `ClipCursor` leem e liberam a área em que o jogo
  prende o cursor; é assim que a ferramenta sabe que o diálogo acabou.
- **Atalho:** `RegisterHotKey` pede ao Windows que avise quando a tecla de
  iniciar/parar é apertada.

Ela **não** mexe no jogo em si: não altera arquivos do jogo, não injeta código
(DLLs) no processo do jogo, não lê nem escreve na memória dele, não intercepta
funções dele e não mexe no tráfego de rede. Essas são as coisas que os sistemas
anticheat costumam procurar primeiro, então esta ferramenta fica menos exposta que
mods ou cheats.

**Isso não a torna segura.** O anticheat roda com privilégios altos e, em
princípio, ainda pode perceber:

- o ritmo: um clique e um F a cada ~0,2 s, num intervalo exato e regular, por
  minutos, com o jogo em segundo plano, não é como uma pessoa joga;
- que as mensagens postadas pulam o estado de entrada do próprio sistema: elas não
  atualizam o `GetAsyncKeyState` nem o raw input, e chegam enquanto o
  `GetForegroundWindow` diz que outra janela está na frente;
- que o `SendInput` marca os eventos como injetados (`LLKHF_INJECTED`);
- que este programa está rodando (o processo dele ou a janela "Genshin Skip").

A HoYoverse não diz quais dessas coisas verifica, se é que verifica alguma; então
parta do princípio de que ela consegue ver.

### Como funciona

- Encontra a janela do Genshin e manda cliques e teclas direto para ela, então o seu
  mouse e o seu teclado de verdade nunca são usados.
- O Genshin ignora comandos quando sabe que está sem foco. Depois do seu alt-tab, a
  ferramenta avisa só a janela do Genshin que ela voltou a ter foco ("foco falso").
  O foco de verdade nunca muda.
- Quando o diálogo acaba, o jogo tenta travar a câmera prendendo o mouse. A
  ferramenta solta o seu mouse, desfaz o foco falso e para sozinha.

### Requisitos

- Windows 10 ou 11 (os cantos arredondados da janela precisam do Windows 11).
- Mais nada para o `.exe`. Para rodar pelo código-fonte: Python 3.8 ou mais novo, do
  [python.org](https://www.python.org/downloads/windows/), sem nenhum pacote extra.

### Passo a passo

#### 1. Baixe a ferramenta

**Opção A: o `.exe` (recomendado).** Baixe o `GenshinSkip.exe` da
[versão mais recente](https://github.com/leoc0104/genshin-skip/releases/latest) e coloque em qualquer pasta. Não precisa de Python.

**Opção B: pelo código-fonte.**

1. Baixe o instalador para Windows no [python.org](https://www.python.org/downloads/windows/).
2. No instalador, marque **Add python.exe to PATH** e clique em **Install Now**.
   As opções padrão já incluem o Tkinter (a interface) e o inicializador `py`, que
   abre arquivos `.pyw`.
3. Clone o repositório, ou baixe como ZIP e extraia em qualquer pasta.

#### 2. Prepare o jogo

No Genshin, vá em **Configurações → Gráficos → Modo de exibição** e escolha uma
opção em janela ou janela sem bordas. Em tela cheia o jogo segura o mouse com mais
força, o que atrapalha quando você usa um segundo monitor.

#### 3. Abra a ferramenta

1. Dê dois cliques no `GenshinSkip.exe` (ou no `genshin_skip.pyw`, pelo código-fonte).
2. O Windows pede permissão de administrador: clique em **Sim**. O Genshin roda como
   administrador, então o Windows bloqueia comandos vindos de programas comuns.
3. A janela abre no monitor em que está o seu mouse. Arraste-a por qualquer área
   vazia; os botões redondos no canto superior direito minimizam e fecham.
4. Ela mostra **Genshin found** (**Genshin encontrado** em português) quando o jogo
   está aberto. Se você abrir o jogo depois, ele é detectado em poucos segundos.

Na primeira vez que você abrir o `.exe`, o Windows SmartScreen pode mostrar
**O Windows protegeu o computador**, porque o arquivo não é assinado com um
certificado pago. Clique em **Mais informações** → **Executar assim mesmo**.
Antivírus às vezes acusam por engano executáveis feitos com PyInstaller; o
código-fonte está todo aqui, e você mesmo pode gerar o `.exe` (veja
[Como gerar o .exe](#como-gerar-o-exe)).

Se o duplo clique no `genshin_skip.pyw` não abrir, clique com o botão direito no
arquivo → **Abrir com** → **Python**.

#### 4. Pule os diálogos

1. A interface abre em inglês; clique em **PT** no canto superior direito para mudar
   para português. A escolha fica salva.
2. Comece uma conversa com um NPC no Genshin.
3. Aperte **F8** (ou clique em **Iniciar**). O status muda para **Pulando diálogos…**.
4. Dê alt-tab e use o PC normalmente; o diálogo continua avançando sozinho.
5. Quando a conversa acaba, a ferramenta para sozinha e mostra
   **Parou sozinho: o diálogo acabou.** Aperte **F8** de novo no próximo diálogo.

Aperte **F8** a qualquer momento para parar.

#### 5. Personalize

| Opção | Como usar |
| --- | --- |
| **Modo** | **Segundo plano** continua pulando enquanto você usa outras janelas. **Só com foco** pausa sempre que o Genshin não é a janela ativa. |
| **Enviar** | O que cada envio manda: **Clique + F** (padrão), **Clique**, **F** ou **Espaço**. Se algum diálogo não avançar, tente outra opção. |
| **Intervalo** | Tempo entre envios. Use **−** / **+** ou a rodinha do mouse; menor é mais rápido. |
| **Tecla de iniciar / parar** | Clique no campo da tecla e aperte a nova tecla ou combinação (Ctrl, Alt e Shift funcionam). **Esc** cancela. |
| **EN / PT** | Idioma da interface, no canto superior direito. |

Tudo que você muda fica salvo para a próxima vez.

### Solução de problemas

| O que aparece | O que fazer |
| --- | --- |
| **Genshin não encontrado** | Abra o jogo. Ele é detectado automaticamente. |
| **Não consegui enviar. Abriu como administrador?** | Feche a ferramenta, abra de novo e aceite o pedido de administrador. |
| A tecla de iniciar/parar fica vermelha, ou aparece **já é usada por outro programa** | Outro programa usa essa tecla. Clique no campo da tecla e escolha outra. |
| Para logo depois do alt-tab, ou o mouse pula para o jogo | Coloque o jogo em modo janela (passo 3), ou use **Só com foco**. |
| Qualquer outra coisa | Clique em **Abrir log**, no rodapé da janela, e compartilhe o log ao relatar o problema. |

### Arquivos

- `settings.json`: suas preferências.
- `genshin_skip.log`: o que aconteceu na última sessão (**Abrir log** abre ele).

O `.exe` guarda os dois em `%APPDATA%\Genshin Skip`. Pelo código-fonte, eles são
criados ao lado do script e ignorados pelo git.

### Como gerar o .exe

No Windows, na pasta do repositório:

```
py build.py
```

Ele instala o PyInstaller (versão fixada no `requirements-build.txt`) numa pasta
`.venv` local, sem mexer no seu Python, e gera o `dist\GenshinSkip.exe`. As versões
publicadas são geradas do mesmo jeito pelo GitHub Actions
([`release.yml`](.github/workflows/release.yml)) quando uma tag de versão como
`v1.0.0` é enviada.

### Testes

Na pasta do repositório:

```
py -m unittest discover -s tests -v
```

Eles só usam janelas de teste ocultas e nunca mexem no jogo.

[↑ Voltar ao topo](#genshin-skip)
