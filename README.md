# 🚀 Auto CV Apply

Application automatique de candidatures aux offres d'emploi avec CV personnalisé par IA.

## ✨ Fonctionnalités

- 🔍 **Recherche multi-plateformes** : RemoteOK, Arbeitnow, Indeed, Adzuna, JSearch
- 🤖 **Optimisation IA** : Personnalisation du CV avec Google Gemini AI
- 📄 **Génération CV** : Export PDF et DOCX professionnels
- 📬 **Candidature automatique** : Envoi automatisé avec lettre de motivation
- 📊 **Suivi** : Historique et statistiques des candidatures
- ⚙️ **Configurable** : Filtres, mots-clés, score minimum

## 🛠️ Installation

### 1. Cloner le projet

```bash
git clone https://github.com/votre-username/auto_cv_applay.git
cd auto_cv_applay
```

### 2. Créer un environnement virtuel

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# ou
.\venv\Scripts\activate  # Windows
```

### 3. Installer les dépendances

```bash
pip install -r requirements.txt
```

### 4. Configuration

```bash
# Copier le fichier d'exemple
cp .env.example .env

# Éditer avec vos clés API
nano .env
```

## 🔑 Clés API (Gratuites)

### Google Gemini AI (Recommandé)
1. Aller sur [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Créer une clé API gratuite
3. Ajouter dans `.env` : `GEMINI_API_KEY=votre_clé`

### APIs de recherche d'emploi (Optionnel)
- **Adzuna** : [developer.adzuna.com](https://developer.adzuna.com/) - Gratuit
- **RapidAPI JSearch** : [rapidapi.com](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) - Gratuit (limité)
- **ScraperAPI** : [scraperapi.com](https://www.scraperapi.com/) - Gratuit (5000 requêtes/mois)

## 📝 Configuration du profil

Éditez `config/profile.json` avec vos informations :

```json
{
    "personal_info": {
        "name": "Votre Nom",
        "email": "email@example.com",
        "phone": "+33 6 00 00 00 00",
        "location": "Paris, France",
        "linkedin": "https://linkedin.com/in/votre-profil",
        "github": "https://github.com/votre-username"
    },
    "summary": "Votre résumé professionnel...",
    "experience": [...],
    "education": [...],
    "skills": {...}
}
```

## 🚀 Utilisation

### Rechercher des offres

```bash
# Recherche simple
python main.py search "python developer"

# Avec options
python main.py search "react,frontend" --location "Paris" --remote --limit 50
```

### Candidature automatique

```bash
# Mode test (recommandé pour commencer)
python main.py apply "python developer" --dry-run

# Mode réel (envoie les candidatures)
python main.py apply "python developer" --location "France" --max 10 --real
```

### Générer un CV personnalisé

```bash
python main.py generate-cv "Développeur Python Senior"
```

### Voir les statistiques

```bash
python main.py stats
```

### Voir l'historique

```bash
python main.py history --limit 20
python main.py history --status applied
```

### Tester la configuration

```bash
python main.py test
```

## 📁 Structure du projet

```
auto_cv_applay/
├── config/
│   ├── profile.json      # Votre profil CV
│   └── settings.json     # Paramètres de recherche
├── src/
│   ├── __init__.py
│   ├── config.py         # Chargement configuration
│   ├── job_scraper.py    # Recherche d'emplois
│   ├── cv_generator.py   # Génération CV avec IA
│   └── application_manager.py  # Gestion candidatures
├── output/
│   └── generated_cvs/    # CVs générés
├── data/
│   └── applications.json # Base de données candidatures
├── main.py               # Interface CLI
├── requirements.txt
├── .env.example
└── README.md
```

## 🔧 Options de recherche

### Sources disponibles

| Source | Type | Gratuit | Configuration |
|--------|------|---------|---------------|
| RemoteOK | API | ✅ Oui | Aucune |
| Arbeitnow | API | ✅ Oui | Aucune |
| Indeed | Scraping | ✅ Oui | ScraperAPI (optionnel) |
| Adzuna | API | ✅ Oui | Clé API |
| JSearch | API | ⚠️ Limité | RapidAPI Key |

### Paramètres settings.json

```json
{
    "search_settings": {
        "keywords": ["python developer", "backend"],
        "locations": ["Paris", "Remote"],
        "remote_only": false,
        "experience_levels": ["mid", "senior"],
        "exclude_keywords": ["stagiaire", "intern"]
    },
    "application_settings": {
        "max_applications_per_day": 30,
        "auto_apply": false,
        "dry_run": true
    },
    "cv_optimization": {
        "min_keyword_match_score": 0.3
    }
}
```

## 🤖 Comment fonctionne l'optimisation IA

1. **Analyse du poste** : Gemini AI extrait les mots-clés et compétences requises
2. **Matching** : Comparaison avec votre profil et calcul d'un score de compatibilité
3. **Optimisation** : 
   - Reformulation du résumé professionnel
   - Mise en avant des compétences pertinentes
   - Ajout de mots-clés ATS (Applicant Tracking System)
   - Suggestions d'amélioration
4. **Génération** : Création d'un CV PDF/DOCX optimisé

## ⚠️ Avertissements

- **Mode test** : Utilisez toujours `--dry-run` pour tester avant l'envoi réel
- **Limites API** : Respectez les limites des APIs gratuites
- **Qualité** : Vérifiez les CVs générés avant envoi
- **Éthique** : N'envoyez pas de candidatures massives non ciblées

## 📊 Exemple de sortie

```
╔═══════════════════════════════════════════════════════════╗
║       🎯 AUTO CV APPLY - Candidatures Automatiques        ║
╚═══════════════════════════════════════════════════════════╝

🔍 Recherche d'offres d'emploi...

✓ remoteok: 15 offres trouvées
✓ arbeitnow: 8 offres trouvées

Total: 20 offres uniques trouvées

📝 Optimisation du CV pour: Senior Python Developer
Score de compatibilité: 85%

💡 Recommandations:
  • Mettez en avant votre expérience Django
  • Ajoutez des métriques quantifiables

✓ CV PDF généré: output/generated_cvs/CV_Senior_Python_Developer_20231201.pdf
```

## 🤝 Contribution

Les contributions sont bienvenues ! N'hésitez pas à ouvrir une issue ou une pull request.

## 📄 Licence

MIT License

## 🙏 Remerciements

- [Google Gemini AI](https://deepmind.google/technologies/gemini/) pour l'IA
- [Rich](https://github.com/Textualize/rich) pour l'interface CLI
- [Typer](https://typer.tiangolo.com/) pour les commandes