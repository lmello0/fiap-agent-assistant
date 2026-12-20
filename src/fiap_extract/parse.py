"""Parsers for FIAP platform pages. Pure functions over HTML strings."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import unquote

from bs4 import BeautifulSoup, Tag

from .text import squash

HTML_LINK = re.compile(r"/mod/conteudoshtml/view\.php\?id=(\d+)")
PDF_LINK = re.compile(r"/mod/conteudospdf/view\.php\?id=(\d+)")
ASSIGN_LINK = re.compile(r"/mod/assign/view\.php\?id=(\d+)")


@dataclass
class Phase:
    number: int
    courseid: int
    label: str
    start: str = ""
    end: str = ""


@dataclass
class Lesson:
    title: str
    html_cmid: int
    pdf_cmid: int | None = None
    progress: int | None = None


@dataclass
class Discipline:
    name: str
    lessons: list[Lesson] = field(default_factory=list)


@dataclass
class Hub:
    intro: list[Lesson]
    disciplines: list[Discipline]
    assign_ids: list[int]


def parse_phases(html: str) -> list[Phase]:
    soup = BeautifulSoup(html, "html.parser")
    phases: dict[int, Phase] = {}
    for btn in soup.select("button[data-courseid][data-fase]"):
        try:
            number = int(btn["data-fase"])
            courseid = int(btn["data-courseid"])
        except (KeyError, ValueError):
            continue
        label = squash(btn.get("data-fase_label", ""))
        title = squash(btn.get("data-titulo_fase", ""))
        if title and title not in label:
            label = f"{label} - {title}"
        phases.setdefault(number, Phase(number, courseid, label, btn.get("data-startdate", ""), btn.get("data-enddate", "")))
    return [phases[k] for k in sorted(phases)]


def _first_id(node: Tag, pattern: re.Pattern[str]) -> int | None:
    for a in node.find_all("a", href=True):
        m = pattern.search(a["href"])
        if m:
            return int(m.group(1))
    return None


def _progress(node: Tag) -> int | None:
    el = node.select_one(".progresso")
    if el:
        m = re.search(r"(\d+)\s*%", el.get_text())
        if m:
            return int(m.group(1))
    return None


def _item_root(capitulo: Tag) -> Tag:
    """Walk up from a lesson title to the smallest node that holds its HTML link."""
    node: Tag = capitulo
    while node.parent is not None:
        node = node.parent
        if _first_id(node, HTML_LINK) is not None:
            return node
    return node


def parse_hub(html: str) -> Hub:
    soup = BeautifulSoup(html, "html.parser")

    intro: list[Lesson] = []
    for item in soup.select(".item-pbl"):
        cmid = _first_id(item, HTML_LINK)
        if cmid is None:
            continue
        title_el = item.select_one("a[data-title]")
        title = squash(title_el["data-title"]) if title_el else "Introdução da fase"
        intro.append(Lesson(title, cmid, _first_id(item, PDF_LINK), _progress(item)))

    disciplines: list[Discipline] = []
    for box in soup.select(".aulas-container"):
        label = box.select_one(".aulas-label-capitulos")
        disc = Discipline(squash(label.get_text()) if label else "Disciplina")
        seen: set[int] = set()
        for cap in box.select(".capitulo"):
            root = _item_root(cap)
            cmid = _first_id(root, HTML_LINK)
            if cmid is None or cmid in seen:
                continue
            seen.add(cmid)
            disc.lessons.append(Lesson(squash(cap.get_text()), cmid, _first_id(root, PDF_LINK), _progress(root)))
        disciplines.append(disc)

    assign_ids = sorted({int(m.group(1)) for m in ASSIGN_LINK.finditer(html)})
    return Hub(intro, disciplines, assign_ids)


def parse_sesskey(html: str) -> str | None:
    m = re.search(r'"sesskey"\s*:\s*"([A-Za-z0-9]+)"', html)
    return m.group(1) if m else None


def parse_pdf_url(html: str) -> str | None:
    """Extract the direct pluginfile URL from a conteudospdf view page."""
    m = re.search(r"leitor/web/index\.php\?file=([^\"'&\s]+)", html)
    if m:
        return unquote(m.group(1))
    m = re.search(r"(https?://[^\"'\s]+/pluginfile\.php/[^\"'\s]+\.pdf)", html)
    return unquote(m.group(1)) if m else None


@dataclass
class Assignment:
    title: str
    description: str
    attachments: list[str]


def parse_assignment(html: str) -> Assignment:
    soup = BeautifulSoup(html, "html.parser")
    h2 = soup.find("h2")
    intro = soup.select_one("#intro") or soup.select_one(".box.generalbox")
    attachments = []
    for a in soup.find_all("a", href=True):
        if "introattachment" in a["href"] and a["href"] not in attachments:
            attachments.append(a["href"])
    return Assignment(
        squash(h2.get_text()) if h2 else "Tech Challenge",
        intro.get_text("\n", strip=True) if intro else "",
        attachments,
    )


def looks_like_login(url: str, html: str) -> bool:
    return ('type="password"' in html or "name=\"password\"" in html) and "logout.php" not in html
