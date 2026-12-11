# ata_producao

Gera a ata mensal da reunião do Colegiado do PPGCTA a partir destes arquivos:

- o **vídeo** da reunião (gravação do Google Meet);
- a **pauta** do mês (`.docx`, `.md` ou `.txt`);
- a **ata do mês anterior** (`.docx`), usada como modelo de estilo e formatação;
- *(opcional, recomendado)* a **lista de participação** que o Meet exporta junto com a
  gravação (`... - Participação.xlsx` ou `.csv`): passa a ser a fonte da lista de presentes.

O áudio é transcrito localmente com [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
A redação é feita pelo Claude (`claude -p`). O resultado é um `.docx` com o mesmo
cabeçalho, rodapé e assinatura do modelo.

## Uso

Coloque esta pasta (`gerador_ata/`) dentro da pasta onde ficam os vídeos, as pautas e as atas:

```
ata/
├── gerador_ata/                                  ← este repositório
├── Reunião ... 2026_11_06 09_53 GMT-03_00 - Recording.mp4
├── 11 - Pauta PPGCTA - Novembro 2026.md
└── 10 - ATA REUNIÃO PPGCTA - OUTUBRO 2026.docx
```

```bash
./gerador_ata/gerar_ata.sh --verificar   # só mostra o que detectou (vídeo, pauta, modelo, saída)
./gerador_ata/gerar_ata.sh               # gera a ata
./gerador_ata/gerar_ata.sh --help        # todas as opções
```

Para acompanhar o andamento (quanto falta), rode em outra janela do terminal
(Ctrl+C fecha só a tela, sem interromper a geração):

```bash
./gerador_ata/acompanhar.sh
```

O programa detecta os arquivos sozinho. Ele procura na pasta da ata, nas pastas de
`--buscar-em` / `$ATA_PASTAS` (separadas por `:`), em `gerador_ata/cache/` e em `~/Downloads`
— dá para gerar direto do que foi baixado do Meet e do e-mail, sem mover nada:

- **vídeo:** o de data mais recente no nome;
- **participação:** a lista do Meet com a mesma data do vídeo (se houver);
- **pauta:** a do mês do vídeo;
- **modelo:** a ata mais recente de um mês anterior;
- **saída:** `NN - ATA REUNIÃO PPGCTA - <MÊS> <ANO>.docx`, na pasta da ata.

Ele também avisa sobre erros comuns da pauta copiada do mês anterior: mês errado no título,
na data da convocação ("realizar-se no dia 04 de novembro") ou na ata em apreciação.

Ao lado da ata, são gerados dois arquivos:

- `*.ATENCAO.md`: pontos para o secretário revisar;
- `*.transcricao.txt`: a transcrição com horários.

A transcrição e o rascunho ficam em cache em `cache/`. Se você corrigir a pauta e
rodar de novo, ele não transcreve outra vez; se a transcrição cair no meio, ela retoma do
último bloco de 10 min.

A transcrição se ajusta à máquina: usa todos os núcleos e escolhe o tamanho do lote pela RAM
livre. Variáveis para forçar: `ATA_LOTE` (lote; `0` = sequencial), `ATA_MODELO` (modelo
faster-whisper), `ATA_MODELO_CLAUDE` (modelo da redação), `FFMPEG` (caminho do ffmpeg).

## Instalação

```bash
python3 -m venv ~/.local/tools/ataenv            # ou: python3 -m venv gerador_ata/.venv
~/.local/tools/ataenv/bin/pip install -r requirements.txt
cp roster.exemplo.json roster.json   # e preencha com os nomes do colegiado
```

Também é preciso:

- o `ffmpeg`;
- o [Claude Code](https://claude.com/claude-code) (`claude`) no `PATH`, já autenticado.

`gerar_ata.sh` usa o primeiro Python que existir: `$ATA_PYTHON`, `~/.local/tools/ataenv`,
`gerador_ata/.venv` ou o `python3` do sistema. O `ffmpeg` vem de `$FFMPEG`,
`~/.local/tools/bin/ffmpeg` ou do `PATH`.

`roster.json` lista os docentes e discentes e serve para corrigir os nomes mal
transcritos. Ele **não é versionado** porque tem dados pessoais. Sem ele, o programa ainda
roda se houver a lista de participação do Meet (os nomes são conferidos por ela e pela
ata-modelo), mas avisa.

## Arquivos

| Arquivo | Função |
|---|---|
| `gerar_ata.sh` | atalho que ativa o ambiente e grava o log em `cache/ultimo_log.txt` |
| `acompanhar.sh` | mostra o andamento (etapa, % da transcrição, tempo restante), atualizando sozinho |
| `gerar_ata.py` | fluxo principal: transcrição → redação → `.docx` |
| `entradas.py` | detecção automática dos arquivos (várias pastas), leitura da lista do Meet e verificações da pauta |
| `transcribe.py` | extração de áudio + transcrição em blocos de 10 min, com checkpoint |
| `prompt_template.py` | prompt e JSON Schema da redação |
| `docx_utils.py` | leitura de `.docx`/`.md` e montagem da nova ata a partir do modelo |
| `roster.exemplo.json` | modelo da lista de nomes (`roster.json`) |
