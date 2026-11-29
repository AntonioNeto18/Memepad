# Memepad

Memepad: soundpad simples para desktop feito em Python + Tkinter.

- Cadastre áudios (wav, mp3, ogg, flac, aiff) — eles são copiados para a pasta `audios/`
- Associe atalhos globais (ex.: `alt+1`), que funcionam mesmo com o app minimizado
- Volume individual por áudio (0–200%)
- Escolha o dispositivo de saída, com um segundo dispositivo opcional ("Monitor") para você ouvir junto
- Atalho para parar tudo (padrão `alt+0`)

A pasta `audios/` e o `config.json` são locais e ficam fora do git: cada pessoa cadastra os próprios áudios.

## Como rodar

Requer Python 3.9+ (Windows recomendado).

```bash
cd soundpad
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Fazer o áudio sair pelo microfone

O Windows não deixa um programa "falar" direto no seu microfone, então é preciso um cabo de áudio virtual:

1. Instale o **VB-Audio Virtual Cable** (gratuito): https://vb-audio.com/Cable/ e reinicie o PC.
2. No Memepad, em **Saída principal**, escolha `CABLE Input (VB-Audio Virtual Cable)`.
3. Em **Monitor**, escolha seus fones/caixas para você também ouvir.
4. No Discord / jogo / OBS, selecione `CABLE Output` como dispositivo de entrada (microfone).

Para falar **e** tocar áudios ao mesmo tempo no mesmo "microfone", ative em
*Configurações de Som → Gravação → seu microfone real → Propriedades → Escutar → "Escutar este dispositivo"*
com reprodução em `CABLE Input`. Assim sua voz e os áudios chegam juntos no `CABLE Output`.

## Estrutura

```
soundpad/
├── main.py              # ponto de entrada
├── requirements.txt
├── audios/              # seus áudios (criada automaticamente, ignorada pelo git)
├── config.json          # cadastro e preferências (criado automaticamente, ignorado pelo git)
└── soundpad/
    ├── audio.py         # dispositivos e reprodução (sounddevice + soundfile)
    ├── config.py        # leitura/gravação do config.json e da pasta audios
    ├── hotkeys.py       # atalhos globais (keyboard)
    └── gui.py           # interface Tkinter
```
