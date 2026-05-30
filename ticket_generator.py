"""
ticket_generator.py — AutomatedTicketing LKS v2.0
Modifications :
 - Colonnes Excel : [Nom, Prénom, Email, Type] (Code supprimé → généré automatiquement)
 - Template sélectionné selon le Type du participant
 - Types dynamiques : créés à la volée si absents
 - Codes LKS-2026-XXXXXXXX générés et encodés dans le QR
"""

import io
import random
import string
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import qrcode
from PIL import Image, ImageDraw, ImageFont

from constants import TEMPLATE_DIR
from qr_detector import QRZoneDetector


class TicketGenerator:
    """Génération des tickets avec QR Code · Types dynamiques · Codes LKS-2026"""

    DEFAULT_SIZE = (600, 300)
    QR_PADDING_RATIO = 0.1
    DEFAULT_QR_POS = (420, 75)
    DEFAULT_QR_SIZE = (150, 150)

    # Couleurs par défaut pour les types connus
    DEFAULT_COLORS = {
        "standard": "#fbce05",
        "vip":      "#0040ff",
        "vvip":     "#04ff00",
        "gold":     "#ffd700",
        "premium":  "#9b59b6",
    }

    def __init__(self):
        self.templates: Dict[str, str] = {}       # type_key -> chemin image
        self.custom_template: Optional[str] = None
        self.qr_zone: Optional[Tuple[int, int, int, int]] = None
        self._initialize_builtin_templates()

    # ──────────────────────────────────────────────
    # Initialisation des templates intégrés
    # ──────────────────────────────────────────────
    def _initialize_builtin_templates(self) -> None:
        TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
        builtin = {
            "standard": ("#fbce05", "Standard"),
            "vip":      ("#0040ff", "VIP"),
            "vvip":     ("#04ff00", "VVIP"),
        }
        for key, (color, label) in builtin.items():
            self._initialize_single_type(key, color, label)

    def _initialize_single_type(self, key: str, color: str, label: str) -> None:
        """Crée ou enregistre un template pour un type donné."""
        filename = TEMPLATE_DIR / f"template_{key}.jpg"
        if not filename.exists():
            self._create_template_image(filename, color, label)
        self.templates[key] = str(filename)

    def _create_template_image(self, filename: Path, color: str, ticket_type: str) -> None:
        img = Image.new("RGB", self.DEFAULT_SIZE, color=color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([10, 10, 590, 290], outline="black", width=2)
        text_color = "white" if self._is_dark(color) else "black"
        try:
            font_lg = ImageFont.truetype("arial.ttf", 28)
            font_sm = ImageFont.truetype("arial.ttf", 18)
        except IOError:
            font_lg = ImageFont.load_default()
            font_sm = font_lg
        draw.text((50, 50), f"Billet {ticket_type}", fill=text_color, font=font_lg)
        draw.text((50, 100), "Event Name Placeholder", fill=text_color, font=font_sm)
        # Zone blanche pour le QR
        draw.rectangle([420, 75, 570, 225], fill="white", outline="gray")
        img.save(filename)

    @staticmethod
    def _is_dark(hex_color: str) -> bool:
        """Retourne True si la couleur est sombre (pour choisir le texte blanc ou noir)."""
        try:
            r, g, b = int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16)
            return (r * 0.299 + g * 0.587 + b * 0.114) < 128
        except Exception:
            return False

    # ──────────────────────────────────────────────
    # Templates custom
    # ──────────────────────────────────────────────
    def load_custom_template(self, file_path: str) -> Tuple[bool, str]:
        try:
            if not Path(file_path).exists():
                return False, "Fichier non trouvé"
            img = Image.open(file_path)
            img.verify()
            Image.open(file_path)
            qr_zone = QRZoneDetector.detect_white_square(file_path)
            if qr_zone is None:
                return False, "Aucun carré blanc détecté. Ajoutez une zone blanche pour le QR Code."
            self.custom_template = str(Path(file_path).resolve())
            self.qr_zone = qr_zone
            x, y, w, h = qr_zone
            return True, f"Zone détectée: ({x}, {y}), taille {w}x{h}px"
        except Exception as e:
            return False, f"Erreur: {type(e).__name__}: {str(e)}"

    def assign_template_to_type(self, type_key: str, file_path: str) -> Tuple[bool, str]:
        """Associe un fichier image à un type de billet spécifique."""
        ok, msg = self.load_custom_template(file_path)
        if ok:
            self.templates[type_key] = self.custom_template
            # Sauvegarder une copie dans TEMPLATE_DIR
            dest = TEMPLATE_DIR / f"template_{type_key}.jpg"
            try:
                img = Image.open(file_path).convert("RGB")
                img.save(str(dest), "JPEG")
                self.templates[type_key] = str(dest)
            except Exception as e:
                return False, f"Erreur sauvegarde: {e}"
        return ok, msg

    # ──────────────────────────────────────────────
    # Sélection du template selon le type
    # ──────────────────────────────────────────────
    def _get_template_for_type(self, type_key: str) -> str:
        """
        Retourne le chemin du template pour un type donné.
        Si le type n'a pas de template → crée un template générique à la volée.
        """
        key = type_key.lower().replace(" ", "_")

        # Template custom assigné à ce type exact
        if self.custom_template and Path(self.custom_template).exists():
            return self.custom_template

        # Template enregistré pour ce type
        if key in self.templates and Path(self.templates[key]).exists():
            return self.templates[key]

        # Créer un template générique pour ce type inconnu
        color = self.DEFAULT_COLORS.get(key, self._random_color())
        self._initialize_single_type(key, color, type_key)
        return self.templates.get(key, self.templates.get("standard", ""))

    @staticmethod
    def _random_color() -> str:
        """Génère une couleur aléatoire vive."""
        hue_colors = ["#e74c3c","#2ecc71","#3498db","#9b59b6","#f39c12","#1abc9c","#e67e22","#d35400"]
        return random.choice(hue_colors)

    # ──────────────────────────────────────────────
    # Génération du QR Code
    # ──────────────────────────────────────────────
    def _create_qr_code(
        self,
        participant: Dict[str, Any],
        event_info: Dict[str, str],
        lks_code: str,
        verify_base_url: str = "https://verify.lks-event.com",
    ) -> Image.Image:
        """
        Le QR code pointe vers l'URL de vérification avec le code LKS-2026.
        Format : https://verify.lks-event.com/verify?code=LKS-2026-XXXXXXXX
        """
        verify_url = f"{verify_base_url}/verify?code={lks_code}"
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H)
        qr.add_data(verify_url)
        qr.make(fit=True)
        return qr.make_image(fill_color="black", back_color="white").convert("RGBA")

    # ──────────────────────────────────────────────
    # Positionnement du QR
    # ──────────────────────────────────────────────
    def _position_qr(
        self, qr_img: Image.Image, qr_zone: Optional[Tuple]
    ) -> Tuple[Image.Image, int, int]:
        if qr_zone:
            x, y, w, h = qr_zone
            square_side = min(w, h)
            padding = int(square_side * self.QR_PADDING_RATIO)
            qr_size = max(64, square_side - (2 * padding))
            qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.LANCZOS)
            return qr_img, x + padding, y + padding
        qr_img = qr_img.resize(self.DEFAULT_QR_SIZE, Image.Resampling.LANCZOS)
        return qr_img, self.DEFAULT_QR_POS[0], self.DEFAULT_QR_POS[1]

    # ──────────────────────────────────────────────
    # Texte participant (templates sans zone blanche)
    # ──────────────────────────────────────────────
    def _add_participant_text(
        self, ticket_img: Image.Image, participant: Dict[str, Any], lks_code: str
    ) -> None:
        draw = ImageDraw.Draw(ticket_img)
        try:
            font = ImageFont.truetype("arial.ttf", 22)
            font_sm = ImageFont.truetype("arial.ttf", 16)
            font_xs = ImageFont.truetype("arial.ttf", 13)
        except IOError:
            font = ImageFont.load_default()
            font_sm = font
            font_xs = font

        nom = participant.get("Nom", participant.get("nom", "N/A"))
        prenom = participant.get("Prénom", participant.get("prenom", ""))
        email = participant.get("Email", participant.get("email", "N/A"))

        draw.text((50, 140), f"Participant : {prenom} {nom}".strip(), fill="black", font=font)
        draw.text((50, 170), f"Email : {email}", fill="#555555", font=font_sm)
        draw.text((50, 195), f"Code : {lks_code}", fill="#0040aa", font=font_xs)

    # ──────────────────────────────────────────────
    # Génération principale
    # ──────────────────────────────────────────────
    def generate_ticket_image(
        self,
        participant: Dict[str, Any],
        event_info: Dict[str, str],
        ticket_type: str = "Standard",
        lks_code: Optional[str] = None,
        verify_base_url: str = "https://verify.lks-event.com",
    ) -> Tuple[Optional[io.BytesIO], Optional[str]]:
        """
        Génère l'image du ticket.

        Args:
            participant : dict avec Nom, Prénom, Email, Type
            event_info  : dict avec nom, date
            ticket_type : type du billet (Standard, VIP, etc.)
            lks_code    : code LKS-2026-XXXXXXXX (généré si absent)
            verify_base_url : URL de base pour la vérification QR

        Returns:
            (BytesIO du PNG, nom du fichier) ou (None, None) si erreur
        """
        try:
            # Code LKS-2026
            if not lks_code:
                lks_code = self._gen_lks_code()

            # Template selon le type
            type_key = ticket_type.lower().replace(" ", "_")
            template_path = self._get_template_for_type(type_key)
            ticket_img = Image.open(template_path).convert("RGBA")

            # Zone QR
            current_qr_zone = None
            if self.custom_template:
                current_qr_zone = self.qr_zone
                if current_qr_zone is None:
                    current_qr_zone = QRZoneDetector.detect_white_square(template_path)
            else:
                # Essayer de détecter la zone blanche dans le template de type
                detected = QRZoneDetector.detect_white_square(template_path)
                current_qr_zone = detected

            # Générer et coller le QR
            qr_img = self._create_qr_code(participant, event_info, lks_code, verify_base_url)
            qr_img, paste_x, paste_y = self._position_qr(qr_img, current_qr_zone)
            ticket_img.paste(qr_img, (paste_x, paste_y), qr_img)

            # Texte participant (seulement si pas de template custom)
            if not self.custom_template:
                self._add_participant_text(ticket_img, participant, lks_code)

            # Export buffer PNG
            buffer = io.BytesIO()
            ticket_img.convert("RGB").save(buffer, format="PNG")
            buffer.seek(0)

            nom = participant.get("Nom", participant.get("nom", "User"))
            prenom = participant.get("Prénom", participant.get("prenom", ""))
            safe_name = f"{nom}_{prenom}".strip("_").replace(" ", "_").replace("/", "-")
            filename = f"Ticket_{safe_name}_{lks_code}.png"

            return buffer, filename

        except Exception as e:
            print(f"❌ Erreur génération ticket [{ticket_type}]: {e}")
            return None, None

    @staticmethod
    def _gen_lks_code() -> str:
        chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        rand8 = "".join(random.choices(chars, k=8))
        return f"LKS-2026-{rand8}"
