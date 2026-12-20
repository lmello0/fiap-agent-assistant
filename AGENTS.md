# fiap-agent-assistant

Turns a student's own FIAP Pos-Tech course into local Markdown, then uses agent skills to tell the student what to study deeply, what to skim and which lessons to watch.

## Layout

- `src/fiap_extract/`: the extractor CLI (`uv run fiap-extract --help`). `parse.py` holds every assumption about the platform's HTML. When the platform changes, it breaks there first.
- `.claude/skills/`: agent skills, as plain Markdown that any agent can follow.
- **Data dir**: `data/`, or `$FIAP_DATA_DIR` when set. It holds the course content and the student's personal files. It is git-ignored and must stay out of commits, because the content is FIAP's property and the profile is personal.

```
<data>/content/fase-N/index.md                 syllabus: disciplines, lessons, video durations, links
<data>/content/fase-N/<NN-disciplina>/aula-NN-*.md   one lesson: frontmatter + e-book text + timestamped video transcripts
<data>/content/fase-N/tech-challenge.md        the graded phase project (60% of the phase grade)
<data>/manifest.json                           sync state; phase:N.last_change says when content last changed
<data>/profile.md                              student knowledge profile (written by interview-student)
<data>/guides/fase-N.md                        study guide (written by phase-guide)
<data>/plans/fase-N.order.yaml                 study order, deep-dive topics, TC milestones (written by study-plan, hand-editable)
<data>/plans/fase-N.md, .ics                   day-by-day checklist and calendar (written by `fiap-extract plan`)
```

Every lesson's e-book follows the same sections: `O QUE VEM POR AÍ?` (intro), `HANDS ON` (practice), `SAIBA MAIS` (the theory body), `MERCADO, CASES E TENDÊNCIAS`, `O QUE VOCÊ VIU NESTA AULA?` (recap, the cheapest way to learn what a lesson covers) and `REFERÊNCIAS`.

A phase is around 2–3 MB of text, too much for one context window. Work lesson by lesson, read `index.md` and the recap sections when you need an overview, and use grep to find things.

## Skills

Write every output for the student in **pt-BR**.

- `.claude/skills/interview-student/SKILL.md`: interview the student to build or update `profile.md` for a phase.
- `.claude/skills/phase-guide/SKILL.md`: write or refresh the study guide for a phase.
- `.claude/skills/ask-course/SKILL.md`: answer a question about the course content with citations to lessons and timestamps.
- `.claude/skills/study-plan/SKILL.md`: build or replan a day-by-day study plan from a guide, given minutes per day and/or a deadline. Dates and totals come from `fiap-extract plan`, never from mental arithmetic.

## Development

- Tests: `uv run pytest`. Fixtures are synthetic. Keep real course content out of `tests/`.
- The extractor reads only: it never submits forms, never opens a lesson's content page (`mod/conteudoshtml/view.php`) and waits `--delay` seconds between requests. Fetching the e-book page (`mod/conteudospdf/view.php`) and calling the video AJAX endpoints were tested on 2026-12-20 and left lesson progress unchanged.
- `pluginfile.php` answers 404 without a same-site `Referer`, so `get_bytes` sends one.
