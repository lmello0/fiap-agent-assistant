"""Download a phase and render it as a Markdown tree, idempotently."""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from pypdf import PdfReader

from .client import BASE, FiapClient
from .parse import Lesson, Phase, parse_assignment, parse_hub, parse_pdf_url, parse_phases
from .text import clean_transcript, fmt_duration, slugify

VIDEO_LINKS = "local_conteudosvideo_get_links_video_por_cmid_e_courseid"
VIDEO_INFO = "local_salavirtual_get_video_info"


def hub_path(courseid: int) -> str:
    return f"/local/conteudocurso/?courseid={courseid}"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def yaml_str(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


_PAGE_FOOTER = re.compile(r"P[áa]gina\s+\d+\s+de\s+\d+\s*$", re.I)


def pdf_to_text(data: bytes) -> str:
    """Extract PDF text, dropping running headers/footers and blank-line noise."""
    reader = PdfReader(io.BytesIO(data))
    raw = [[ln.strip() for ln in (p.extract_text() or "").splitlines()] for p in reader.pages]
    # Lines that repeat on most pages are running headers (e.g. the lesson title).
    counts: dict[str, int] = {}
    for lines in raw:
        for ln in set(lines):
            if ln:
                counts[ln] = counts.get(ln, 0) + 1
    repeated = {ln for ln, n in counts.items() if len(raw) >= 4 and n >= len(raw) * 0.6}
    pages = []
    for i, lines in enumerate(raw, 1):
        kept = [ln for ln in lines if ln and ln not in repeated and not _PAGE_FOOTER.search(ln)]
        if kept:
            pages.append(f"<!-- p{i} -->\n" + "\n".join(kept))
    return "\n\n".join(pages)


class Manifest:
    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": {}}

    def get(self, key: str) -> dict:
        return self.data["items"].get(key, {})

    def put(self, key: str, **values: object) -> None:
        self.data["items"].setdefault(key, {}).update(values)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")


@dataclass
class Report:
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class Syncer:
    def __init__(self, client: FiapClient, data_dir: Path, download_videos: bool = False, log=print):
        self.client = client
        self.data_dir = data_dir
        self.download_videos = download_videos
        self.log = log
        self.manifest = Manifest(data_dir / "manifest.json")

    # ---- discovery -------------------------------------------------------

    def phases(self, any_courseid: int) -> list[Phase]:
        return parse_phases(self.client.get_html(hub_path(any_courseid)))

    # ---- helpers ---------------------------------------------------------

    def _write_if_changed(self, key: str, path: Path, body: str, report: Report) -> None:
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        prev = self.manifest.get(key)
        rel = path.relative_to(self.data_dir).as_posix()
        if prev.get("hash") == digest and path.exists():
            report.unchanged.append(rel)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        (report.changed if prev else report.new).append(rel)
        self.manifest.put(key, hash=digest, path=rel, updated_at=now())

    def _download(self, key: str, url: str, dest: Path, referer: str | None = None) -> bytes:
        prev = self.manifest.get(key)
        if prev.get("url") == url and dest.exists():
            return dest.read_bytes()
        data = self.client.get_bytes(url, referer)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        self.manifest.put(key, url=url, path=dest.relative_to(self.data_dir).as_posix(), updated_at=now())
        return data

    def _videos(self, cmid: int, courseid: int) -> list[dict]:
        videos = self.client.ajax(VIDEO_LINKS, {"cmid": cmid, "courseid": courseid}).get("videos", [])
        if not videos:
            return []
        info = self.client.ajax(VIDEO_INFO, {"videos_hash": [v["hashembed"] for v in videos]}).get("videos", [])
        by_hash = {i.get("hashembed"): i for i in info}
        for v in videos:
            extra = by_hash.get(v["hashembed"], {})
            v["transcricao"] = extra.get("transcricao") or ""
            mats = v.get("materiais_complementares") or extra.get("materiais_complementares") or []
            if isinstance(mats, str):
                try:
                    mats = json.loads(mats)
                except ValueError:
                    mats = []
            v["materiais_complementares"] = mats
        return sorted(videos, key=lambda v: v.get("ordem", 0))

    # ---- rendering -------------------------------------------------------

    def _render_lesson(self, phase: Phase, discipline: str, number: int, lesson: Lesson,
                       pdf_url: str | None, pdf_text: str, videos: list[dict]) -> str:
        total = sum(int(v.get("duracao_segundos") or 0) for v in videos)
        sources = [s for s, ok in (("pdf", bool(pdf_text)), ("transcricao", any(v["transcricao"] for v in videos))) if ok]
        fm = [
            "---",
            f"fase: {phase.number}",
            f"disciplina: {yaml_str(discipline)}",
            f"aula: {number}",
            f"titulo: {yaml_str(lesson.title)}",
            f"cmid: {lesson.html_cmid}",
            f"url: {BASE}/mod/conteudoshtml/view.php?id={lesson.html_cmid}",
            f"pdf_url: {yaml_str(pdf_url or '')}",
            f"videos: {len(videos)}",
            f"duracao_videos_min: {round(total / 60)}",
            f"fontes: [{', '.join(sources)}]",
            "---",
            "",
            f"# {lesson.title}",
            "",
            f"> {discipline} · {phase.label} · {len(videos)} vídeo(s), {fmt_duration(total)}",
            "",
        ]
        out = fm
        if videos:
            out += ["## Vídeos", "", "| # | Título | Duração |", "|---|---|---|"]
            for i, v in enumerate(videos, 1):
                out.append(f"| {i} | {v.get('name', '').replace('|', '/')} | {fmt_duration(v.get('duracao_segundos'))} |")
            out.append("")
            mats = [m for v in videos for m in v["materiais_complementares"]]
            if mats:
                out += ["### Materiais complementares", ""]
                for m in mats:
                    if isinstance(m, dict):
                        label = m.get("nome") or m.get("name") or m.get("titulo") or "material"
                        link = m.get("url") or m.get("link") or ""
                        out.append(f"- [{label}]({link})" if link else f"- {label}")
                    else:
                        out.append(f"- {m}")
                out.append("")
        out += ["## E-book (texto do PDF)", "", pdf_text or "_(sem PDF)_", ""]
        if videos:
            out += ["## Transcrições dos vídeos", ""]
            for i, v in enumerate(videos, 1):
                out += [f"### {i}. {v.get('name', '')} ({fmt_duration(v.get('duracao_segundos'))})", ""]
                out += [clean_transcript(v["transcricao"]) or "_(sem transcrição)_", ""]
        return "\n".join(out).rstrip() + "\n"

    # ---- main ------------------------------------------------------------

    def sync_phase(self, phase: Phase) -> Report:
        report = Report()
        fase_dir = self.data_dir / "content" / f"fase-{phase.number}"
        raw_dir = self.data_dir / "raw" / f"fase-{phase.number}"
        hub = parse_hub(self.client.get_html(hub_path(phase.courseid)))

        groups: list[tuple[str, list[Lesson]]] = []
        if hub.intro:
            groups.append(("Introdução da fase", hub.intro))
        groups += [(d.name, d.lessons) for d in hub.disciplines]

        index_rows: list[str] = []
        for gi, (discipline, lessons) in enumerate(groups, 0 if hub.intro else 1):
            disc_dir = fase_dir / f"{gi:02d}-{slugify(discipline, 40)}"
            index_rows += ["", f"## {gi:02d}. {discipline}", "", "| Aula | Vídeos | Duração | Arquivo |", "|---|---|---|---|"]
            for li, lesson in enumerate(lessons, 1):
                key = f"lesson:{lesson.html_cmid}"
                self.log(f"  [{discipline}] {lesson.title}")
                try:
                    videos = self._videos(lesson.html_cmid, phase.courseid)
                    pdf_url, pdf_text = None, ""
                    if lesson.pdf_cmid:
                        view = f"/mod/conteudospdf/view.php?id={lesson.pdf_cmid}"
                        pdf_url = parse_pdf_url(self.client.get_html(view))
                        if pdf_url:
                            name = unquote(urlparse(pdf_url).path.rsplit("/", 1)[-1])
                            data = self._download(f"pdf:{lesson.pdf_cmid}", pdf_url, raw_dir / slugify(discipline, 40) / name, BASE + view)
                            pdf_text = pdf_to_text(data)
                    body = self._render_lesson(phase, discipline, li, lesson, pdf_url, pdf_text, videos)
                    path = disc_dir / f"aula-{li:02d}-{slugify(re.sub(r'^Aula \d+\s*-\s*', '', lesson.title), 50)}.md"
                    self._write_if_changed(key, path, body, report)
                    if self.download_videos:
                        for vi, v in enumerate(videos, 1):
                            if v.get("file"):
                                self._download(f"video:{v['hashembed']}", v["file"],
                                               self.data_dir / "videos" / f"fase-{phase.number}" / disc_dir.name / f"aula-{li:02d}-{vi}.mp4")
                    total = sum(int(v.get("duracao_segundos") or 0) for v in videos)
                    index_rows.append(f"| {lesson.title} | {len(videos)} | {fmt_duration(total)} | [{path.name}]({path.relative_to(fase_dir).as_posix()}) |")
                except Exception as exc:  # keep going; report at the end
                    report.errors.append(f"{lesson.title}: {exc}")
                    self.log(f"    ERRO: {exc}")
                self.manifest.save()

        tc_links = self._sync_tech_challenge(phase, hub.assign_ids, fase_dir, raw_dir, report)

        index = [
            "---", f"fase: {phase.number}", f"titulo: {yaml_str(phase.label)}", f"courseid: {phase.courseid}",
            f"inicio: {yaml_str(phase.start)}", f"fim: {yaml_str(phase.end)}", "---", "", f"# {phase.label}", "",
            "Ementa extraída da plataforma. Cada aula tem o texto do e-book e as transcrições dos vídeos.",
            *(["", "**Tech Challenge:** " + ", ".join(tc_links)] if tc_links else []),
            *index_rows, "",
        ]
        self._write_if_changed(f"index:{phase.number}", fase_dir / "index.md", "\n".join(index), report)
        self.manifest.put(f"phase:{phase.number}", synced_at=now(),
                          last_change=now() if (report.new or report.changed) else self.manifest.get(f"phase:{phase.number}").get("last_change", now()))
        self.manifest.save()
        return report

    def _sync_tech_challenge(self, phase: Phase, assign_ids: list[int], fase_dir: Path, raw_dir: Path, report: Report) -> list[str]:
        links = []
        for n, aid in enumerate(assign_ids, 1):
            try:
                a = parse_assignment(self.client.get_html(f"/mod/assign/view.php?id={aid}"))
                a.title = f"Tech Challenge - Fase {phase.number}" + (f" ({n})" if len(assign_ids) > 1 else "")
                parts = [
                    "---", f"fase: {phase.number}", f"titulo: {yaml_str(a.title)}",
                    f"url: {BASE}/mod/assign/view.php?id={aid}", "---", "", f"# {a.title}", "",
                ]
                if a.description:
                    parts += ["## Descrição na plataforma", "", a.description, ""]
                for url in a.attachments:
                    name = unquote(urlparse(url).path.rsplit("/", 1)[-1])
                    data = self._download(f"tc:{aid}:{name}", url, raw_dir / "tech-challenge" / name,
                                          f"{BASE}/mod/assign/view.php?id={aid}")
                    if name.lower().endswith(".pdf"):
                        parts += [f"## Enunciado ({name})", "", pdf_to_text(data), ""]
                fname = "tech-challenge.md" if len(assign_ids) == 1 else f"tech-challenge-{n}.md"
                self._write_if_changed(f"tc:{aid}", fase_dir / fname, "\n".join(parts), report)
                links.append(f"[{a.title}]({fname})")
            except Exception as exc:
                report.errors.append(f"Tech Challenge {aid}: {exc}")
        return links
