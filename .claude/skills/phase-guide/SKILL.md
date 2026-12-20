---
name: phase-guide
description: Write or refresh the study guide for a course phase (guides/fase-N.md), triaging each lesson as deep-dive, skim or skip and saying which videos to watch. Use when the student asks what to study, which lessons to watch, or for a phase guide or summary.
---

Write `<data>/guides/fase-N.md`. It tells the student where to spend effort in phase N. Everything the student reads is in pt-BR.

**Priority order**, applied to every verdict: **Tech Challenge > market and interviews > the student's gaps**. Each verdict names its reason.

## 0. Preconditions

- `<data>/content/fase-N/` must exist. If it is missing, tell the student to run `uv run fiap-extract sync --fase N`.
- `<data>/profile.md` must have a `Fase N` section. If it is missing, offer to run `interview-student` first. If the student declines, assume level 1 for every topic and say so in the guide's TL;DR.
- **Freshness**: if the guide already exists, compare its `content_version` frontmatter with `phase:N.last_change` in `<data>/manifest.json`. Equal means the guide is current: say so and stop, unless the student asked for a rewrite.

## 1. Map the Tech Challenge

Read `tech-challenge.md` in full. Write the list of concrete requirements, one line each, into `<data>/guides/.work/fase-N/_tc.md`. Every later verdict checks against this list.

## 2. Analyse each lesson

Write one note per lesson to `<data>/guides/.work/fase-N/<NN-disciplina>/<lesson-file-name>`, mirroring the content tree (lesson file names repeat across disciplines). Skip any lesson whose note is newer than its content file, so the work can resume where it stopped. If your agent can run subagents, give each one a discipline. Each subagent reads the lesson files in full, along with `_tc.md` and the profile section.

A lesson note contains:

```markdown
# <lesson title>
- Cobre: <3–6 bullets of concepts actually taught>
- TC: <which _tc.md requirements this lesson serves, or "nenhum">
- Mercado: <how much interviews and the job ask for this, and why, in 1 line>
- Perfil: <matching topic(s) and level>
- Veredito: 🔴 aprofundar | 🟡 saber que existe | ⚪ pular — <reason>
- Assistir: sim | só trechos | só o PDF | não
- Trechos: <video N [hh:mm:ss–hh:mm:ss] what is there> (hands-on demos, content missing from the e-book)
- Tempo: <total video min> min total, <recommended min> min recomendado
- Além do curso: <1–3 concrete external references for 🔴 topics (official docs, a book chapter, a known article)>
```

How to decide:

- **🔴** when a TC requirement depends on the lesson and the student's level is 2 or lower, or when it is a market staple at level 1 or lower.
- **⚪** only when the student's level is 3 and no TC requirement depends on it, or when the lesson is vendor-specific and duplicated by another lesson (for example the same feature shown in Datadog and in New Relic: keep the one the TC or the market favours).
- Everything else is **🟡**.
- For **Assistir**, compare the transcripts with the e-book. Videos that repeat the PDF get "só o PDF". Live demos, troubleshooting and opinions the PDF lacks get "sim" or "só trechos", with the timestamps taken from the transcript markers.

Done when every lesson listed in `index.md` has a note.

## 3. Write the guide

Build the guide from the notes. Read only the notes in this step, not the lesson files.

```markdown
---
fase: N
content_version: <phase:N.last_change from manifest.json>
gerado_em: YYYY-MM-DD
---
# Guia de estudo — <phase label>

## TL;DR
<5 lines: what the phase teaches, where the effort goes, how many hours of video to watch vs. total>

| Vídeo | 1x | 1.25x | 1.5x | 2x |
|---|---|---|---|---|
| Recomendado | | | | |
| Total | | | | |

## Aulas
| Disciplina | Aula | Veredito | Motivo | Assistir |
|---|---|---|---|---|

## Aprofundar
### <topic>
Por quê · O que estudar (curso + além do curso) · Perguntas de entrevista (3)

## Mapa do Tech Challenge
| Requisito | Aulas que cobrem | Trechos de vídeo |

## Autoavaliação
<5–10 questions that let the student confirm the ⚪ verdicts are safe to skip>
```

Link every lesson to its content file with a path relative to the guide. Done when every lesson appears in the table and every TC requirement appears in the map. Finish by telling the student the watch time the guide saves (total video minus recommended video) and the recommended watch time at 1.25x, 1.5x and 2x (minutes divided by the speed).
