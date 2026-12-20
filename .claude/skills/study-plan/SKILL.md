---
name: study-plan
description: Build or replan a day-by-day study plan (plans/fase-N.md + .ics) from a phase guide, fitting the student's minutes per day and/or deadline. Use when the student asks for a study plan, a schedule, how long they need per day, or how to fit the phase before a date.
---

Turn the phase guide into a calendar. You decide the **order**, which is judgment. `fiap-extract plan` does the **arithmetic**: estimates, calendar, cuts, files. Never compute dates or totals yourself. Speak pt-BR.

## 1. Preconditions

- Every phase in the request needs `<data>/guides/fase-N.md` and its notes in `<data>/guides/.work/fase-N/`. If they are missing, offer `phase-guide` first.
- **Replan**: if `<data>/plans/fase-N.md` exists, this is a replan. The command reads the `[x]` boxes, drops what is done and schedules the rest from today. Read its frontmatter `comando` to reuse the previous parameters, and ask only what changed.

## 2. Collect the parameters

Ask in one round, showing the defaults:

- **Pace**: minutes per day (`--minutos-dia`), a deadline (`--ate AAAA-MM-DD`) or both. Both means "check it fits".
- **Days**: weekdays (`--dias`, default `seg,ter,qua,qui,sex`); dates off (`--excecoes`, for example trips and holidays the student will spend away). National holidays are skipped automatically.
- **Video speed** (`--velocidade 1|1.25|1.5|2`, default `1`). It shortens only the video items; reading, deep-dives and timestamps stay the same.
- **Calendar time** for the `.ics` (`--hora HH:MM`). Without it, events are all-day.

## 3. Write the order file

Write `<data>/plans/fase-N.order.yaml` from the guide, `_tc.md` and the `Fase N` section of `profile.md`. If the file exists, keep the student's manual edits.

```yaml
fase: 3
tc_entrega: 2027-01-19            # from tech-challenge.md / _tc.md
aulas:                            # study order, paths relative to content/fase-N/
  - 03-desenvolvimento-serverless/aula-04-...md
  - path: 02-api-gateway/aula-04-conhecendo-o-kong.md
    veredito: ⚪                   # override when a group decision makes a lesson moot
aprofundar:                       # one entry per topic of the guide's "Aprofundar" section
  - titulo: Rede AWS para Lambda e EKS
    depois_de: 03-desenvolvimento-serverless/aula-04-...md   # the last lesson the topic builds on
marcos:                           # TC checkpoints: "everything above is needed before building X"
  - titulo: Pronto para codar a Lambda de autenticação (TC2–TC5)
    depois_de: 03-desenvolvimento-serverless/aula-06-...md
```

How to order:

- Follow the **TC build sequence**: what the group implements first is studied first. A typical sequence is conceptual base → cloud network → serverless/auth → gateway → instrumentation/OTel → APM agent → logs and traces → dashboards and alerts.
- Inside that sequence, put each lesson's prerequisites before it.
- Put the 🟡 lessons after all the 🔴 ones; the command cuts them first when time is short.
- Respect the group decisions recorded in the profile. For example, with the gateway or APM undecided, keep the guide's recommendation and set the other vendor's lessons to ⚪ only if the student confirms.
- Add a **marco** before each TC block (auth, infra, observability, dashboards). Each marco names the TC requirements it unlocks.

Lessons left out of `aulas` are appended at the end, by verdict.

## 4. Run

```
uv run fiap-extract plan --fase N [--fase M] <parameters> --json
```

- With `"status": "ok"`, go to step 5.
- With exit code 3 and `"status": "nao_cabe"`, the 🔴 lessons do not fit even with every 🟡 cut. Present the three options from the JSON in one short list: **a**) the minutes per day needed, **b**) the new end date at the current pace, **c**) cutting the external deep-dives (and whether that alone fits). If the speed is below 2x, mention that a faster `--velocidade` is a fourth way out, and test it by running again before promising it fits. Then run again with `--opcao a|b|c` or the new speed.

## 5. Report

Tell the student, in a few lines:

- the end date, the daily load, the video speed and how many study days;
- the slack until the TC delivery, highlighting it when it is under a week;
- what was cut, if anything, and the warnings about TC requirements that depend on phases without a guide (suggest `sync` + `phase-guide` for those phases);
- where the files are: `plans/fase-N.md` (checklist, opens in Obsidian) and `plans/fase-N.ics` (import into Google Calendar or Outlook; re-importing replaces the events of the same days);
- how to replan: tick `[x]` as they go and ask for the plan again; only what is left gets rescheduled, starting today.
