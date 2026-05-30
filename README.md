# AutomatedTicketing LKS v2.0

## Structure du projet

```
AutomatedTicketing/
├── app.py                          ← Backend Flask (nouveau)
├── requirements.txt
├── frontend/
│   └── index.html                  ← Copier AutomatedTicketing_LKS_v2.html ici
├── app_locs2/
│   ├── __init__.py
│   ├── ticket_generator.py         ← Modifié (types dynamiques + codes LKS-2026)
│   ├── email_sender.py             ← Inchangé
│   ├── qr_detector.py              ← Inchangé
│   ├── utils.py                    ← Inchangé
│   ├── locars_config.py            ← Inchangé
│   └── constants.py                ← Inchangé
├── config/
│   └── config_lks.json             ← Auto-créé
├── logs/
│   └── app.log
├── templates/                      ← Images de tickets générées/chargées
└── tickets_generes/                ← Tickets PNG exportés
```

## Installation

```bash
pip install -r requirements.txt
```

## Lancement

```bash
# Configurer les variables d'environnement (optionnel)
export TICKET_EMAIL="ton.email@gmail.com"
export TICKET_EMAIL_PASS="ton_app_password"

# Lancer Flask
python app.py
```

Puis ouvrir : **http://localhost:5000**

## Utilisation sans Flask (mode frontend seul)

Ouvrir directement `AutomatedTicketing_LKS_v2.html` dans le navigateur.
- ✅ Import Excel, galerie de templates, aperçu QR Live, types dynamiques
- ⚠️  L'envoi d'emails et la génération de tickets PNG nécessitent Flask

## Format Excel attendu

| Nom    | Prénom | Email              | Type     |
|--------|--------|--------------------|----------|
| DUPONT | Jean   | j.dupont@mail.com  | VIP      |
| KOFFI  | Amara  | amara@yahoo.fr     | Standard |
| TRAORÉ | Fatou  | fatou@mail.com     | Gold     |

- Les colonnes supplémentaires sont ignorées
- Les types inconnus sont détectés et peuvent être créés dynamiquement

## Codes QR

Chaque ticket reçoit un code unique : `LKS-2026-XXXXXXXX`

Le QR code pointe vers :
```
https://verify.lks-event.com/verify?code=LKS-2026-XXXXXXXX
```

La base de données locale (`state["db_codes"]`) garde tous les codes.
Le lendemain de l'événement, la DB peut être supprimée → les scans retournent "Expiré".
