
import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path


# ==========================================================
# CHEMINS
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "database.json"


# ==========================================================
# BASE DE DONNÉES PAR DÉFAUT
# ==========================================================

DEFAULT_DB = {
    "agent_profiles": {},
    "matricules": {},
    "notes": {},
    "sanctions": {},
    "absences": {},
    "suggestions": {},
    "mandates": {},
    "suspensions": {},

    "history": [],

    "settings": {
        "maintenance": False,
        "matricule_registry_message_id": None,
    },

    "counters": {
        "sanction": 0,
        "absence": 0,
        "suggestion": 0,
        "mandate": 0,
        "candidature": 0,
    },
}


# ==========================================================
# CHARGEMENT
# ==========================================================

def load_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not DB_PATH.exists():
        database = deepcopy(DEFAULT_DB)
        save_db(database)
        return database

    try:
        with DB_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)

    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(
            "Impossible de lire data/database.json. "
            "Vérifie le fichier avant de relancer le bot."
        ) from error

    if not isinstance(data, dict):
        raise RuntimeError(
            "La base de données doit contenir un objet JSON."
        )

    # Ajoute les catégories manquantes sans effacer les données.
    for key, default_value in DEFAULT_DB.items():
        if key not in data:
            data[key] = deepcopy(default_value)

    # Vérifie les structures principales.
    dictionary_keys = (
        "agent_profiles",
        "matricules",
        "notes",
        "sanctions",
        "absences",
        "suggestions",
        "mandates",
        "suspensions",
        "settings",
        "counters",
    )

    for key in dictionary_keys:
        if not isinstance(data.get(key), dict):
            raise RuntimeError(
                f"La catégorie '{key}' est invalide "
                "dans database.json. Vérifie tes données."
            )

    if not isinstance(data.get("history"), list):
        raise RuntimeError(
            "La catégorie 'history' est invalide "
            "dans database.json."
        )

    # Complète les paramètres sans supprimer les anciens.
    for key, value in DEFAULT_DB["settings"].items():
        data["settings"].setdefault(key, value)

    # Complète les compteurs sans les remettre à zéro.
    for key, value in DEFAULT_DB["counters"].items():
        data["counters"].setdefault(key, value)

    return data


# ==========================================================
# SAUVEGARDE SÉCURISÉE
# ==========================================================

def save_db(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temp_name = None

    try:
        fd, temp_name = tempfile.mkstemp(
            dir=DATA_DIR,
            prefix="database_",
            suffix=".tmp"
        )

        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

            file.flush()
            os.fsync(file.fileno())

        # Remplacement atomique de la base.
        os.replace(temp_name, DB_PATH)
        temp_name = None

    except (OSError, TypeError, ValueError) as error:
        raise RuntimeError(
            "La sauvegarde de la base de données a échoué."
        ) from error

    finally:
        if temp_name and os.path.exists(temp_name):
            os.remove(temp_name)


# ==========================================================
# IDENTIFIANTS AUTOMATIQUES
# ==========================================================

def next_id(data, kind):
    counters = data.setdefault("counters", {})

    counters[kind] = int(counters.get(kind, 0)) + 1

    return str(counters[kind])


# ==========================================================
# HISTORIQUE
# ==========================================================

def add_history(
    data,
    action,
    actor,
    target=None,
    details=""
):
    history = data.setdefault("history", [])

    history.append({
        "action": str(action),
        "actor": str(actor),
        "target": str(target) if target is not None else None,
        "details": str(details),
    })

    # Conserve uniquement les 500 dernières opérations.
    data["history"] = history[-500:]
