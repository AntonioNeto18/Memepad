# Memepad

Memepad é um soundpad simples para desktop, feito em Python + Tkinter.

- Cadastre áudios (wav, mp3, ogg, flac, aiff). O app guarda só o caminho do arquivo e toca direto de onde ele estiver (nada é copiado)
- Cadastre vários áudios de uma vez: no "Procurar...", selecione vários arquivos com Ctrl/Shift + clique
- Associe atalhos globais (ex.: `alt+1`), que funcionam mesmo com o app minimizado
- Volume individual por áudio (0–200%)
- Escolha o dispositivo de saída, com um segundo dispositivo opcional ("Monitor") para você ouvir junto
- Mixe o seu microfone na saída principal, para falar e tocar áudios no mesmo "microfone" virtual
- Barra de progresso no rodapé mostrando o tempo do áudio que está tocando
- Atalho para parar tudo (padrão `alt+0`)

O `config.json` é local e fica fora do git: cada pessoa cadastra os próprios áudios.

## Como rodar

Requer Python 3.9+ (recomendado no Windows).

```bash
cd soundpad
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Gerar o executável

O build usa o PyInstaller e gera um único `Memepad.exe` com ícone e sem janela de console:

```bash
venv\Scripts\activate
pip install pyinstaller
pyinstaller --noconfirm Memepad.spec
```

O executável sai em `dist\Memepad.exe`. Feche o Memepad antes de gerar o build, senão o Windows não deixa sobrescrever o `.exe`.
Quando roda pelo executável, o `config.json` fica na mesma pasta do `.exe`.

## Fazer o áudio sair pelo microfone

O Windows não deixa um programa "falar" direto no seu microfone, então é preciso um cabo de áudio virtual:

1. Instale o **VB-Audio Virtual Cable** (gratuito): https://vb-audio.com/Cable/ e reinicie o PC.
2. No Memepad, em **Saída principal**, escolha `CABLE Input (VB-Audio Virtual Cable)`.
3. Em **Monitor**, escolha seus fones/caixas para você também ouvir.
4. Em **Microfone**, escolha o seu microfone real para a sua voz ir junto com os áudios.
5. No Discord / jogo / OBS, selecione `CABLE Output` como dispositivo de entrada (microfone).

Se mudar algum dispositivo (plugar um fone, instalar o cabo virtual), clique em **Atualizar lista**.

## Estrutura

```
soundpad/
├── main.py              # ponto de entrada
├── memepad/             # código do app
│   ├── gui.py           # interface Tkinter
│   ├── audio.py         # dispositivos, reprodução e repasse do microfone (sounddevice + soundfile)
│   ├── config.py        # leitura/gravação do config.json
│   └── hotkeys.py       # atalhos globais (keyboard)
├── assets/              # ícones do app (icon.ico, icon.png)
├── Memepad.spec         # configuração do build (PyInstaller)
├── requirements.txt
└── config.json          # cadastro e preferências (criado automaticamente, ignorado pelo git)
```
