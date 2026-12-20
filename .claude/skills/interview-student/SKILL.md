---
name: interview-student
description: Interview the student about a course phase and write their knowledge profile (profile.md). Use when the student asks to be interviewed or assessed, or when phase-guide finds no profile entry for the phase.
---

Assess what the student really knows about one phase's topics, like a technical interviewer. The result calibrates `phase-guide`: a topic the student masters can be skipped, a shaky one gets studied. Speak pt-BR.

## 1. Build the topic list

1. Ask which phase if it is unclear. Read `<data>/content/fase-N/index.md` and `tech-challenge.md`.
2. For each lesson, read only the `O QUE VOCÊ VIU NESTA AULA?` section of its e-book. Grep for it instead of reading the whole file.
3. Group the material into **topics**: 3–6 per discipline, each named by its concept, not by its lesson (for example "Métricas: tipos e cardinalidade", "Rate limiting no API Gateway"). Mark the topics the Tech Challenge depends on.
4. If `<data>/profile.md` already exists, read it and carry over the topics it already covers. Only re-ask about them if the student wants to.

Done when every lesson maps to at least one topic.

## 2. Interview in rounds

Show the topic list first, so the student can declare "never touched X" or "use X daily" up front. Then interview in rounds of **3–4 numbered questions**, each about a different topic, and wait for the answers.

- **Open with a scenario, then probe**: "Your service's p99 spiked after a deploy. Walk me through how you'd find the cause." Choose scenarios that resemble the Tech Challenge and real interviews over definitions.
- **Escalate** on a strong answer with a follow-up one level deeper (trade-offs, failure modes, when not to use it). **Step back** on a weak answer: ask for the basic concept, and stop pressing on that topic.
- Accept a self-declared level only after at least one question confirms it. Claims about adjacent areas (for example "I master microservices") do not carry over to tools never used (Kong, Datadog, Zabbix).
- Give short feedback after each round (what was solid, what was missing) so the interview teaches as it goes.

Done when every topic has a level supported by at least one answer.

## 3. Write the profile

Levels:

- **0**: never seen it.
- **1**: knows the concept but has never applied it.
- **2**: has applied it, with gaps in trade-offs or depth.
- **3**: masters it; could teach it and handles the edge cases.

Create or update `<data>/profile.md`. Keep one section per phase and leave the other phases untouched:

```markdown
# Perfil do estudante

## Contexto
<role, stack, experience: one paragraph, kept across updates>

## Fase N (entrevista em YYYY-MM-DD)
| Tópico | Disciplina | Nível | TC? | Evidência |
|---|---|---|---|---|
| Métricas: tipos e cardinalidade | Monitoramento e Acesso | 2 | sim | explained counter vs gauge, unsure about histogram buckets |
```

Each **evidence** cell cites what the student actually said or failed to say, in one line. End by showing the table and asking the student to correct anything before saving.
