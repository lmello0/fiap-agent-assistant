from pathlib import Path

from fiap_extract.parse import (
    looks_like_login,
    parse_assignment,
    parse_hub,
    parse_pdf_url,
    parse_phases,
    parse_sesskey,
)

HUB = (Path(__file__).parent / "fixtures" / "hub.html").read_text(encoding="utf-8")


def test_phases_are_deduped_and_titled():
    phases = parse_phases(HUB)
    assert [(p.number, p.courseid) for p in phases] == [(0, 100), (1, 101)]
    assert phases[0].label == "Onboard - Curso"
    assert phases[1].label == "Fase 1 - Fundamentos"
    assert phases[1].end == "01/03/2026"


def test_hub_structure():
    hub = parse_hub(HUB)
    assert [(l.title, l.html_cmid, l.pdf_cmid) for l in hub.intro] == [("Projeto da fase", 10, 11)]
    assert [d.name for d in hub.disciplines] == ["Disciplina A", "Disciplina B"]
    a = hub.disciplines[0].lessons
    assert [(l.title, l.html_cmid, l.pdf_cmid, l.progress) for l in a] == [
        ("Aula 1 - Primeira aula", 20, 21, 100),
        ("Aula 2 - Segunda", 22, None, None),
    ]
    assert hub.disciplines[1].lessons[0].pdf_cmid == 31
    assert hub.assign_ids == [99]


def test_sesskey():
    assert parse_sesskey(HUB) == "abc123XYZ"


def test_pdf_url_from_reader_iframe():
    html = '<iframe src="https://on.fiap.com.br/mod/conteudospdf/leitor/web/index.php?file=https%3A%2F%2Fon.fiap.com.br%2Fpluginfile.php%2F1%2Fx%2F2%2FAula%201.pdf" id="iframecontent">'
    assert parse_pdf_url(html) == "https://on.fiap.com.br/pluginfile.php/1/x/2/Aula 1.pdf"
    assert parse_pdf_url("<html></html>") is None


def test_assignment_attachments():
    html = """<h2>Qualquer</h2><div id="intro"><p>Entregue o projeto.</p></div>
    <a href="https://on.fiap.com.br/pluginfile.php/9/mod_assign/introattachment/0/TC.pdf?forcedownload=1">TC.pdf</a>
    <a href="https://on.fiap.com.br/pluginfile.php/9/mod_assign/introattachment/0/TC.pdf?forcedownload=1">TC.pdf</a>"""
    a = parse_assignment(html)
    assert a.description == "Entregue o projeto."
    assert len(a.attachments) == 1


def test_login_detection():
    assert looks_like_login("https://x/index.php", '<input type="password" name="password">')
    assert not looks_like_login("https://x/my/", '<a href="/fiaplogin/logout.php">Sair</a>')
