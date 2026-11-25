"""Bot privado de aprobación. Solo responde a TELEGRAM_CHAT_ID.

Botones por video: ✅ Aprobar · ❌ Rechazar · 🔁 Rehacer · ✏️ Cambiar título
Comandos: "súbelos" o /subir_todo · /pendientes · /reporte · /pausa · /reanudar · /nuevo <formato> <tema>
Además revisa cada minuto si hay publicaciones a la hora programada.
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import Callable

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler,
                          filters)

from ..queue_db import QueueDB
from . import api

FORMATOS = ["quiz", "explainer", "story", "facts", "kids_friendly", "clips"]
HELP = ("🤖 <b>MastaMind</b> — comandos\n"
        "• <b>súbelos</b> o /subir_todo — aprueba y programa todo lo pendiente\n"
        "• /pendientes — lo que falta revisar\n"
        "• /reporte — resumen de la semana\n"
        "• /pausa · /reanudar — piloto automático\n"
        "• /nuevo &lt;formato&gt; &lt;tema&gt; — producir un video puntual\n"
        "• /numeros id plataforma vistas compartidos seguidores — números de TikTok/IG\n"
        f"  formatos: {', '.join(FORMATOS)}")


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode().strip()


def _kb(vid: str) -> InlineKeyboardMarkup:
    rows = api.review_markup(vid)["inline_keyboard"]
    return InlineKeyboardMarkup([[InlineKeyboardButton(b["text"], callback_data=b["callback_data"]) for b in r]
                                 for r in rows])


class StudioBot:
    def __init__(self, db: QueueDB, platforms: list[str], publish_fn: Callable | None = None,
                 report_fn: Callable | None = None, logger=None, project=None):
        self.db, self.platforms, self.publish_fn, self.report_fn, self.log = db, platforms, publish_fn, report_fn, logger
        self.project = project
        raw = "".join(ch for ch in os.environ.get("TELEGRAM_CHAT_ID", "") if ch.isdigit() or ch == "-")
        self.chat_id = int(raw) if raw.strip("-") else 0  # vacío: el bot te dirá tu chat_id al escribirle

    # ------------------------------------------------------------ utilidades
    def _approve(self, vid: str) -> str:
        slots = self.db.schedule(vid, self.platforms)
        if not slots:
            return "ya estaba programado"
        return "\n".join(f"• {pf}: {t[5:16].replace('T', ' ')} (hora del Este)" for pf, t in slots.items())

    # ------------------------------------------------------------ comandos
    async def start(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        await u.message.reply_html(HELP)

    async def pendientes(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        pend = self.db.by_state("pendiente")
        if not pend:
            await u.message.reply_text("✨ No hay nada pendiente de revisar.")
            return
        lines = [f"{i + 1}. {v['formato']} — {v['titulo']}" for i, v in enumerate(pend)]
        await u.message.reply_text(f"📋 Pendientes ({len(pend)}):\n" + "\n".join(lines))
        for v in pend[:10]:
            if not v.get("telegram_msg"):
                api.send_for_review(self.db, v["id"])

    async def subir_todo(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        pend = self.db.by_state("pendiente")
        if not pend:
            await u.message.reply_text("No hay videos pendientes. 👌")
            return
        out = [f"✅ {v['titulo']}\n{self._approve(v['id'])}" for v in pend]
        await u.message.reply_text(f"🚀 Aprobados {len(pend)} videos:\n\n" + "\n\n".join(out))

    async def reporte(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        if self.project:
            from ..metrics.report import send_weekly_report

            send_weekly_report(self.project)
        elif self.report_fn:
            await u.message.reply_html(self.report_fn())
        else:
            counts = {e: len(self.db.by_state(e)) for e in ("pendiente", "programado", "publicado", "rechazado")}
            await u.message.reply_text("📊 " + ", ".join(f"{k}: {v}" for k, v in counts.items()))

    async def numeros(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        from ..metrics.report import parse_manual

        ok = parse_manual(self.project, u.message.text or "") if self.project else []
        await u.message.reply_text(("✅ Guardado: " + ", ".join(ok)) if ok else
                                   "Formato: /numeros id plataforma vistas compartidos seguidores")

    async def pausa(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        self.db.set_setting("piloto", "pausado")
        await u.message.reply_text("⏸️ Piloto automático en pausa. Usa /reanudar para seguir.")

    async def reanudar(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        self.db.set_setting("piloto", "activo")
        await u.message.reply_text("▶️ Piloto automático activo.")

    async def nuevo(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        if not c.args or c.args[0].lower() not in FORMATOS:
            await u.message.reply_html("Uso: /nuevo &lt;formato&gt; &lt;tema&gt;\nFormatos: " + ", ".join(FORMATOS))
            return
        rid = self.db.add_request(c.args[0].lower(), " ".join(c.args[1:]))
        await u.message.reply_text(f"📝 Pedido #{rid} anotado: {c.args[0]} — {' '.join(c.args[1:]) or '(tema libre)'}."
                                   " Te lo mando cuando esté listo.")

    # ------------------------------------------------------------ texto libre
    async def texto(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        t = _norm(u.message.text or "")
        vid = c.user_data.pop("await_title", None)
        if vid:
            self.db.set_title(vid, u.message.text.strip()[:100])
            await u.message.reply_text(f"✏️ Título actualizado:\n{u.message.text.strip()[:100]}")
            return
        if re.fullmatch(r"(subelos|subelos ya|sube todo|subir todo|aprueba todo)[.! ]*", t):
            await self.subir_todo(u, c)
            return
        await u.message.reply_html(HELP)

    # ------------------------------------------------------------ botones
    @staticmethod
    async def _edit(q, text: str):
        try:
            await q.edit_message_caption(caption=text)
        except Exception:  # noqa: BLE001  (mensaje de texto en vez de video)
            await q.edit_message_text(text)

    async def boton(self, u: Update, c: ContextTypes.DEFAULT_TYPE):
        q = u.callback_query
        if q.message is None or q.message.chat_id != self.chat_id:
            return  # solo tú puedes usar los botones
        await q.answer()
        act, vid = q.data.split("|", 1)
        if act == "p":  # propuesta del reporte semanal
            import json as _json

            prop = _json.loads(self.db.setting("propuesta", "{}") or "{}")
            if vid == "apply" and prop and self.project:
                from ..metrics.report import apply_proposal

                apply_proposal(self.project, prop)
                await q.edit_message_reply_markup(None)
                await q.message.reply_text("✅ Cambios aplicados a rotacion.yaml.")
            else:
                await q.edit_message_reply_markup(None)
                await q.message.reply_text("👌 Propuesta ignorada.")
            self.db.set_setting("propuesta", "{}")
            return
        v = self.db.get(vid)
        if not v:
            await q.message.reply_text("No encontré ese video.")
            return
        if act == "a":
            txt = self._approve(vid)
            await self._edit(q, f"✅ APROBADO — {v['titulo']}\n{txt}")
        elif act == "r":
            self.db.set_state(vid, "rechazado")
            await self._edit(q, f"❌ Rechazado — {v['titulo']}")
        elif act == "h":
            self.db.set_state(vid, "rehacer")
            self.db.add_request(v["formato"], f"rehacer:{vid}")
            await self._edit(q, f"🔁 Se rehará con otro gancho/plantilla — {v['titulo']}")
        elif act == "t":
            c.user_data["await_title"] = vid
            await q.message.reply_text(f"✏️ Escribe el nuevo título para:\n{v['titulo']}")

    # ------------------------------------------------------------ publicación programada
    async def tick(self, c: ContextTypes.DEFAULT_TYPE):
        if not self.publish_fn:
            return
        from ..publishing.dispatcher import due_items

        for item in due_items(self.db):
            try:
                self.publish_fn(self.db, item)
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ == "QuotaExceeded":
                    continue  # se reintenta cuando haya cuota (mañana)
                api.notify_error(f"No se pudo publicar {item['video_id']} en {item['plataforma']}", e)
                self.db.mark_published(item["video_id"], item["plataforma"], estado="error")

    # ------------------------------------------------------------ arranque
    async def _hello(self, app):
        """Al arrancar: avisa en Telegram que el bot está vivo (si no llega, el chat_id está mal)."""
        try:
            await app.bot.send_message(self.chat_id, "✅ MastaMind conectado. Escribe /pendientes o /ayuda.")
            print(f"OK: mensaje de prueba enviado a tu chat_id {self.chat_id}. Revisa Telegram.")
        except Exception as e:  # noqa: BLE001
            print(f"\nNO PUDE ESCRIBIRTE en Telegram (chat_id {self.chat_id}): {e}\n"
                  "Revisa TELEGRAM_CHAT_ID en el archivo .env, y que le hayas dado Start a tu bot.\n"
                  "Truco: escríbele cualquier cosa a tu bot; te contestará cuál es tu chat_id correcto.")

    async def _otro_chat(self, update, context):
        """Mensajes de un chat que no es el configurado: decir cuál es su chat_id (para arreglar el .env)."""
        cid = update.effective_chat.id if update.effective_chat else None
        print(f"Mensaje de un chat no autorizado: chat_id={cid} (el .env tiene {self.chat_id})")
        if update.message and cid is not None:
            await update.message.reply_text(
                f"Este bot es privado. Tu chat_id es {cid}.\nSi eres el dueño, pon TELEGRAM_CHAT_ID={cid} en el "
                "archivo .env, guarda y vuelve a abrir iniciar_bot.bat.")

    def run(self):
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("Falta TELEGRAM_BOT_TOKEN en el archivo .env (el token que te dio BotFather).")
        print(f"Bot arrancando… chat_id configurado: {self.chat_id}")
        app = Application.builder().token(token).post_init(self._hello).build()
        me = filters.Chat(self.chat_id)
        app.add_handler(CommandHandler(["start", "ayuda", "help"], self.start, filters=me))
        app.add_handler(CommandHandler("pendientes", self.pendientes, filters=me))
        app.add_handler(CommandHandler(["subir_todo", "subelos"], self.subir_todo, filters=me))
        app.add_handler(CommandHandler("reporte", self.reporte, filters=me))
        app.add_handler(CommandHandler("numeros", self.numeros, filters=me))
        app.add_handler(CommandHandler("pausa", self.pausa, filters=me))
        app.add_handler(CommandHandler("reanudar", self.reanudar, filters=me))
        app.add_handler(CommandHandler("nuevo", self.nuevo, filters=me))
        app.add_handler(CallbackQueryHandler(self.boton))
        app.add_handler(MessageHandler(me & filters.TEXT & ~filters.COMMAND, self.texto))
        app.add_handler(MessageHandler(~me, self._otro_chat))
        if app.job_queue:
            app.job_queue.run_repeating(self.tick, interval=60, first=10)
        if self.log:
            self.log.info("Bot de Telegram corriendo. Ctrl+C para detener.")
        app.run_polling(allowed_updates=Update.ALL_TYPES)
