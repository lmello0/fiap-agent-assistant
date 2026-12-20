"""Study plan: synthetic notes/content in a temp data dir (no real course content)."""

import json
from datetime import date
from pathlib import Path

import pytest

from fiap_extract import plan as P
from fiap_extract.cli import main

MON = date(2027, 3, 1)  # a Monday with no holiday that week


def make_lesson(data: Path, rel: str, verdict: str, video_min: int, words: int, pages: int = 4,
                trechos: str = "vídeo 1 [00:00:00–00:05:00] demo; vídeo 2 [00:01:00–00:03:00] dica", assistir="só trechos"):
    note = data / "guides/.work/fase-9" / rel
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(
        f"# {rel}\n- Veredito: {verdict} motivo\n- Assistir: {assistir}\n- Trechos: {trechos}\n"
        f"- Tempo: {video_min + 10} min total, {video_min} min recomendado\n", encoding="utf-8")
    content = data / "content/fase-9" / rel
    content.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(f"<!-- p{i} -->\n" + " ".join(["palavra"] * (words // pages)) for i in range(1, pages + 1))
    content.write_text(
        f'---\ndisciplina: "Disc"\ntitulo: "{rel}"\n---\n## E-book (texto do PDF)\n\n{body}\n'
        "\nO QUE VOCÊ VIU NESTA AULA?\nresumo curto da aula\nREFERÊNCIAS\n\n## Transcrições dos vídeos\n",
        encoding="utf-8")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    make_lesson(tmp_path, "01-a/aula-01-x.md", "🔴", 20, 1700)  # ebook 10 min
    make_lesson(tmp_path, "01-a/aula-02-y.md", "🟡", 10, 900)
    make_lesson(tmp_path, "02-b/aula-01-z.md", "⚪", 30, 900)
    make_lesson(tmp_path, "02-b/aula-02-w.md", "🔴", 0, 3500)  # ebook 20 min
    (tmp_path / "guides/fase-9.md").write_text(
        "| TC1 Repos | x | **fase 7** (GitHub Actions) |\n| TC2 Auth | aula | trecho |\n", encoding="utf-8")
    return tmp_path


def cal():
    return P.Calendar(P.parse_weekdays(None))


def test_load_and_estimate(data):
    lessons = P.load_lessons(data, 9)
    assert {l.path: l.verdict for l in lessons}["02-b/aula-01-z.md"] == "⚪"
    items = P.build_items(lessons, {}, wpm=180, aprof_min=60)
    kinds = [(i.id.split(":", 1)[1], i.minutes) for i in items]
    # 🔴 first (course order), then 🟡; ⚪ never appears
    assert kinds == [
        ("01-a/aula-01-x.md:video", 20), ("01-a/aula-01-x.md:ebook", 10),
        ("02-b/aula-02-w.md:ebook", 20),
        ("01-a/aula-02-y.md:video", 10), ("01-a/aula-02-y.md:ebook", 5),
    ]
    assert items[-1].cuttable == "yellow"


def test_order_file_overrides_and_inserts(data):
    order = {
        "aulas": ["02-b/aula-02-w.md", {"path": "01-a/aula-01-x.md", "veredito": "🟡"}],
        "aprofundar": [{"titulo": "Tópico X", "depois_de": "02-b/aula-02-w.md", "minutos": 30}],
        "marcos": [{"titulo": "Pronto p/ TC", "depois_de": "01-a/aula-01-x.md"}],
    }
    items = P.build_items(P.load_lessons(data, 9), order, 180, 60)
    seq = [i.kind if i.kind in ("aprof", "marco") else i.id.split(":")[1] for i in items]
    assert seq[:4] == ["02-b/aula-02-w.md", "aprof", "01-a/aula-01-x.md", "01-a/aula-01-x.md"]
    assert seq[4] == "marco"
    assert items[2].verdict == "🟡" and items[2].cuttable == "yellow"


def test_calendar_skips_weekend_holiday_and_exceptions():
    c = P.Calendar(P.parse_weekdays("seg,sex"), {date(2027, 3, 5)})
    days = [d for d, _ in zip(c.days_from(date(2026, 12, 21)), range(3))]
    assert days == [date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4)]  # 25/12 and 01/01 are Fridays
    assert date(2027, 3, 26) in P.holidays(2027)  # Good Friday (Easter 28/03/2027)
    assert not c.available(date(2027, 3, 5))
    with pytest.raises(ValueError):
        P.parse_weekdays("segunda")


def test_split_large_items_by_pages_and_trechos():
    ebook = P.Item("e", "ebook", 50, "L", detail="completo (10 p.)")
    video = P.Item("v", "video", 40, "L", detail="t1; t2; t3; t4")
    parts = P.split_large([ebook, video], budget=20)
    assert [p.minutes for p in parts] == [17, 17, 16, 20, 20]
    assert parts[0].detail == "páginas 1–3" and parts[2].detail == "páginas 7–10"
    assert parts[3].detail == "t1; t2" and parts[3].id == "v:1/2"


def test_schedule_fits_budget_and_adds_reviews(data):
    items = P.build_items(P.load_lessons(data, 9), {}, 180, 60)
    days = P.schedule(items, cal(), MON, budget=30, review_pct=10)
    assert all(d.minutes <= 30 + 5 for d in days)
    assert all(d.date.weekday() < 5 for d in days)
    flat = [i for d in days for i in d.items]
    assert flat[-1].id == "review:final"
    assert sum(i.minutes for i in flat if i.kind != "review") == 65


def test_modes(data):
    items = P.build_items(P.load_lessons(data, 9), {}, 180, 60)
    by_budget = P.plan(items, cal(), MON, 10, budget=30)
    assert by_budget.mode == "minutos-dia" and by_budget.end is not None
    by_deadline = P.plan(items, cal(), MON, 10, deadline=date(2027, 3, 2))
    assert by_deadline.end <= date(2027, 3, 2)
    full_end = P.plan(items, cal(), MON, 10, budget=20).end
    core_end = P.schedule([i for i in items if i.cuttable != "yellow"], cal(), MON, 20, 10)[-1].date
    assert core_end < full_end
    cut = P.plan(items, cal(), MON, 10, budget=20, deadline=core_end)
    assert cut.cut and cut.end <= core_end
    assert all(i.cuttable != "yellow" for d in cut.days for i in d.items)


def test_infeasible_offers_options_and_option_a(data):
    order = {"aprofundar": [{"titulo": "Big", "minutos": 120}]}
    items = P.build_items(P.load_lessons(data, 9), order, 180, 60)
    with pytest.raises(P.Infeasible) as exc:
        P.plan(items, cal(), MON, 10, budget=30, deadline=date(2027, 3, 2))
    o = exc.value.options
    assert o["a"]["minutos_dia"] > 30 and o["b"]["termina_em"] > "2027-03-02" and "cabe" in o["c"]
    res = P.plan(items, cal(), MON, 10, budget=30, deadline=date(2027, 3, 2), option="a")
    assert res.end <= date(2027, 3, 2) and res.budget == o["a"]["minutos_dia"]


def test_cli_plan_replans_from_checklist_and_writes_ics(data, capsys):
    base = ["--data-dir", str(data), "plan", "--fase", "9", "--minutos-dia", "30", "--inicio", "2027-03-01", "--json"]
    main(base)
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "ok"
    assert first["avisos"] == ["TC1 Repos: depende da(s) fase(s) 7, que ainda não têm guia"]
    md = Path(first["arquivo_md"])
    text = md.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if ":ebook -->" in l and "aula-01-x" in l)
    md.write_text(text.replace(line, line.replace("- [ ]", "- [x]")), encoding="utf-8")

    main(base[:-3] + ["--inicio", "2027-03-08", "--hora", "20:00", "--json"])
    second = json.loads(capsys.readouterr().out)
    new = md.read_text(encoding="utf-8")
    assert second["concluidos"] == 1 and second["inicio"] == "2027-03-08"
    assert "## Concluído" in new and new.count("aula-01-x.md:ebook") == 1  # only in history
    ics = Path(second["arquivo_ics"]).read_text(encoding="utf-8")
    assert ics.startswith("BEGIN:VCALENDAR") and ics.rstrip().endswith("END:VCALENDAR")
    assert "DTSTART;TZID=America/Sao_Paulo:20270308T200000" in ics
    assert "UID:fiap-plan-9-2027-03-08@fiap-extract" in ics


def test_cli_infeasible_exit_code(data, capsys):
    (data / "plans").mkdir()
    (data / "plans/fase-9.order.yaml").write_text("aprofundar:\n  - titulo: Big\n    minutos: 120\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["--data-dir", str(data), "plan", "--fase", "9", "--minutos-dia", "30",
              "--ate", "2027-03-02", "--inicio", "2027-03-01", "--json"])
    assert exc.value.code == 3
    assert json.loads(capsys.readouterr().out)["status"] == "nao_cabe"


def test_speed_scales_only_video(data):
    lessons = P.load_lessons(data, 9)
    normal = {i.id: i.minutes for i in P.build_items(lessons, {}, 180, 60)}
    fast = {i.id: i.minutes for i in P.build_items(lessons, {}, 180, 60, speed=1.5)}
    assert fast["9:01-a/aula-01-x.md:video"] == 14  # ceil(20 / 1.5)
    assert all(fast[k] == v for k, v in normal.items() if k.endswith(":ebook"))


def test_cli_speed_change_keeps_watched_video_done(data, capsys):
    base = ["--data-dir", str(data), "plan", "--fase", "9", "--minutos-dia", "30", "--inicio", "2027-03-01", "--json"]
    main(base + ["--velocidade", "2x"])
    first = json.loads(capsys.readouterr().out)
    md = Path(first["arquivo_md"])
    text = md.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if ":video -->" in l and "aula-01-x" in l)
    assert first["velocidade_video"] == 2 and "vídeo a 2x:" in line and "(10 min)" in line
    md.write_text(text.replace(line, line.replace("- [ ]", "- [x]")), encoding="utf-8")

    for _ in range(2):  # back to 1x, twice: the history line keeps its own speed
        main(base)
        capsys.readouterr()
        assert md.read_text(encoding="utf-8").count("aula-01-x.md:video") == 1


def test_cli_rejects_unknown_speed(data):
    with pytest.raises(SystemExit) as exc:
        main(["--data-dir", str(data), "plan", "--fase", "9", "--minutos-dia", "30", "--velocidade", "3"])
    assert exc.value.code == 2
