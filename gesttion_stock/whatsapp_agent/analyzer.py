import re
import unicodedata

CATEGORIES = {
    "produit_defectueux": {
        "label": "Produit défectueux",
        "keywords": [
            "defectueux", "defaillant", "tombe en panne", "en panne", "ne fonctionne plus",
            "ne marche plus", "ne s'allume plus", "casse", "cassee", "fissure", "fissuree",
            "ne charge plus", "grille", "hs", "mort", "morte", "plante", "bug",
        ],
        "reply": "Nous sommes désolés pour ce désagrément. Pouvez-vous nous envoyer une photo ou une vidéo du défaut, ainsi que votre numéro de commande ?",
    },
    "livraison": {
        "label": "Livraison",
        "keywords": [
            "livraison", "livre", "colis", "colissimo", "transporteur", "expedition",
            "pas recu", "pas encore recu", "retard", "en retard", "suivi", "adresse",
        ],
        "reply": "Nous vérifions votre livraison. Pouvez-vous nous confirmer votre numéro de commande et votre adresse de livraison ?",
    },
    "remboursement": {
        "label": "Remboursement",
        "keywords": [
            "rembours", "rembourse", "remboursement", "argent", "paiement", "preleve",
            "double prelevement", "facture", "avoir", "retour", "retourner",
        ],
        "reply": "Votre demande de remboursement est prise en compte. Merci de nous transmettre votre numéro de commande pour vérification.",
    },
    "produit_non_conforme": {
        "label": "Produit non conforme",
        "keywords": [
            "non conforme", "pas conforme", "different", "mauvaise couleur", "mauvaise taille",
            "pas le bon", "erreur", "incompatible", "manque", "piece manquante", "notice",
        ],
        "reply": "Nous sommes désolés pour cette erreur. Pouvez-vous envoyer une photo du produit reçu et de son emballage ?",
    },
    "sav_installation": {
        "label": "Installation / utilisation",
        "keywords": [
            "installer", "installation", "configurer", "configuration", "notice",
            "mode d'emploi", "comment utiliser", "appairage", "connecter", "brancher",
        ],
        "reply": "Nous pouvons vous aider. Quel est le modèle exact du produit et à quelle étape rencontrez-vous un blocage ?",
    },
}

URGENT_WORDS = [
    "urgent", "danger", "dangereux", "brule", "brulure", "fumee", "electrocute",
    "blesse", "incendie", "avocat", "signaler", "arnaque", "scandaleux",
]

HIGH_WORDS = [
    "tres decu", "decu", "deception", "inadmissible", "honteux", "nul",
    "remboursez", "ne recommande pas", "jamais", "colere", "enerve",
]

QUESTION_WORDS = ["?", "comment", "combien", "quel", "quelle", "est-ce", "disponible", "prix"]


def normalize(text):
    # Retirer les accents permet aux mots-clés français de matcher les variantes saisies.
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return text.lower().strip()


def extract_product_reference(text):
    patterns = [
        r"\b(?:ref(?:erence)?|sku|modele|produit)\s*[:#-]?\s*([a-z0-9][a-z0-9_/-]*\d[a-z0-9_/-]*)\b",
        r"\b([a-z]{1,5}[-/]?\d{2,}[a-z0-9/-]*)\b",
    ]
    normalized = normalize(text)
    for pattern in patterns:
        match = re.search(pattern, normalized, flags=re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return ""


def detect_category(normalized_text):
    scores = {}
    for category, config in CATEGORIES.items():
        scores[category] = sum(1 for word in config["keywords"] if word in normalized_text)
    # Les signaux explicites de panne priment sur les scores de mots-clés concurrents.
    if any(word in normalized_text for word in [
        "pris feu", "a pris feu", "prend feu", "brule", "fumee", "incendie",
        "tombe en panne", "en panne", "ne fonctionne plus", "ne marche plus",
        "ne s'allume plus", "ne charge plus", "defectueux", "casse", "cassee",
    ]):
        return "produit_defectueux"
    best_category = max(scores, key=scores.get)
    return best_category if scores[best_category] else "autre"


def detect_severity(normalized_text, category):
    if any(word in normalized_text for word in URGENT_WORDS) or any(
        word in normalized_text for word in ["pris feu", "a pris feu", "prend feu"]
    ):
        return "critique"
    if category in {"produit_defectueux", "remboursement", "produit_non_conforme", "livraison"}:
        if any(word in normalized_text for word in HIGH_WORDS):
            return "haute"
        return "moyenne"
    if any(word in normalized_text for word in HIGH_WORDS):
        return "haute"
    return "faible"


def analyze_message(text):
    normalized = normalize(text)
    category = detect_category(normalized)
    severity = detect_severity(normalized, category)
    product_ref = extract_product_reference(text)

    problem_signal = category != "autre"
    if category == "autre":
        problem_signal = any(word in normalized for word in (
            "probleme", "souci", "panne", "defectueux", "casse", "retour",
            "remboursement", "reclamation", "insatisfait", "aide",
        ))

    strong_problem_signals = (
        "probleme", "souci", "panne", "defectueux", "casse", "retour",
        "remboursement", "reclamation", "insatisfait", "pas recu",
        "ne fonctionne", "ne marche", "tombe", "non conforme",
        "en retard", "retard de livraison", "colis perdu", "perdu",
        "abime", "dangereux", "urgent",
    )
    has_question_signal = any(word in normalized for word in QUESTION_WORDS)
    has_strong_problem_signal = any(word in normalized for word in strong_problem_signals)
    # Une question informative seule ne crée pas de ticket, contrairement à une plainte formulée en question.
    is_question_only = has_question_signal and not has_strong_problem_signal
    is_issue = problem_signal and not is_question_only

    if category in CATEGORIES:
        label = CATEGORIES[category]["label"]
        suggested_reply = CATEGORIES[category]["reply"]
    else:
        label = "Autre demande"
        suggested_reply = "Merci pour votre message. Pouvez-vous préciser le produit concerné et le problème rencontré ?"

    summary = text.strip().replace("\n", " ")
    if len(summary) > 180:
        summary = summary[:177] + "..."

    return {
        "is_issue": is_issue,
        "category": category,
        "category_label": label,
        "severity": severity if is_issue else "faible",
        "product_ref": product_ref,
        "summary": summary,
        "suggested_reply": suggested_reply if is_issue else "",
    }
