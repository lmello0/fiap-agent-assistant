"""Sync against a fake client: rendering + manifest idempotence."""

from pathlib import Path

from fiap_extract.parse import Phase
from fiap_extract.sync import VIDEO_INFO, VIDEO_LINKS, Syncer

HUB = (Path(__file__).parent / "fixtures" / "hub.html").read_text(encoding="utf-8")


class FakeClient:
    def __init__(self):
        self.transcript = "[00:00:00] Conteúdo sintético."
        self.downloads = 0

    def get_html(self, path):
        if path.startswith("/local/conteudocurso/"):
            return HUB
        if path.startswith("/mod/conteudospdf/"):
            return ""  # no PDF link: lesson rendered without e-book
        if path.startswith("/mod/assign/"):
            return "<h2>x</h2><div id='intro'>Faça o projeto.</div>"
        raise AssertionError(path)

    def get_bytes(self, url, referer=None):
        self.downloads += 1
        return b""

    def ajax(self, method, args):
        if method == VIDEO_LINKS:
            if args["cmid"] != 20:
                return {"videos": []}
            return {"videos": [{"hashembed": "h1", "name": "Vídeo 1", "duracao_segundos": 90, "ordem": 1,
                                 "file": "https://cdn/x.mp4", "materiais_complementares": []}]}
        if method == VIDEO_INFO:
            return {"videos": [{"hashembed": "h1", "transcricao": self.transcript,
                                 "materiais_complementares": '[{"nome": "Doc", "url": "https://d"}]'}]}
        raise AssertionError(method)


def test_sync_renders_and_is_idempotent(tmp_path):
    client = FakeClient()
    syncer = Syncer(client, tmp_path, log=lambda *_: None)
    phase = Phase(1, 101, "Fase 1 - Fundamentos")

    r1 = syncer.sync_phase(phase)
    assert not r1.errors
    assert len(r1.new) == 6  # 1 intro + 3 lessons + tech challenge + index
    lesson = tmp_path / "content/fase-1/01-disciplina-a/aula-01-primeira-aula.md"
    body = lesson.read_text(encoding="utf-8")
    assert 'disciplina: "Disciplina A"' in body
    assert "[00:00:00] Conteúdo sintético." in body
    assert "- [Doc](https://d)" in body
    assert (tmp_path / "content/fase-1/tech-challenge.md").exists()

    r2 = Syncer(client, tmp_path, log=lambda *_: None).sync_phase(phase)
    assert not r2.new and not r2.changed and len(r2.unchanged) == 6

    client.transcript = "[00:00:00] Mudou."
    r3 = Syncer(client, tmp_path, log=lambda *_: None).sync_phase(phase)
    assert r3.changed == ["content/fase-1/01-disciplina-a/aula-01-primeira-aula.md"]
