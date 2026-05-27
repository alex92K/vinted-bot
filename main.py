#!/usr/bin/env python3
"""
🛍️ Vinted Discord Bot
Surveille les nouvelles annonces Vinted et envoie des alertes sur Discord via webhook.

📦 Installation :
    pip install requests

🚀 Lancement :
    python vinted_bot.py

⚙️ Configuration :
    Modifie les variables dans la section CONFIG ci-dessous.
"""

import requests
import time
from datetime import datetime

# ══════════════════════════════════════════════════════════════
#  ⚙️  CONFIG — Modifie ces variables avant de lancer le bot
# ══════════════════════════════════════════════════════════════

DISCORD_WEBHOOK_URL = "https://discordapp.com/api/webhooks/1508211250604019792/ui7PFjP_ajeyRqna7qaUKLTBcVH-aIPZhBsPYbOTqZHJ74uIWhs36dINhssqF_iWdMNQ"

# IDs d'état Vinted :
#   6 = Neuf avec étiquette
#   1 = Neuf sans étiquette
#   2 = Très bon état
#   3 = Bon état
#   4 = Satisfaisant
ETATS_ACCEPTES = [6, 1, 2]   # Neuf avec/sans étiquette + Très bon état

# Tailles acceptées pour les chaussures (en string, comme retournées par Vinted)
TAILLES_CHAUSSURES = ["40", "41", "42", "43", "43.5", "43,5"]

# Tailles acceptées pour les vêtements (Nike Tech Fleece)
TAILLES_VETEMENTS = ["M"]

# Liste de recherches à surveiller
# Chaque entrée = un dictionnaire avec :
#   - "query"        : mot-clé de recherche
#   - "prix_max"     : prix maximum
#   - "couleurs"     : liste de mots-clés couleur à filtrer (None = pas de filtre couleur)
#   - "type"         : "chaussure" ou "vetement" → détermine le filtre de taille
RECHERCHES = [
    {
        "query":    "new balance 2002r",
        "prix_max": 50,
        "couleurs": ["gris", "grise", "grey", "noir", "black", "noire"],
        "type":     "chaussure",
    },
    {
        "query":    "asics gel nyc",
        "prix_max": 50,
        "couleurs": None,   # Toutes les couleurs acceptées
        "type":     "chaussure",
    },
    {
        "query":    "nike vomero 5",
        "prix_max": 50,
        "couleurs": ["gris", "grise", "grey", "noir", "black", "noire"],
        "type":     "chaussure",
    },
    {
        "query":    "nike tech fleece",
        "prix_max": 20,
        "couleurs": None,
        "type":     "vetement",
    },
    {
        "query":    "asics gel sekiran",
        "prix_max": 50,
        "couleurs": None,
        "type":     "chaussure",
    },
]

INTERVALLE_SECONDES      = 30
VINTED_DOMAINE           = "www.vinted.fr"
MAX_ARTICLES_PAR_REQUETE = 20   # On prend plus d'articles pour mieux filtrer

# ══════════════════════════════════════════════════════════════

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "fr-FR,fr;q=0.9",
    "Referer": f"https://{VINTED_DOMAINE}/",
    "Origin": f"https://{VINTED_DOMAINE}",
}

session = requests.Session()
session.headers.update(HEADERS)

articles_vus: set = set()


def get_vinted_token() -> bool:
    """Récupère un cookie de session Vinted."""
    try:
        r = session.get(f"https://{VINTED_DOMAINE}/", timeout=10)
        return r.status_code == 200
    except Exception as e:
        print(f"[ERREUR] Impossible de récupérer le token Vinted : {e}")
        return False


def chercher_articles(recherche: dict) -> list:
    """Interroge l'API Vinted et retourne la liste des articles bruts."""
    params = {
        "search_text": recherche["query"],
        "order":       "newest_first",
        "per_page":    MAX_ARTICLES_PAR_REQUETE,
        "price_to":    recherche["prix_max"],
    }

    try:
        url = f"https://{VINTED_DOMAINE}/api/v2/catalog/items"
        r = session.get(url, params=params, timeout=10)

        if r.status_code == 401:
            print("[INFO] Token expiré, renouvellement...")
            get_vinted_token()
            r = session.get(url, params=params, timeout=10)

        if r.status_code != 200:
            print(f"[ERREUR] Statut HTTP {r.status_code} pour '{recherche['query']}'")
            return []

        return r.json().get("items", [])

    except Exception as e:
        print(f"[ERREUR] Requête échouée pour '{recherche['query']}' : {e}")
        return []


def article_correspond(article: dict, recherche: dict) -> bool:
    """
    Filtre un article selon :
      - l'état (neuf / très bon état)
      - la taille (43/43.5 pour chaussures, M pour vêtements)
      - la couleur (si spécifiée dans la recherche)
    """
    # ── Filtre état ──────────────────────────────────────────
    status_id = article.get("status_id") or article.get("item_condition_id")
    if status_id is not None and int(status_id) not in ETATS_ACCEPTES:
        return False

    # ── Filtre taille ────────────────────────────────────────
    taille_brute = (article.get("size_title") or "").strip()

    if recherche["type"] == "chaussure":
        if not any(t in taille_brute for t in TAILLES_CHAUSSURES):
            return False
    elif recherche["type"] == "vetement":
        if taille_brute.upper() not in [t.upper() for t in TAILLES_VETEMENTS]:
            return False

    # ── Filtre couleur ───────────────────────────────────────
    couleurs = recherche.get("couleurs")
    if couleurs:
        titre_lower = (article.get("title") or "").lower()
        desc_lower  = (article.get("description") or "").lower()
        texte       = titre_lower + " " + desc_lower
        if not any(c.lower() in texte for c in couleurs):
            return False

    return True


def libelle_etat(status_id) -> str:
    """Retourne le libellé lisible de l'état."""
    etats = {
        6: "🆕 Neuf avec étiquette",
        1: "✨ Neuf sans étiquette",
        2: "👌 Très bon état",
        3: "👍 Bon état",
        4: "🙂 Satisfaisant",
    }
    try:
        return etats.get(int(status_id), f"État {status_id}")
    except Exception:
        return "État inconnu"


def envoyer_discord(article: dict, recherche: dict):
    """Envoie un embed Discord pour un nouvel article correspondant aux critères."""
    titre     = article.get("title", "Sans titre")
    prix      = article.get("price", "?")
    marque    = article.get("brand_title", "")
    taille    = article.get("size_title", "")
    status_id = article.get("status_id") or article.get("item_condition_id")
    url       = f"https://{VINTED_DOMAINE}/items/{article.get('id')}"
    photo_url = ""

    photos = article.get("photos", [])
    if photos:
        photo_url = photos[0].get("url", photos[0].get("full_size_url", ""))

    embed = {
        "title": f"🛍️ {titre}",
        "url":   url,
        "color": 0x09B1BA,
        "fields": [
            {"name": "💰 Prix",      "value": f"**{prix} €**",              "inline": True},
            {"name": "📐 Taille",    "value": taille or "Non précisée",      "inline": True},
            {"name": "🔍 Recherche", "value": recherche["query"],             "inline": True},
            {"name": "⭐ État",      "value": libelle_etat(status_id),        "inline": True},
        ],
        "footer": {
            "text": f"Vinted Bot • {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
        },
    }

    if marque:
        embed["fields"].append({"name": "👟 Marque", "value": marque, "inline": True})
    if photo_url:
        embed["thumbnail"] = {"url": photo_url}

    payload = {"username": "Vinted Bot 🛍️", "embeds": [embed]}

    try:
        r = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
        if r.status_code not in (200, 204):
            print(f"[ERREUR] Discord : statut {r.status_code} — {r.text}")
        else:
            print(f"[✅] {titre} — {prix} € — Taille {taille} — {libelle_etat(status_id)}")
    except Exception as e:
        print(f"[ERREUR] Envoi Discord échoué : {e}")


def verifier_configuration() -> bool:
    if DISCORD_WEBHOOK_URL == "COLLE_TON_WEBHOOK_DISCORD_ICI":
        print("❌ ERREUR : Webhook Discord non configuré !")
        print("   → Discord > Paramètres du salon > Intégrations > Webhooks > Copier l'URL")
        return False
    if not RECHERCHES:
        print("❌ ERREUR : La liste RECHERCHES est vide.")
        return False
    return True


def boucle_principale():
    print("=" * 60)
    print("   🛍️  VINTED DISCORD BOT — Démarrage")
    print("=" * 60)
    for r in RECHERCHES:
        couleurs = ", ".join(r["couleurs"]) if r.get("couleurs") else "toutes"
        tailles  = "43/43.5" if r["type"] == "chaussure" else "M"
        print(f"   🔍 {r['query']:<25} | max {r['prix_max']}€ | taille {tailles} | couleurs: {couleurs}")
    print(f"\n   États acceptés  : Neuf + Très bon état")
    print(f"   Intervalle      : {INTERVALLE_SECONDES}s")
    print("=" * 60)

    print("\n[INFO] Initialisation — chargement des articles existants...")
    get_vinted_token()
    for recherche in RECHERCHES:
        articles = chercher_articles(recherche)
        for article in articles:
            articles_vus.add(article["id"])
    print(f"[INFO] {len(articles_vus)} articles ignorés. Surveillance active !\n")

    while True:
        try:
            for recherche in RECHERCHES:
                articles = chercher_articles(recherche)
                nouveaux = [a for a in articles if a["id"] not in articles_vus]
                filtres  = [a for a in nouveaux if article_correspond(a, recherche)]

                # Marquer tous les nouveaux comme vus (même ceux filtrés)
                for article in nouveaux:
                    articles_vus.add(article["id"])

                for article in filtres:
                    envoyer_discord(article, recherche)

                ts = datetime.now().strftime("%H:%M:%S")
                if filtres:
                    print(f"[{ts}] {len(filtres)} nouvelle(s) annonce(s) pour '{recherche['query']}'")
                else:
                    print(f"[{ts}] Aucun résultat pour '{recherche['query']}'")

            time.sleep(INTERVALLE_SECONDES)

        except KeyboardInterrupt:
            print("\n\n[INFO] Bot arrêté. À bientôt ! 👋")
            break
        except Exception as e:
            print(f"[ERREUR] Inattendue : {e}. Reprise dans 60s...")
            time.sleep(60)


if __name__ == "__main__":
    if verifier_configuration():
        boucle_principale()
