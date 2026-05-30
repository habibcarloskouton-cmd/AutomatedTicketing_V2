"""
AutomatedTicketing LKS v2.0 — Flask Backend
Lancer : python app.py
Accéder : http://localhost:5000
"""

import json
import os
import random
import string
import time
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# ── Imports logique métier ──────────────────────────────────────────
import sys
sys.path.insert(0, str(Path(__file__).parent / "app_locs2"))

from ticket_generator import TicketGenerator
from email_sender import EmailSender
from locars_config import EmailConfig
from utils import Utils
from constants import CONFIG_DIR, DOSSIER_TICKETS

# ── App ─────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="frontend", static_url_path="")
CORS(app)  # Permet les appels depuis le frontend local

# ── State en mémoire (remplacer par SQLite pour prod) ───────────────
state = {
    "event": {
        "name": "LKS Festival 2026",
        "date": "2026-12-31",
        "time": "20:00",
        "venue": "Palais des Congrès, Cotonou",
        "sig": "LKS-LKSFES-261231-X4K9PQ",
    },
    "smtp": {
        "host": "smtp.gmail.com",
        "port": 587,
        "sender": os.getenv("TICKET_EMAIL", ""),
        "password": os.getenv("TICKET_EMAIL_PASS", ""),
    },
    "types": {
        "standard": {"label": "Standard", "emoji": "🎫", "color": "#4fc3f7", "builtin": True},
        "vip":      {"label": "VIP",      "emoji": "⭐", "color": "#fbbf24", "builtin": True},
        "vvip":     {"label": "VVIP",     "emoji": "💎", "color": "#f87171", "builtin": True},
    },
    "participants": [],   # [{nom, prenom, email, type, code, status}]
    "db_codes": {},       # code -> participant info
    "send_stats": {"sent": 0, "pending": 0, "failed": 0},
}

generator = TicketGenerator()


# ── Helpers ──────────────────────────────────────────────────────────
def gen_lks_code() -> str:
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    rand8 = "".join(random.choices(chars, k=8))
    return f"LKS-2026-{rand8}"


def load_config():
    cfg_path = CONFIG_DIR / "config_lks.json"
    if cfg_path.exists():
        with open(cfg_path) as f:
            saved = json.load(f)
            state["event"].update(saved.get("event", {}))
            state["smtp"].update(saved.get("smtp", {}))
            state["types"].update(saved.get("types", {}))


def save_config():
    cfg_path = CONFIG_DIR / "config_lks.json"
    with open(cfg_path, "w") as f:
        json.dump({
            "event": state["event"],
            "smtp": {k: v for k, v in state["smtp"].items() if k != "password"},
            "types": state["types"],
        }, f, ensure_ascii=False, indent=2)


# ── Routes ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Sert le frontend HTML"""
    frontend = Path(__file__).parent / "frontend" / "index.html"
    if frontend.exists():
        return send_from_directory("frontend", "index.html")
    # Fallback : cherche dans le répertoire courant
    local = Path(__file__).parent / "AutomatedTicketing_LKS_v2.html"
    if local.exists():
        return local.read_text(encoding="utf-8")
    return "Frontend non trouvé. Placez AutomatedTicketing_LKS_v2.html dans frontend/index.html", 404


@app.route("/api/status")
def status():
    return jsonify({"ok": True, "version": "2.0", "event": state["event"]["name"]})


@app.route("/api/config", methods=["GET", "POST"])
def config():
    if request.method == "POST":
        data = request.json or {}
        if "event" in data:
            state["event"].update(data["event"])
        if "types" in data:
            state["types"].update(data["types"])
            # Re-init generator templates pour les nouveaux types
            for key, tinfo in data["types"].items():
                if key not in generator.templates:
                    generator._initialize_single_type(key, tinfo.get("color", "#cccccc"), tinfo.get("label", key))
        if "smtp" in data:
            state["smtp"].update(data["smtp"])
        save_config()
        return jsonify({"ok": True})
    return jsonify(state["event"])


@app.route("/api/types", methods=["GET", "POST", "DELETE"])
def types():
    if request.method == "GET":
        return jsonify(state["types"])
    if request.method == "POST":
        data = request.json or {}
        key = data.get("key", "").lower().replace(" ", "_")
        if not key:
            return jsonify({"error": "Clé manquante"}), 400
        state["types"][key] = {
            "label": data.get("label", key),
            "emoji": data.get("emoji", "🎫"),
            "color": data.get("color", "#4fc3f7"),
            "builtin": False,
        }
        save_config()
        return jsonify({"ok": True, "key": key})
    if request.method == "DELETE":
        key = request.json.get("key", "")
        if state["types"].get(key, {}).get("builtin"):
            return jsonify({"error": "Type intégré non supprimable"}), 400
        state["types"].pop(key, None)
        save_config()
        return jsonify({"ok": True})


@app.route("/api/import", methods=["POST"])
def import_data():
    """Reçoit la liste de participants depuis le frontend (déjà parsée côté JS)"""
    data = request.json or {}
    rows = data.get("rows", [])

    # Génération des codes LKS-2026 pour chaque participant
    processed = []
    unknown_types = []
    seen_unknown = set()

    for r in rows:
        code = r.get("code") or gen_lks_code()
        type_key = r.get("type", "Standard").lower().replace(" ", "_")

        if type_key not in state["types"] and type_key not in seen_unknown:
            unknown_types.append({"key": type_key, "label": r.get("type", "Unknown")})
            seen_unknown.add(type_key)

        participant = {
            "id": r.get("id", len(processed) + 1),
            "nom": r.get("nom", ""),
            "prenom": r.get("prenom", ""),
            "email": r.get("email", ""),
            "type": r.get("type", "Standard"),
            "code": code,
            "status": "pending",
        }
        processed.append(participant)
        state["db_codes"][code] = participant

    state["participants"] = processed
    state["send_stats"] = {"sent": 0, "pending": len(processed), "failed": 0}

    Utils.write_log(f"Import: {len(processed)} participants")
    return jsonify({
        "ok": True,
        "count": len(processed),
        "unknown_types": unknown_types,
    })


@app.route("/api/send", methods=["POST"])
def send_ticket():
    """Envoie un ticket à un participant spécifique"""
    data = request.json or {}
    p = data.get("participant", {})
    event = data.get("event", state["event"])

    if not p.get("email"):
        return jsonify({"success": False, "error": "Email manquant"})

    # Récupérer le template selon le type
    type_key = p.get("type", "Standard").lower().replace(" ", "_")
    generator.custom_template = None
    generator.qr_zone = None

    # Si un template custom existe pour ce type → l'utiliser
    template_path = CONFIG_DIR / f"template_{type_key}.jpg"
    if template_path.exists():
        ok, msg = generator.load_custom_template(str(template_path))

    # Générer le ticket
    event_info = {"nom": event.get("name", "Événement"), "date": event.get("date", "")}
    buffer, filename = generator.generate_ticket_image(p, event_info, ticket_type=type_key.upper())

    if not buffer:
        return jsonify({"success": False, "error": "Erreur génération ticket"})

    # Sauvegarder localement
    out_dir = DOSSIER_TICKETS / event.get("name", "event").replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / filename
    with open(out_path, "wb") as f:
        buffer.seek(0)
        f.write(buffer.read())

    # Envoyer l'email
    email_cfg = EmailConfig(
        sender=state["smtp"]["sender"],
        password=state["smtp"]["password"],
        smtp_server=state["smtp"]["host"],
        smtp_port=int(state["smtp"]["port"]),
    )

    if not email_cfg.is_valid:
        # SMTP non configuré → simuler (mode demo)
        Utils.write_log(f"[DEMO] Ticket généré pour {p['email']} — SMTP non configuré")
        _update_participant_status(p.get("code"), "sent")
        return jsonify({"success": True, "demo": True, "file": str(out_path)})

    sender = EmailSender(email_cfg)
    from utils import Utils as U
    buffer.seek(0)
    buf_copy = U.copy_buffer(buffer)
    ok, msg = sender.send_ticket(
        recipient_email=p["email"],
        participant_name=f"{p.get('prenom','')} {p.get('nom','')}".strip(),
        ticket_buffer=buf_copy,
        ticket_filename=filename,
        event_name=event_info["nom"],
    )

    status_val = "sent" if ok else "failed"
    _update_participant_status(p.get("code"), status_val)
    Utils.write_log(f"{'✓' if ok else '✗'} {p['email']} — {msg}")

    return jsonify({"success": ok, "error": msg if not ok else None})


def _update_participant_status(code, status):
    for p in state["participants"]:
        if p.get("code") == code:
            p["status"] = status
            if status == "sent":
                state["send_stats"]["sent"] += 1
                state["send_stats"]["pending"] = max(0, state["send_stats"]["pending"] - 1)
            elif status == "failed":
                state["send_stats"]["failed"] += 1
                state["send_stats"]["pending"] = max(0, state["send_stats"]["pending"] - 1)
            break


@app.route("/api/stats")
def stats():
    total = len(state["participants"])
    sent = sum(1 for p in state["participants"] if p.get("status") == "sent")
    pending = sum(1 for p in state["participants"] if p.get("status") == "pending")
    failed = sum(1 for p in state["participants"] if p.get("status") == "failed")

    type_counts = {}
    for p in state["participants"]:
        k = p.get("type", "Unknown")
        type_counts[k] = type_counts.get(k, 0) + 1

    return jsonify({
        "total": total, "sent": sent, "pending": pending, "failed": failed,
        "type_counts": type_counts,
        "delivery_rate": round(sent / total * 100, 1) if total > 0 else 0,
    })


@app.route("/api/verify/<code>")
def verify_code(code):
    """Endpoint de vérification QR en temps réel"""
    participant = state["db_codes"].get(code)
    if not participant:
        return jsonify({"valid": False, "error": "Code non trouvé"}), 404
    return jsonify({
        "valid": True,
        "nom": participant["nom"],
        "prenom": participant["prenom"],
        "type": participant["type"],
        "event": state["event"]["name"],
    })


@app.route("/api/smtp/test", methods=["POST"])
def test_smtp():
    data = request.json or {}
    cfg = EmailConfig(
        sender=data.get("sender", ""),
        password=data.get("password", ""),
        smtp_server=data.get("host", "smtp.gmail.com"),
        smtp_port=int(data.get("port", 587)),
    )
    if not cfg.is_valid:
        return jsonify({"ok": False, "error": "Identifiants manquants"})
    import smtplib
    try:
        with smtplib.SMTP(cfg.smtp_server, cfg.smtp_port, timeout=5) as s:
            s.starttls()
            s.login(cfg.sender, cfg.password)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/smtp/save", methods=["POST"])
def save_smtp():
    data = request.json or {}
    state["smtp"].update(data)
    # Sauvegarder le mot de passe dans la variable d'env (ou fichier sécurisé)
    os.environ["TICKET_EMAIL"] = data.get("sender", "")
    os.environ["TICKET_EMAIL_PASS"] = data.get("password", "")
    return jsonify({"ok": True})


# ── Entry point ──────────────────────────────────────────────────────
if __name__ == "__main__":
    load_config()
    print("\n" + "═" * 52)
    print("  AutomatedTicketing LKS v2.0 — Flask Backend")
    print("  http://localhost:5000")
    print("═" * 52 + "\n")
    app.run(host="0.0.0.0", port=5000, debug=True)
