# fiap-agent-assistant

Extrai o conteúdo da **sua** Pos-Tech FIAP (texto dos e-books, transcrições dos vídeos e Tech Challenge) para Markdown local. Depois, usa agentes de IA para dizer **o que aprofundar, o que só passar o olho e quais aulas assistir**.

> ⚠️ **Projeto não oficial, sem afiliação com a FIAP.** Use só com a sua própria matrícula, para estudo pessoal. O conteúdo do curso pertence à FIAP: **não commite, não publique e não redistribua** nada da pasta `data/`, que já vem no `.gitignore`.

## Como funciona

```
fiap-extract sync  →  data/content/fase-N/*.md  →  skills do agente  →  data/guides/fase-N.md
                      (e-book + transcrições)      (entrevista, guia, dúvidas)
```

- Não baixa vídeo (as transcrições já vêm da própria plataforma). Se quiser os MP4 para assistir offline, use `--videos`.
- É idempotente: rodar de novo só reescreve o que mudou, e `data/manifest.json` guarda o estado.
- Só lê. Não envia formulários e não abre a página de conteúdo das aulas. Nos testes, o seu progresso de consumo não mudou.

## Instalação

Precisa do [uv](https://docs.astral.sh/uv/), que instala o Python sozinho, e de Chrome ou Edge instalado.

```bash
git clone https://github.com/lmello0/fiap-agent-assistant.git
cd fiap-agent-assistant
uv sync
```

## Uso

```bash
uv run fiap-extract login                      # abre o navegador; você loga normalmente
uv run fiap-extract phases --course "<URL do curso>"   # só na 1ª vez, ex.: https://on.fiap.com.br/local/conteudocurso/?courseid=12345
uv run fiap-extract sync --fase 3              # baixa e converte a fase 3
uv run fiap-extract sync --all                 # todas as fases liberadas
uv run fiap-extract plan --fase 3 --minutos-dia 60 --ate 2027-01-15 --velocidade 1.5   # plano de estudos (depois do guia)
```

- Se a sessão expirar, rode `login` de novo.
- Se o login automático não funcionar, exporte os cookies de `on.fiap.com.br` do seu navegador em JSON (com uma extensão de exportar cookies, por exemplo) e rode `uv run fiap-extract import-cookies cookies.json`.
- Para guardar os dados em outro lugar (no seu vault do Obsidian, por exemplo), use `--data-dir` ou a variável de ambiente `FIAP_DATA_DIR`.

### Saída

```
data/content/fase-3/
  index.md                              ementa: disciplinas, aulas, duração dos vídeos
  tech-challenge.md                     enunciado do Tech Challenge
  01-monitoramento-e-acesso/
    aula-01-introducao-a-observabilidade.md   frontmatter + texto do e-book + transcrições com [hh:mm:ss]
```

## Usando com o seu agente

O repo traz as skills em `.claude/skills/` e um `AGENTS.md`. O Claude Code reconhece as skills nativamente. Cursor, Codex e outros agentes leem o `AGENTS.md`.

| Skill | Para quê |
|---|---|
| `interview-student` | Entrevista técnica sobre os tópicos da fase e gera `data/profile.md` (nível 0–3 por tópico, com evidência) |
| `phase-guide` | Gera `data/guides/fase-N.md`: veredito por aula (🔴 aprofundar / 🟡 saber que existe / ⚪ pular), trechos de vídeo que valem a pena, mapa do Tech Challenge e autoavaliação |
| `ask-course` | Responde dúvidas citando a aula e o timestamp do vídeo |
| `study-plan` | Monta o plano dia a dia (`data/plans/fase-N.md` + `.ics`) com o tempo por dia e/ou a data-limite, considerando a velocidade dos vídeos (1x, 1.25x, 1.5x, 2x); replaneja a partir das caixas marcadas |

Fluxo sugerido: `sync` → `interview-student` → `phase-guide` → `study-plan` → `ask-course` sempre que precisar.

A prioridade dos vereditos é **Tech Challenge > mercado e entrevistas > suas lacunas**.

## Desenvolvimento

```bash
uv run pytest
```

Todo o conhecimento sobre o HTML da plataforma fica em `src/fiap_extract/parse.py`. Se a FIAP mudar o layout, é lá que quebra. Use só fixtures sintéticas nos testes, nunca conteúdo real.

## Licença

MIT. Vale para o código, não para o conteúdo da FIAP.
