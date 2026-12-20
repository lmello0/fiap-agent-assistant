"""Command line: fiap-extract login | import-cookies | phases | sync | plan."""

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


def _date(value: str | None) -> "date | None":
    from datetime import date
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise SystemExit(f"Data inválida: {value!r}. Use AAAA-MM-DD.")


def _speed(value: str) -> float:
    from .plan import SPEEDS
    try:
        speed = float(value.lower().rstrip("x").replace(",", "."))
    except ValueError:
        speed = 0.0
    if speed not in SPEEDS:
        raise argparse.ArgumentTypeError("use 1, 1.25, 1.5 ou 2")
    return speed


def _run_plan(args: argparse.Namespace, data_dir: Path, argv: list[str]) -> None:
    from datetime import date

    from . import plan as P

    fases = list(dict.fromkeys(args.fase))
    name = "fase-" + "-".join(map(str, sorted(fases)))
    plans_dir = data_dir / "plans"
    plan_md = plans_dir / f"{name}.md"
    done, history = ({}, []) if args.novo else P.read_done(plan_md)

    items: list = []
    tc_dates: list[date] = []
    for fase in fases:
        if not (data_dir / "guides" / f"fase-{fase}.md").exists():
            raise SystemExit(f"A fase {fase} ainda não tem guia. Rode a skill phase-guide primeiro.")
        order = P.load_order(data_dir, fase)
        if order.get("tc_entrega"):
            tc_dates.append(order["tc_entrega"] if isinstance(order["tc_entrega"], date) else _date(str(order["tc_entrega"])))
        try:
            items += P.build_items(P.load_lessons(data_dir, fase), order, args.wpm, args.aprofundar_min, done, args.velocidade)
        except FileNotFoundError as exc:
            raise SystemExit(str(exc))

    try:
        cal = P.Calendar(P.parse_weekdays(args.dias),
                         {d for d in (_date(x) for x in (args.excecoes or "").split(",") if x.strip()) if d},
                         skip_holidays=not args.com_feriados)
    except ValueError as exc:
        raise SystemExit(str(exc))
    start = _date(args.inicio) or date.today()
    if args.hora and not re.fullmatch(r"\d{1,2}:\d{2}", args.hora):
        raise SystemExit("--hora deve ser HH:MM")

    try:
        res = P.plan(items, cal, start, args.revisao_pct, args.minutos_dia, _date(args.ate), args.opcao)
    except P.Infeasible as exc:
        if args.json:
            print(json.dumps({"status": "nao_cabe", **exc.options}, ensure_ascii=False, indent=1))
        else:
            o = exc.options
            print(f"Não cabe até {o['ate']} com {o['minutos_dia']} min/dia, mesmo sem os 🟡. Opções:")
            print(f"  a) {o['a']['minutos_dia']} min por dia")
            print(f"  b) manter a carga e terminar em {o['b']['termina_em']}")
            print(f"  c) cortar aprofundamentos: termina em {o['c']['termina_em']} ({'cabe' if o['c']['cabe'] else 'ainda não cabe'})")
            print("Rode de novo com --opcao a|b|c.")
        sys.exit(3)
    except ValueError as exc:
        raise SystemExit(str(exc))

    command = "uv run fiap-extract " + " ".join(f'"{a}"' if " " in a else a for a in argv if a not in ("--json", "--novo"))
    plans_dir.mkdir(parents=True, exist_ok=True)
    tc_due = min(tc_dates) if tc_dates else None
    warnings = P.cross_phase_warnings(data_dir, fases)
    plan_md.write_text(P.render_md(res, fases, start, tc_due, warnings, history, command, args.velocidade), encoding="utf-8")
    ics = plans_dir / f"{name}.ics"
    ics.write_text(P.render_ics(res, fases, args.hora), encoding="utf-8", newline="")

    summary = {
        "status": "ok", "modo": res.mode, "minutos_dia": res.budget, "dias": len(res.days),
        "velocidade_video": args.velocidade,
        "total_min": res.total, "inicio": start.isoformat(), "fim": res.end.isoformat() if res.end else None,
        "entrega_tc": tc_due.isoformat() if tc_due else None,
        "folga_tc_dias": (tc_due - res.end).days if (tc_due and res.end) else None,
        "cortados": res.cut, "concluidos": len(history), "avisos": warnings,
        "arquivo_md": str(plan_md), "arquivo_ics": str(ics),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print(f"Plano: {summary['dias']} dias, {res.budget} min/dia, {start} → {summary['fim']}")
        if tc_due:
            print(f"Folga até a entrega do TC ({tc_due}): {summary['folga_tc_dias']} dia(s)")
        if res.cut:
            print("Cortado: " + ", ".join(res.cut))
        print(f"Arquivos: {plan_md} e {ics}")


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

    pl = sub.add_parser("plan", help="monta o plano de estudos a partir dos guias (não acessa a plataforma)")
    pl.add_argument("--fase", type=int, action="append", required=True, help="fase com guia (pode repetir)")
    pl.add_argument("--minutos-dia", type=int, help="minutos de estudo por dia disponível")
    pl.add_argument("--ate", help="data-limite AAAA-MM-DD")
    pl.add_argument("--dias", help="dias da semana, ex.: seg,ter,qua,qui,sex (padrão)")
    pl.add_argument("--excecoes", help="datas sem estudo, AAAA-MM-DD separadas por vírgula")
    pl.add_argument("--com-feriados", action="store_true", help="estudar também em feriados nacionais")
    pl.add_argument("--hora", help="horário de início HH:MM para os eventos do .ics (senão, dia inteiro)")
    pl.add_argument("--inicio", help="primeiro dia AAAA-MM-DD (padrão: hoje)")
    pl.add_argument("--wpm", type=int, default=180, help="velocidade de leitura, palavras por minuto")
    pl.add_argument("--velocidade", type=_speed, default=1.0, help="velocidade dos vídeos: 1, 1.25, 1.5 ou 2 (padrão: 1)")
    pl.add_argument("--aprofundar-min", type=int, default=60, help="minutos por tópico de aprofundamento")
    pl.add_argument("--revisao-pct", type=int, default=10, help="% do tempo semanal para revisão")
    pl.add_argument("--opcao", choices=["a", "b", "c"], help="escolha quando não cabe: a=mais minutos/dia, b=estender data, c=cortar aprofundamento")
    pl.add_argument("--novo", action="store_true", help="ignora o checklist existente (não replaneja)")
    pl.add_argument("--json", action="store_true", help="saída em JSON (para agentes)")

    args = ap.parse_args(argv)
    data_dir = _data_dir(args)

    if args.cmd == "plan":
        _run_plan(args, data_dir, argv if argv is not None else sys.argv[1:])
        return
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
