"""Métricas y aprendizaje.

- CSV maestro (data/metricas.csv): una fila por video y plataforma.
- YouTube: lectura automática con YouTube Analytics API.
- TikTok / Instagram: el bot te pide los números una vez por semana; respondes con /numeros.
- Reporte semanal: rendimiento por formato, plantilla y plataforma; ranking de ganchos y disparadores
  por retención y compartidos; propuestas para rotacion.yaml (se aplican solo si apruebas en Telegram).
- Banco de ganchos ganadores: data/hooks_ganadores.json.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from ..config import Project, load_yaml
from ..queue_db import QueueDB
from ..telegram_bot import api

FIELDS = ["fecha", "video_id", "formato", "estilo", "plantilla", "gancho", "gancho_tipo", "disparador", "cta", "duracion",
          "plataforma", "enlace", "vistas", "retencion", "compartidos", "seguidores", "ingreso_monetizacion",
          "ingreso_campana", "ingreso_afiliado"]


def _csv(project: Project) -> Path:
    return project.root / "data" / "metricas.csv"


def load_rows(project: Project) -> list[dict]:
    f = _csv(project)
    if not f.exists():
        return []
    with open(f, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_rows(project: Project, rows: list[dict]) -> None:
    f = _csv(project)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def upsert(project: Project, video_id: str, plataforma: str, **vals) -> None:
    rows = load_rows(project)
    db = QueueDB(project.root / "data" / "studio.db")
    for r in rows:
        if r["video_id"] == video_id and r["plataforma"] == plataforma:
            r.update({k: v for k, v in vals.items() if v is not None})
            break
    else:
        v = db.get(video_id) or {"meta": {}}
        m = v["meta"]
        rows.append({"fecha": date.today().isoformat(), "video_id": video_id, "formato": m.get("formato", ""),
                     "estilo": m.get("estilo", ""),
                     "plantilla": m.get("plantilla", ""), "gancho": m.get("gancho", ""),
                     "gancho_tipo": m.get("gancho_tipo", ""), "disparador": m.get("disparador", ""),
                     "cta": m.get("cta", ""), "duracion": m.get("duracion", ""), "plataforma": plataforma, **vals})
    save_rows(project, rows)


def sync_published(project: Project) -> None:
    """Asegura una fila por cada publicación registrada en la cola."""
    db = QueueDB(project.root / "data" / "studio.db")
    have = {(r["video_id"], r["plataforma"]) for r in load_rows(project)}
    for p in db.c.execute("SELECT * FROM publicaciones WHERE estado='publicado'").fetchall():
        if (p["video_id"], p["plataforma"]) not in have:
            upsert(project, p["video_id"], p["plataforma"], enlace=p["enlace"] or "")


# ------------------------------------------------------------------ YouTube Analytics
def pull_youtube(project: Project, days: int = 28) -> int:
    from ..publishing.youtube import service

    rows = [r for r in load_rows(project) if r["plataforma"] == "youtube" and "shorts/" in (r.get("enlace") or "")]
    if not rows:
        return 0
    ids = {r["enlace"].rsplit("/", 1)[-1]: r["video_id"] for r in rows}
    yta = service(project.root / "secrets", "youtubeAnalytics", "v2")
    end, start = date.today(), date.today() - timedelta(days=days)
    n = 0
    keys = list(ids)
    for i in range(0, len(keys), 200):
        res = yta.reports().query(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
                                  metrics="views,averageViewPercentage,shares,subscribersGained",
                                  dimensions="video", filters="video==" + ",".join(keys[i:i + 200])).execute()
        for vid, views, avp, shares, subs in res.get("rows", []):
            upsert(project, ids[vid], "youtube", vistas=int(views), retencion=round(float(avp), 1),
                   compartidos=int(shares), seguidores=int(subs))
            n += 1
    return n


# ------------------------------------------------------------------ TikTok / Instagram (manual)
def ask_manual_numbers(project: Project) -> None:
    rows = [r for r in load_rows(project) if r["plataforma"] in ("tiktok", "instagram") and not r.get("vistas")]
    if not rows:
        return
    lines = "\n".join(f"<code>{r['video_id']} {r['plataforma']}</code>" for r in rows[:15])
    api.send_text("📊 ¿Me pasas los números de esta semana? Responde con una línea por video:\n"
                  "<code>/numeros id plataforma vistas compartidos seguidores</code>\n"
                  "Ejemplo: <code>/numeros quiz_123 tiktok 15400 230 41</code>\n\nPendientes:\n" + lines)


def parse_manual(project: Project, text: str) -> list[str]:
    ok = []
    for line in text.splitlines():
        parts = line.replace("/numeros", "").split()
        if len(parts) >= 3:
            vid, pf = parts[0], parts[1].lower()
            nums = [int(x.replace(",", "").replace(".", "")) for x in parts[2:5] if x.replace(",", "").replace(".", "").isdigit()]
            vals = dict(zip(["vistas", "compartidos", "seguidores"], nums))
            upsert(project, vid, pf, **vals)
            ok.append(f"{vid} {pf}")
    return ok


# ------------------------------------------------------------------ reporte y aprendizaje
def _f(x) -> float:
    try:
        return float(x or 0)
    except ValueError:
        return 0.0


def weekly_report(project: Project) -> tuple[str, dict]:
    rows = [r for r in load_rows(project) if _f(r.get("vistas")) > 0]
    if not rows:
        return "📊 Todavía no hay números. Cuando haya publicaciones con vistas, aquí verás el ranking.", {}

    def agg(key):
        d = defaultdict(lambda: {"n": 0, "vistas": 0.0, "ret": 0.0, "comp": 0.0, "seg": 0.0})
        for r in rows:
            g = d[r.get(key) or "-"]
            g["n"] += 1
            g["vistas"] += _f(r["vistas"])
            g["ret"] += _f(r.get("retencion"))
            g["comp"] += _f(r.get("compartidos"))
            g["seg"] += _f(r.get("seguidores"))
        return {k: {"n": v["n"], "vistas_prom": v["vistas"] / v["n"], "ret_prom": v["ret"] / v["n"],
                    "comp_prom": v["comp"] / v["n"], "seguidores": v["seg"]} for k, v in d.items()}

    by_fmt, by_tpl, by_pf = agg("formato"), agg("plantilla"), agg("plataforma")
    by_style = agg("estilo")
    by_hook, by_trig = agg("gancho_tipo"), agg("disparador")
    total_v = sum(_f(r["vistas"]) for r in rows)
    ingreso = sum(_f(r.get("ingreso_monetizacion")) + _f(r.get("ingreso_campana")) + _f(r.get("ingreso_afiliado"))
                  for r in rows)
    seg = sum(_f(r.get("seguidores")) for r in rows)

    def top(d, metric, n=3):
        return sorted(d.items(), key=lambda kv: -kv[1][metric])[:n]

    def fmt_block(title, d):
        return f"<b>{title}</b>\n" + "\n".join(
            f"• {k}: {v['vistas_prom']:,.0f} vistas · {v['ret_prom']:.0f}% ret · {v['comp_prom']:.0f} comp" for k, v in
            top(d, "vistas_prom", 5))

    hooks_rank = "\n".join(f"{i + 1}. {k} — {v['ret_prom']:.0f}% ret · {v['comp_prom']:.0f} comp"
                           for i, (k, v) in enumerate(top(by_hook, "ret_prom", 5)))
    trig_rank = "\n".join(f"{i + 1}. {k} — {v['comp_prom']:.0f} comp"
                          for i, (k, v) in enumerate(top(by_trig, "comp_prom", 5)))
    # Banco de ganchos ganadores (top 10 % por retención+compartidos)
    best = sorted(rows, key=lambda r: -(_f(r.get("retencion")) + _f(r.get("compartidos")) / 10))[:max(3, len(rows) // 10)]
    hb_f = project.root / "data" / "hooks_ganadores.json"
    bank = json.loads(hb_f.read_text(encoding="utf-8")) if hb_f.exists() else []
    known = {b["gancho"] for b in bank}
    for r in best:
        if r.get("gancho") and r["gancho"] not in known:
            bank.append({"gancho": r["gancho"], "tipo": r.get("gancho_tipo"), "formato": r.get("formato"),
                         "retencion": _f(r.get("retencion")), "vistas": _f(r["vistas"])})
    hb_f.write_text(json.dumps(bank[-200:], indent=1, ensure_ascii=False), encoding="utf-8")

    # Propuesta: más del formato con mejores vistas promedio, menos del peor (solo con tu aprobación)
    rot = load_yaml(project.config_dir / "rotacion.yaml")
    prop = {}
    ranked = [k for k, _ in sorted(by_fmt.items(), key=lambda kv: -kv[1]["vistas_prom"]) if k in rot["por_dia"]]
    if len(ranked) >= 2 and by_fmt[ranked[0]]["n"] >= 3 and by_fmt[ranked[-1]]["n"] >= 3:
        hi, lo = ranked[0], ranked[-1]
        prop = {"por_dia": {hi: round(float(rot["por_dia"][hi]) + 0.5, 1),
                            lo: max(0.5, round(float(rot["por_dia"][lo]) - 0.5, 1))}}  # nunca eliminar un formato
    # Propuesta de pesos de estilo: más peso al estilo con mejor retención+vistas, menos al peor
    pesos = dict(rot.get("pesos_estilo", {}))
    ranked_st = [k for k, v in sorted(by_style.items(), key=lambda kv: -(kv[1]["vistas_prom"] * (1 + kv[1]["ret_prom"] / 100)))
                 if k in pesos and v["n"] >= 3]
    if len(ranked_st) >= 2:
        best_s, worst_s = ranked_st[0], ranked_st[-1]
        prop["pesos_estilo"] = {best_s: round(float(pesos[best_s]) + 0.5, 2),
                                worst_s: max(0.5, round(float(pesos[worst_s]) - 0.25, 2))}
    text = (f"📊 <b>Reporte semanal — MastaMind</b>\n"
            f"Vistas: {total_v:,.0f} · Seguidores: +{seg:,.0f} · Ingresos: ${ingreso:,.2f}\n\n"
            f"{fmt_block('Por formato', by_fmt)}\n\n{fmt_block('Por plataforma', by_pf)}\n\n"
            f"{fmt_block('Por estilo visual', by_style)}\n\n"
            f"{fmt_block('Por plantilla', by_tpl)}\n\n<b>🏆 Ganchos (retención)</b>\n{hooks_rank}\n\n"
            f"<b>💬 Disparadores (compartidos)</b>\n{trig_rank}")
    if prop:
        partes = [f"{k} → {v}/día" for k, v in prop.get("por_dia", {}).items()]
        partes += [f"estilo {k} → peso {v}" for k, v in prop.get("pesos_estilo", {}).items()]
        text += ("\n\n<b>💡 Propuesta</b>: " + ", ".join(partes) + "\n(Toca «Aplicar» para cambiar rotacion.yaml.)")
    return text, prop


def apply_proposal(project: Project, prop: dict) -> None:
    import yaml

    f = project.config_dir / "rotacion.yaml"
    rot = load_yaml(f)
    rot["por_dia"].update(prop.get("por_dia", {}))
    rot.setdefault("pesos_estilo", {}).update(prop.get("pesos_estilo", {}))
    f.write_text(yaml.safe_dump(rot, allow_unicode=True, sort_keys=False), encoding="utf-8")


def send_weekly_report(project: Project) -> None:
    sync_published(project)
    try:
        if (project.root / "secrets" / "youtube_token.json").exists():
            pull_youtube(project)
    except Exception as e:  # noqa: BLE001
        api.notify_error("Leer estadísticas de YouTube", e)
    text, prop = weekly_report(project)
    markup = None
    if prop:
        QueueDB(project.root / "data" / "studio.db").set_setting("propuesta", json.dumps(prop))
        markup = {"inline_keyboard": [[{"text": "✅ Aplicar", "callback_data": "p|apply"},
                                       {"text": "❌ Ignorar", "callback_data": "p|skip"}]]}
    api.send_text(text, markup)
