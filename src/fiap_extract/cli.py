"""Command line: fiap-extract login | import-cookies | phases | sync."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from .client import FiapClient, SessionExpired, load_cookies


def _data_dir(args: argparse.Namespace) -> Path:
    return Path(args.data_dir or os.environ.get("FIAP_DATA_DIR") or "data").resolve()


def _state(data_dir: Path) -> Path:
    return data_dir / ".session" / "state.json"


def _config(data_dir: Path) -> dict:
    p = data_dir / "config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_config(data_dir: Path, cfg: dict) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")


def _courseid(value: str) -> int:
    m = re.search(r"courseid=(\d+)", value) or re.fullmatch(r"(\d+)", value.strip())
    if not m:
        raise SystemExit(f"Não entendi o curso: {value!r}. Passe a URL do curso ou o courseid.")
    return int(m.group(1))


def _resolve_course(client: FiapClient, data_dir: Path, arg: str | None) -> int:
    cfg = _config(data_dir)
    if arg:
        cid = _courseid(arg)
    elif cfg.get("courseid"):
        return int(cfg["courseid"])
    else:
        html = client.get_html("/my/")
        found = re.findall(r"conteudocurso/\?courseid=(\d+)", html)
        if not found:
            raise SystemExit("Não achei seu curso automaticamente. Rode com --course <URL do curso na plataforma>.")
        cid = int(found[0])
    cfg["courseid"] = cid
    _save_config(data_dir, cfg)
    return cid


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="fiap-extract", description=__doc__)
    ap.add_argument("--data-dir", help="onde salvar tudo (padrão: ./data ou $FIAP_DATA_DIR)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("login", help="abre o navegador para você logar e salva a sessão")
    ic = sub.add_parser("import-cookies", help="importa cookies exportados do navegador (JSON)")
    ic.add_argument("file", type=Path)

    ph = sub.add_parser("phases", help="lista as fases do curso")
    ph.add_argument("--course", help="URL do curso ou courseid (só na primeira vez)")

    sy = sub.add_parser("sync", help="baixa e converte uma ou mais fases")
    sy.add_argument("--fase", type=int, action="append", help="número da fase (pode repetir)")
    sy.add_argument("--all", action="store_true", help="todas as fases")
    sy.add_argument("--course", help="URL do curso ou courseid (só na primeira vez)")
    sy.add_argument("--videos", action="store_true", help="também baixa os MP4 (pesado)")
    sy.add_argument("--delay", type=float, default=0.5, help="pausa entre requisições, em segundos")

    args = ap.parse_args(argv)
    data_dir = _data_dir(args)

    if args.cmd == "login":
        from .session import login
        login(_state(data_dir))
        return
    if args.cmd == "import-cookies":
        from .session import import_cookies
        import_cookies(args.file, _state(data_dir))
        return

    from .sync import Syncer

    try:
        client = FiapClient(load_cookies(_state(data_dir)), delay=getattr(args, "delay", 0.5))
    except (FileNotFoundError, SessionExpired):
        raise SystemExit("Sem sessão. Rode `fiap-extract login` primeiro.")
    try:
        syncer = Syncer(client, data_dir, download_videos=getattr(args, "videos", False))
        phases = syncer.phases(_resolve_course(client, data_dir, args.course))
        if args.cmd == "phases":
            for p in phases:
                print(f"Fase {p.number}: {p.label} (courseid {p.courseid}, início {p.start})")
            return
        wanted = phases if args.all else [p for p in phases if p.number in (args.fase or [])]
        if not wanted:
            raise SystemExit("Escolha --fase N (repetível) ou --all. Veja `fiap-extract phases`.")
        failed = False
        for p in wanted:
            print(f"== Fase {p.number}: {p.label}")
            r = syncer.sync_phase(p)
            print(f"   novos: {len(r.new)}  alterados: {len(r.changed)}  sem mudança: {len(r.unchanged)}  erros: {len(r.errors)}")
            for path in r.new + r.changed:
                print(f"   * {path}")
            for e in r.errors:
                print(f"   ! {e}")
            failed |= bool(r.errors)
        print(f"Conteúdo em {data_dir / 'content'}")
        if failed:
            sys.exit(1)
    except SessionExpired as exc:
        raise SystemExit(f"{exc}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
