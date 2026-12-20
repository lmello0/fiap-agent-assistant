"""Study plan: estimate study time from guide notes and lay it out on a calendar.

Inputs (all under the data dir):
- guides/.work/fase-N/<disciplina>/aula-*.md   lesson notes written by the phase-guide skill
- content/fase-N/...                           lesson content (word counts, page markers)
- guides/fase-N.md                             the guide (TC map, for cross-phase warnings)
- plans/fase-N.order.yaml                      optional study order written by the study-plan skill
Outputs: plans/<name>.md (checklist per day) and plans/<name>.ics.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

VERDICTS = ("🔴", "🟡", "⚪")
WEEKDAYS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "sáb": 5, "dom": 6}
WEEKDAY_LABEL = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
RECAP = re.compile(r"\nO QUE VOC. VIU NESTA AULA\?\n(.*?)\nREFER.NCIAS\n", re.S)
PAGE = re.compile(r"<!-- p(\d+) -->")
DONE_LINE = re.compile(r"^- \[[xX]\] (.*?)<!-- id:(\S+) -->\s*$")
MINUTES_IN_LINE = re.compile(r"\((\d+) min\)")
SPEED_IN_LINE = re.compile(r"— vídeo a ([\d.]+)x:")
SPEEDS = (1.0, 1.25, 1.5, 2.0)


class Infeasible(Exception):
    def __init__(self, options: dict):
        super().__init__("plan does not fit")
        self.options = options


# ---------------------------------------------------------------- inputs


@dataclass
class Lesson:
    fase: int
    path: str  # relative to content/fase-N/
    title: str
    discipline: str
    verdict: str
    video_min: int
    assistir: str
    trechos: str
    words: int
    recap_words: int
    pages: int
    course_index: int


def _field(text: str, name: str) -> str:
    m = re.search(rf"^- {name}:\s*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def _frontmatter(text: str, key: str) -> str:
    m = re.search(rf'^{key}:\s*"?(.*?)"?\s*$', text, re.M)
    return m.group(1) if m else ""


def _section(text: str, start: str, end: str) -> str:
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start))
    return text[i + len(start): j if j >= 0 else None]


def load_lessons(data_dir: Path, fase: int) -> list[Lesson]:
    notes_dir = data_dir / "guides" / ".work" / f"fase-{fase}"
    content_dir = data_dir / "content" / f"fase-{fase}"
    lessons: list[Lesson] = []
    for i, note in enumerate(sorted(notes_dir.glob("*/aula-*.md"))):
        rel = note.relative_to(notes_dir).as_posix()
        n = note.read_text(encoding="utf-8")
        content_file = content_dir / rel
        c = content_file.read_text(encoding="utf-8") if content_file.exists() else ""
        verdict = next((ch for ch in _field(n, "Veredito") if ch in VERDICTS), "🟡")
        tempo = re.search(r"(\d+)\s*min total,\s*(\d+)\s*min recomendado", _field(n, "Tempo"))
        ebook = _section(c, "## E-book", "\n## Transcri")
        ebook = ebook.split("\n", 1)[1] if "\n" in ebook else ""  # drop the heading's remainder
        recap = RECAP.search(c)
        title_m = re.search(r"^# (.+)$", n, re.M)
        lessons.append(Lesson(
            fase=fase,
            path=rel,
            title=_frontmatter(c, "titulo") or (title_m.group(1).strip() if title_m else rel),
            discipline=_frontmatter(c, "disciplina") or rel.split("/")[0],
            verdict=verdict,
            video_min=int(tempo.group(2)) if tempo else 0,
            assistir=_field(n, "Assistir"),
            trechos=_field(n, "Trechos"),
            words=len(PAGE.sub("", ebook).split()),
            recap_words=len(recap.group(1).split()) if recap else 0,
            pages=len(PAGE.findall(ebook)),
            course_index=i,
        ))
    if not lessons:
        raise FileNotFoundError(f"Sem notas em {notes_dir}. Rode a skill phase-guide para a fase {fase}.")
    return lessons


def load_order(data_dir: Path, fase: int) -> dict:
    p = data_dir / "plans" / f"fase-{fase}.order.yaml"
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def cross_phase_warnings(data_dir: Path, fases: list[int]) -> list[str]:
    """TC requirements the guide attributes to phases that have no guide."""
    warnings = []
    for fase in fases:
        guide = data_dir / "guides" / f"fase-{fase}.md"
        if not guide.exists():
            continue
        for line in guide.read_text(encoding="utf-8").splitlines():
            if not line.startswith("| TC"):
                continue
            others: set[int] = set()
            for a, b in re.findall(r"fases?\s+(\d)(?:\s*[–-]\s*(\d))?", line):
                others |= set(range(int(a), int(b or a) + 1))
            missing = sorted(o for o in others if o not in fases and not (data_dir / "guides" / f"fase-{o}.md").exists())
            if missing:
                req = line.split("|")[1].strip()
                warnings.append(f"{req}: depende da(s) fase(s) {', '.join(map(str, missing))}, que ainda não têm guia")
    return warnings


# ---------------------------------------------------------------- items


@dataclass
class Item:
    id: str
    kind: str  # video | ebook | aprof | review | marco
    minutes: int
    label: str
    verdict: str = ""
    link: str = ""
    detail: str = ""
    cuttable: str = ""  # "" | "yellow" | "aprof"
    speed: float = 1.0  # video playback speed already applied to `minutes`


def _lesson_link(fase: int, path: str) -> str:
    return f"../content/fase-{fase}/{path}"


def build_items(lessons: list[Lesson], order: dict, wpm: int, aprof_min: int,
                done_minutes: dict[str, float] | None = None, speed: float = 1.0) -> list[Item]:
    """`speed` is the video playback speed. `done_minutes` is measured at 1x for videos."""
    fase = lessons[0].fase
    by_path = {l.path: l for l in lessons}
    done_minutes = done_minutes or {}

    ordered: list[Lesson] = []
    for entry in order.get("aulas") or []:
        path = entry if isinstance(entry, str) else entry.get("path", "")
        lesson = by_path.get(path)
        if lesson is None or lesson in ordered:
            continue
        if isinstance(entry, dict) and entry.get("veredito") in VERDICTS:
            lesson = replace(lesson, verdict=entry["veredito"])
            by_path[path] = lesson
        ordered.append(lesson)
    listed = {l.path for l in ordered}
    rest = [l for l in lessons if l.path not in listed]
    ordered += sorted(rest, key=lambda l: (VERDICTS.index(l.verdict), l.course_index))

    after: dict[str, list[Item]] = {}
    tail: list[Item] = []
    for t in order.get("aprofundar") or []:
        item = Item(f"{fase}:aprof:{_slug(t['titulo'])}", "aprof", int(t.get("minutos") or aprof_min),
                    f"Aprofundar: {t['titulo']}", "🔴", f"../guides/fase-{fase}.md", "referências na seção Aprofundar do guia",
                    "aprof")
        (after.setdefault(t["depois_de"], []) if t.get("depois_de") in by_path else tail).append(item)
    for m in order.get("marcos") or []:
        item = Item(f"{fase}:marco:{_slug(m['titulo'])}", "marco", 0, m["titulo"])
        (after.setdefault(m["depois_de"], []) if m.get("depois_de") in by_path else tail).append(item)

    items: list[Item] = []
    for l in ordered:
        if l.verdict == "⚪":
            continue
        link = _lesson_link(fase, l.path)
        cut = "yellow" if l.verdict == "🟡" else ""
        if l.video_min > 0:
            trechos = re.sub(r"\s*Obs\.:.*$", "", l.trechos).strip().rstrip(".")
            detail = "completos" if l.assistir.startswith("sim") else (trechos or "trechos indicados na nota")
            items.append(Item(f"{fase}:{l.path}:video", "video", l.video_min, l.title, l.verdict, link, detail, cut))
        if l.verdict == "🔴":
            mins, detail = math.ceil(l.words / wpm), f"completo ({l.pages} p.)"
        else:
            mins, detail = max(5, math.ceil(l.recap_words / wpm)), "só o resumo “O que você viu nesta aula?”"
        if l.words or l.recap_words or l.verdict == "🟡":
            items.append(Item(f"{fase}:{l.path}:ebook", "ebook", max(mins, 5), l.title, l.verdict, link, detail, cut))
        items += after.get(l.path, [])
    items += tail

    out = []
    for it in items:
        if it.kind == "marco":
            out.append(it)
            continue
        left = it.minutes - done_minutes.get(it.id, 0)
        if left <= 0:
            continue
        detail = f"{it.detail} — restante" if left < it.minutes else it.detail
        minutes = math.ceil(left / speed) if it.kind == "video" else math.ceil(left)
        out.append(replace(it, minutes=minutes, detail=detail,
                           speed=speed if it.kind == "video" else 1.0))
    return out


def _slug(value: str) -> str:
    from .text import slugify
    return slugify(value, 40)


def split_large(items: list[Item], budget: int) -> list[Item]:
    """Split items longer than one day into parts (pages for e-books, trechos for videos)."""
    out: list[Item] = []
    for it in items:
        if it.minutes <= budget or it.kind in ("marco", "review"):
            out.append(it)
            continue
        n = math.ceil(it.minutes / budget)
        base, extra = divmod(it.minutes, n)
        pages = re.search(r"\((\d+) p\.\)", it.detail)
        trechos = [t.strip() for t in it.detail.split(";")] if it.kind == "video" and ";" in it.detail else []
        for k in range(n):
            if pages:
                total = int(pages.group(1))
                a, b = k * total // n + 1, (k + 1) * total // n
                detail = f"páginas {a}–{b}"
            elif trechos:
                chunk = trechos[k * len(trechos) // n:(k + 1) * len(trechos) // n]
                detail = "; ".join(chunk) or f"parte {k + 1}/{n}"
            else:
                detail = f"{it.detail} — parte {k + 1}/{n}"
            out.append(replace(it, id=f"{it.id}:{k + 1}/{n}", minutes=base + (1 if k < extra else 0), detail=detail))
    return out


# ---------------------------------------------------------------- calendar


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def holidays(year: int) -> set[date]:
    fixed = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)}
    e = easter(year)
    return {date(year, m, d) for m, d in fixed} | {e - timedelta(days=48), e - timedelta(days=47), e - timedelta(days=2)}


@dataclass
class Calendar:
    weekdays: set[int]
    exceptions: set[date] = field(default_factory=set)
    skip_holidays: bool = True

    def available(self, d: date) -> bool:
        return (d.weekday() in self.weekdays and d not in self.exceptions
                and not (self.skip_holidays and d in holidays(d.year)))

    def days_from(self, start: date):
        d = start
        while True:
            if self.available(d):
                yield d
            d += timedelta(days=1)

    def count(self, start: date, end: date) -> int:
        return sum(1 for i in range((end - start).days + 1) if self.available(start + timedelta(days=i)))

    def last_of_week(self, d: date) -> bool:
        nxt = d + timedelta(days=1)
        while not self.available(nxt):
            nxt += timedelta(days=1)
        return nxt.isocalendar()[:2] != d.isocalendar()[:2]


def parse_weekdays(value: str | None) -> set[int]:
    if not value:
        return {0, 1, 2, 3, 4}
    days = set()
    for token in value.lower().replace(" ", "").split(","):
        if token not in WEEKDAYS:
            raise ValueError(f"Dia inválido: {token!r}. Use seg,ter,qua,qui,sex,sab,dom.")
        days.add(WEEKDAYS[token])
    return days


# ---------------------------------------------------------------- scheduling


@dataclass
class Day:
    date: date
    items: list[Item]

    @property
    def minutes(self) -> int:
        return sum(i.minutes for i in self.items)


def schedule(items: list[Item], cal: Calendar, start: date, budget: int, review_pct: int) -> list[Day]:
    """Greedy, order-preserving fill. Items never split here (see split_large)."""
    queue = split_large(items, budget)
    total = sum(i.minutes for i in queue)
    final_review = max(20, round(total * review_pct / 100 / 4)) if review_pct and queue else 0
    final_review = min(final_review, budget)
    tolerance = max(5, budget // 10)
    days: list[Day] = []
    studied_this_week = 0
    for d in cal.days_from(start):
        if not queue:
            break
        cap = budget
        review = None
        if review_pct and cal.last_of_week(d) and studied_this_week:
            rmin = min(budget, max(15, round((studied_this_week + budget) * review_pct / 100)))
            review = Item(f"review:{d.isoformat()}", "review", rmin, "Revisão semanal", "🔁", "",
                          "perguntas de entrevista e de autoavaliação do guia sobre o que você estudou na semana")
            cap -= rmin
        day = Day(d, [])
        used = 0
        while queue:
            it = queue[0]
            if it.kind == "marco":
                day.items.append(queue.pop(0))
                continue
            if used + it.minutes <= cap + (tolerance if used else 0):
                day.items.append(queue.pop(0))
                used += it.minutes
            else:
                break
        if review:
            day.items.append(review)
        if day.items:
            days.append(day)
        studied_this_week = 0 if cal.last_of_week(d) else studied_this_week + used
    if final_review and days:
        last = days[-1]
        fr = Item("review:final", "review", final_review, "Revisão final", "🔁", "",
                  "refaça as autoavaliações do guia e as perguntas de entrevista dos tópicos 🔴")
        if last.minutes + final_review <= budget + tolerance:
            last.items.append(fr)
        else:
            nxt = next(cal.days_from(last.date + timedelta(days=1)))
            days.append(Day(nxt, [fr]))
    return days


@dataclass
class Result:
    days: list[Day]
    budget: int
    cut: list[str]
    mode: str
    deadline: date | None = None

    @property
    def end(self) -> date | None:
        return self.days[-1].date if self.days else None

    @property
    def total(self) -> int:
        return sum(d.minutes for d in self.days)


def _without(items: list[Item], kind: str) -> list[Item]:
    return [i for i in items if i.cuttable != kind]


def _min_budget(items, cal, start, deadline, review_pct, lo: int = 15) -> int:
    budget = lo
    while budget <= 24 * 60:
        days = schedule(items, cal, start, budget, review_pct)
        if not days or days[-1].date <= deadline:
            return budget
        budget += 5
    raise ValueError("Não cabe nem com 24h por dia.")


def plan(items: list[Item], cal: Calendar, start: date, review_pct: int,
         budget: int | None = None, deadline: date | None = None, option: str | None = None) -> Result:
    if budget is None and deadline is None:
        raise ValueError("Informe --minutos-dia, --ate ou os dois.")
    if deadline is not None and deadline < start:
        raise ValueError("A data-limite é anterior ao início.")
    if budget is not None and deadline is None:
        return Result(schedule(items, cal, start, budget, review_pct), budget, [], "minutos-dia")
    if budget is None:
        b = _min_budget(items, cal, start, deadline, review_pct)
        return Result(schedule(items, cal, start, b, review_pct), b, [], "data-limite", deadline)

    full = schedule(items, cal, start, budget, review_pct)
    if full and full[-1].date <= deadline:
        return Result(full, budget, [], "ambos", deadline)
    core = _without(items, "yellow")
    cut_yellow = sorted({i.label for i in items if i.cuttable == "yellow"})
    if option == "b":
        return Result(schedule(core, cal, start, budget, review_pct), budget, cut_yellow, "ambos/opção b", deadline)
    core_days = schedule(core, cal, start, budget, review_pct)
    if core_days and core_days[-1].date <= deadline and option is None:
        return Result(core_days, budget, cut_yellow, "ambos (🟡 cortados)", deadline)
    if option == "a":
        b = _min_budget(core, cal, start, deadline, review_pct, budget)
        return Result(schedule(core, cal, start, b, review_pct), b, cut_yellow, "ambos/opção a", deadline)
    lean = _without(core, "aprof")
    lean_days = schedule(lean, cal, start, budget, review_pct)
    if option == "c":
        return Result(lean_days, budget, cut_yellow + ["aprofundamentos externos"], "ambos/opção c", deadline)
    raise Infeasible({
        "minutos_dia": budget,
        "ate": deadline.isoformat(),
        "sem_amarelos_termina_em": core_days[-1].date.isoformat() if core_days else None,
        "a": {"descricao": "aumentar a carga diária", "minutos_dia": _min_budget(core, cal, start, deadline, review_pct, budget)},
        "b": {"descricao": "manter a carga e estender a data", "termina_em": core_days[-1].date.isoformat() if core_days else None},
        "c": {"descricao": "cortar os aprofundamentos externos",
              "termina_em": lean_days[-1].date.isoformat() if lean_days else None,
              "cabe": bool(lean_days) and lean_days[-1].date <= deadline},
    })


# ---------------------------------------------------------------- replanning


def read_done(plan_md: Path) -> tuple[dict[str, float], list[str]]:
    """Minutes already done per base item id (videos at 1x), plus the done lines to keep as history."""
    if not plan_md.exists():
        return {}, []
    done: dict[str, float] = {}
    history: list[str] = []
    for line in plan_md.read_text(encoding="utf-8").splitlines():
        m = DONE_LINE.match(line.strip())
        if not m:
            continue
        item_id = m.group(2)
        history.append(line.strip())
        if item_id.startswith("review:") or ":marco:" in item_id:
            continue
        base = re.sub(r":\d+/\d+$", "", item_id)
        mins = MINUTES_IN_LINE.search(m.group(1))
        speed = SPEED_IN_LINE.search(m.group(1))
        watched = int(mins.group(1)) * float(speed.group(1) if speed else 1) if mins else 10 ** 6
        done[base] = done.get(base, 0) + watched
    return done, list(dict.fromkeys(history))


# ---------------------------------------------------------------- rendering


def _fmt(mins: int) -> str:
    h, m = divmod(mins, 60)
    return f"{h}h{m:02d}" if h else f"{m} min"


def _item_line(it: Item) -> str:
    if it.kind == "marco":
        return f"- 🏁 **Marco:** {it.label}"
    name = f"[{it.label}]({it.link})" if it.link else it.label
    kind = {"video": "vídeo", "ebook": "e-book", "aprof": "", "review": ""}[it.kind]
    if it.speed != 1:
        kind = f"{kind} a {it.speed:g}x"
    what = f"{kind}: {it.detail}" if kind else it.detail
    return f"- [ ] {it.verdict} {name} — {what} ({it.minutes} min) <!-- id:{it.id} -->"


def render_md(res: Result, fases: list[int], start: date, tc_due: date | None, warnings: list[str],
              history: list[str], command: str, speed: float = 1.0) -> str:
    end = res.end
    slack = (tc_due - end).days if (tc_due and end) else None
    lines = [
        "---",
        f"fases: [{', '.join(map(str, fases))}]",
        f"modo: {res.mode}",
        f"minutos_dia: {res.budget}",
        f"velocidade_video: {speed:g}",
        f"inicio: {start.isoformat()}",
        f"fim: {end.isoformat() if end else ''}",
        f"gerado_em: {date.today().isoformat()}",
        f'comando: "{command}"',
        "---",
        f"# Plano de estudos — Fase {', '.join(map(str, fases))}",
        "",
        f"- **Carga:** {res.budget} min por dia de estudo · **{len(res.days)} dias** · total {_fmt(res.total)}",
        f"- **Velocidade dos vídeos:** {speed:g}x",
        f"- **Período:** {start.strftime('%d/%m/%Y')} → {end.strftime('%d/%m/%Y') if end else '—'}",
    ]
    if tc_due:
        lines.append(f"- **Entrega do Tech Challenge:** {tc_due.strftime('%d/%m/%Y')} — folga de {slack} dia(s)")
        if slack is not None and slack < 7:
            lines.append("- ⚠️ O estudo termina a menos de uma semana da entrega do TC (ou depois dela). "
                         "Considere aumentar a carga ou cortar 🟡.")
    if res.deadline and end and end > res.deadline:
        lines.append(f"- ⚠️ Termina depois da data-limite pedida ({res.deadline.strftime('%d/%m/%Y')}).")
    if res.cut:
        lines.append(f"- **Cortado para caber:** {', '.join(res.cut)}")
    for w in warnings:
        lines.append(f"- ⚠️ {w}")
    lines += [
        "",
        "Marque `[x]` no que concluir. Para replanejar a partir de hoje, rode a skill `study-plan` de novo "
        f"(ou `{command}`).",
        "",
    ]
    for day in res.days:
        lines += [f"## {WEEKDAY_LABEL[day.date.weekday()]} {day.date.strftime('%d/%m')} — {_fmt(day.minutes)}", ""]
        lines += [_item_line(it) for it in day.items]
        lines.append("")
    if history:
        lines += ["## Concluído", "", *history, ""]
    return "\n".join(lines)


def _ics_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not parts else 74):
            parts.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    parts.append(cur.decode("utf-8"))
    return "\r\n ".join(parts)


def render_ics(res: Result, fases: list[int], hour: str | None) -> str:
    tag = "-".join(map(str, fases))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//fiap-extract//study-plan//PT-BR", "CALSCALE:GREGORIAN"]
    if hour:
        out += ["BEGIN:VTIMEZONE", "TZID:America/Sao_Paulo", "BEGIN:STANDARD", "DTSTART:19700101T000000",
                "TZOFFSETFROM:-0300", "TZOFFSETTO:-0300", "TZNAME:-03", "END:STANDARD", "END:VTIMEZONE"]
    for day in res.days:
        desc = "\n".join(
            (f"Marco: {it.label}" if it.kind == "marco" else f"{it.verdict} {it.label} — {it.detail} ({it.minutes} min)")
            for it in day.items)
        out += ["BEGIN:VEVENT", f"UID:fiap-plan-{tag}-{day.date.isoformat()}@fiap-extract", f"DTSTAMP:{stamp}"]
        if hour:
            hh, mm = map(int, hour.split(":"))
            s = datetime(day.date.year, day.date.month, day.date.day, hh, mm)
            e = s + timedelta(minutes=day.minutes)
            out += [f"DTSTART;TZID=America/Sao_Paulo:{s:%Y%m%dT%H%M%S}", f"DTEND;TZID=America/Sao_Paulo:{e:%Y%m%dT%H%M%S}"]
        else:
            out += [f"DTSTART;VALUE=DATE:{day.date:%Y%m%d}", f"DTEND;VALUE=DATE:{day.date + timedelta(days=1):%Y%m%d}"]
        out += [f"SUMMARY:{_ics_escape(f'Estudo FIAP fase {tag} ({_fmt(day.minutes)})')}",
                f"DESCRIPTION:{_ics_escape(desc)}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in out) + "\r\n"
