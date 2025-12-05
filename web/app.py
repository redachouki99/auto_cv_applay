"""
Auto CV Apply - Interface Web Flask
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for, flash
from flask_cors import CORS

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Config
from src.job_scraper import JobScraper, Job
from src.cv_generator import CVManager, CVGenerator
from src.application_manager import ApplicationManager, ApplicationDatabase, ApplicationStatus
from src.deep_scraper import DeepJobScraper

app = Flask(__name__)
app.secret_key = os.urandom(24)
CORS(app)

# Initialize components
config = Config()
db = ApplicationDatabase()


def async_route(f):
    """Decorator to run async functions in Flask"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        return asyncio.run(f(*args, **kwargs))
    return wrapper


def load_profile():
    """Load user profile"""
    profile_path = Path("config/profile.json")
    if profile_path.exists():
        with open(profile_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def load_settings():
    """Load settings"""
    settings_path = Path("config/settings.json")
    if settings_path.exists():
        with open(settings_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


# ============ ROUTES ============

@app.route("/")
def index():
    """Dashboard principal"""
    stats = db.get_statistics()
    recent_apps = db.get_all_applications()[:5]
    profile = load_profile()
    
    return render_template("index.html", 
                          stats=stats, 
                          recent_apps=recent_apps,
                          profile=profile,
                          has_gemini=bool(os.getenv("GEMINI_API_KEY")))


@app.route("/search", methods=["GET", "POST"])
@async_route
async def search_jobs():
    """Page de recherche d'emplois"""
    jobs = []
    keywords = ""
    country = "France"
    city = ""
    location = "France"
    deep_mode = False
    source_stats = {}
    error_msg = None
    
    if request.method == "POST":
        keywords = request.form.get("keywords", "")
        country = request.form.get("country", "France")
        city = request.form.get("city", "").strip()
        remote_only = request.form.get("remote_only") == "on"
        deep_mode = request.form.get("deep_mode") == "on"
        sources = request.form.getlist("sources") or ["remoteok", "arbeitnow"]
        deep_sources = request.form.getlist("deep_sources")
        
        # Build location string from country and city
        if country == "Worldwide":
            location = city if city else ""
        elif city:
            location = f"{city}, {country}"
        else:
            location = country
        
        if keywords:
            # Split by comma or space for flexibility
            keyword_list = []
            for k in keywords.replace(",", " ").split():
                k = k.strip()
                if k and len(k) > 1:
                    keyword_list.append(k)
            
            if not keyword_list:
                keyword_list = [keywords.strip()]
            
            try:
                if deep_mode:
                    # Use deep scraper with selected sources
                    deep_scraper = DeepJobScraper()
                    
                    # Determine if web scraping is needed
                    web_sources = {"linkedin", "indeed", "glassdoor", "wttj", "stackoverflow", "wellfound"}
                    selected_sources = deep_sources if deep_sources else None
                    include_web = any(s in web_sources for s in (deep_sources or []))
                    
                    jobs, source_stats = await asyncio.wait_for(
                        deep_scraper.search_all_with_stats(
                            keywords=keyword_list,
                            location=location,
                            sources=selected_sources,
                            include_web_scraping=include_web
                        ),
                        timeout=90.0 if include_web else 45.0
                    )
                else:
                    # Use standard scraper
                    scraper = JobScraper()
                    jobs = await asyncio.wait_for(
                        scraper.search_all(
                            keywords=keyword_list,
                            location=location,
                            sources=sources,
                            limit_per_source=30
                        ),
                        timeout=30.0
                    )
            except asyncio.TimeoutError:
                error_msg = "La recherche a pris trop de temps. Essayez avec moins de sources."
                jobs = []
            except Exception as e:
                error_msg = f"Erreur: {str(e)[:100]}"
                jobs = []
            
            if remote_only and jobs:
                jobs = [j for j in jobs if (isinstance(j, dict) and j.get("remote")) or (hasattr(j, "remote") and j.remote)]
            
            # Convert to dict for template
            jobs = [j.to_dict() if hasattr(j, "to_dict") else j for j in jobs]
    
    return render_template("search.html", 
                          jobs=jobs, 
                          keywords=keywords,
                          country=country,
                          city=city,
                          location=location,
                          deep_mode=deep_mode,
                          source_stats=source_stats,
                          error_msg=error_msg)


@app.route("/api/search", methods=["POST"])
@async_route
async def api_search():
    """API endpoint for job search"""
    data = request.json
    keywords = data.get("keywords", [])
    location = data.get("location", "France")
    sources = data.get("sources", ["remoteok", "arbeitnow"])
    remote_only = data.get("remote_only", False)
    deep_mode = data.get("deep_mode", False)
    
    if isinstance(keywords, str):
        keywords = [k.strip() for k in keywords.split(",")]
    
    if deep_mode:
        # Use deep scraper
        deep_scraper = DeepJobScraper()
        jobs, source_stats = await deep_scraper.search_all_with_stats(
            keywords=keywords,
            location=location
        )
        if remote_only:
            jobs = [j for j in jobs if j.get("remote")]
        
        return jsonify({
            "success": True,
            "count": len(jobs),
            "jobs": jobs,
            "source_stats": source_stats
        })
    else:
        # Standard scraper
        scraper = JobScraper()
        jobs = await scraper.search_all(
            keywords=keywords,
            location=location,
            sources=sources,
            limit_per_source=30
        )
        
        if remote_only:
            jobs = [j for j in jobs if j.remote]
        
        return jsonify({
            "success": True,
            "count": len(jobs),
            "jobs": [j.to_dict() for j in jobs]
        })


@app.route("/generate-cv", methods=["GET", "POST"])
@async_route
async def generate_cv():
    """Page de génération de CV"""
    profile = load_profile()
    result = None
    
    if not profile:
        flash("Veuillez d'abord configurer votre profil", "error")
        return redirect(url_for("profile"))
    
    if request.method == "POST":
        job_title = request.form.get("job_title", "")
        job_description = request.form.get("job_description", "")
        output_format = request.form.get("format", "pdf")
        
        if job_title:
            manager = CVManager(profile)
            cv_path, optimized = await manager.create_tailored_cv(
                job_title=job_title,
                job_description=job_description,
                output_format=output_format
            )
            
            result = {
                "cv_path": cv_path,
                "match_score": optimized.match_score,
                "skills_highlighted": optimized.skills_highlighted,
                "keywords_added": optimized.keywords_added,
                "recommendations": optimized.recommendations
            }
    
    return render_template("generate_cv.html", profile=profile, result=result)


@app.route("/api/generate-cv", methods=["POST"])
@async_route
async def api_generate_cv():
    """API endpoint for CV generation"""
    profile = load_profile()
    if not profile:
        return jsonify({"success": False, "error": "Profile not configured"})
    
    data = request.json
    job_title = data.get("job_title", "")
    job_description = data.get("job_description", "")
    output_format = data.get("format", "pdf")
    
    manager = CVManager(profile)
    cv_path, optimized = await manager.create_tailored_cv(
        job_title=job_title,
        job_description=job_description,
        output_format=output_format
    )
    
    return jsonify({
        "success": True,
        "cv_path": cv_path,
        "match_score": optimized.match_score,
        "skills_highlighted": optimized.skills_highlighted,
        "recommendations": optimized.recommendations
    })


@app.route("/apply", methods=["GET", "POST"])
@async_route
async def auto_apply():
    """Page de candidature automatique"""
    profile = load_profile()
    results = None
    
    if not profile:
        flash("Veuillez d'abord configurer votre profil", "error")
        return redirect(url_for("profile"))
    
    if request.method == "POST":
        keywords = request.form.get("keywords", "")
        location = request.form.get("location", "France")
        max_apps = int(request.form.get("max_apps", 10))
        min_score = float(request.form.get("min_score", 0.3))
        dry_run = request.form.get("dry_run") == "on"
        
        keyword_list = [k.strip() for k in keywords.split(",")]
        
        config = {
            "max_applications_per_day": max_apps,
            "min_match_score": min_score,
            "auto_apply": not dry_run,
            "dry_run": dry_run
        }
        
        manager = ApplicationManager(profile, config)
        
        # Search and prepare
        prepared = await manager.search_and_prepare(
            keywords=keyword_list,
            location=location,
            sources=["remoteok", "arbeitnow"],
            limit=50
        )
        
        # Apply
        applications = await manager.apply_to_jobs(prepared[:max_apps])
        
        results = {
            "total_found": len(prepared),
            "applied": len(applications),
            "applications": [app.to_dict() for app in applications]
        }
    
    return render_template("apply.html", profile=profile, results=results)


@app.route("/applications")
def applications():
    """Liste des candidatures"""
    status_filter = request.args.get("status")
    
    if status_filter:
        try:
            status = ApplicationStatus(status_filter)
            apps = db.get_all_applications(status)
        except ValueError:
            apps = db.get_all_applications()
    else:
        apps = db.get_all_applications()
    
    stats = db.get_statistics()
    
    return render_template("applications.html", 
                          applications=apps, 
                          stats=stats,
                          current_filter=status_filter)


@app.route("/profile", methods=["GET", "POST"])
def profile():
    """Page de configuration du profil"""
    profile_data = load_profile()
    
    if request.method == "POST":
        # Get form data
        new_profile = {
            "personal_info": {
                "name": request.form.get("name", ""),
                "email": request.form.get("email", ""),
                "phone": request.form.get("phone", ""),
                "location": request.form.get("location", ""),
                "linkedin": request.form.get("linkedin", ""),
                "github": request.form.get("github", ""),
                "portfolio": request.form.get("portfolio", "")
            },
            "summary": request.form.get("summary", ""),
            "experience": json.loads(request.form.get("experience", "[]")),
            "education": json.loads(request.form.get("education", "[]")),
            "skills": json.loads(request.form.get("skills", "{}")),
            "certifications": json.loads(request.form.get("certifications", "[]")),
            "languages": json.loads(request.form.get("languages", "[]"))
        }
        
        # Save profile
        with open("config/profile.json", "w", encoding="utf-8") as f:
            json.dump(new_profile, f, indent=4, ensure_ascii=False)
        
        flash("Profil sauvegardé avec succès!", "success")
        profile_data = new_profile
    
    return render_template("profile.html", profile=profile_data)


@app.route("/settings", methods=["GET", "POST"])
def settings():
    """Page des paramètres"""
    settings_data = load_settings()
    
    if request.method == "POST":
        new_settings = {
            "search_settings": {
                "keywords": [k.strip() for k in request.form.get("keywords", "").split(",")],
                "locations": [l.strip() for l in request.form.get("locations", "").split(",")],
                "remote_only": request.form.get("remote_only") == "on",
                "exclude_keywords": [k.strip() for k in request.form.get("exclude_keywords", "").split(",")]
            },
            "application_settings": {
                "max_applications_per_day": int(request.form.get("max_apps", 30)),
                "auto_apply": request.form.get("auto_apply") == "on",
                "dry_run": request.form.get("dry_run") == "on"
            },
            "cv_optimization": {
                "min_keyword_match_score": float(request.form.get("min_score", 0.3))
            }
        }
        
        with open("config/settings.json", "w", encoding="utf-8") as f:
            json.dump(new_settings, f, indent=4, ensure_ascii=False)
        
        flash("Paramètres sauvegardés!", "success")
        settings_data = new_settings
    
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    
    return render_template("settings.html", 
                          settings=settings_data,
                          has_gemini=bool(gemini_key))


@app.route("/download/<path:filename>")
def download_file(filename):
    """Download generated CV"""
    file_path = Path(filename)
    if file_path.exists():
        return send_file(file_path, as_attachment=True)
    return "File not found", 404


@app.route("/api/stats")
def api_stats():
    """API endpoint for statistics"""
    stats = db.get_statistics()
    return jsonify(stats)


# ============ ERROR HANDLERS ============

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", error="Page non trouvée"), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", error="Erreur serveur"), 500


if __name__ == "__main__":
    print("\n🚀 Auto CV Apply - Interface Web")
    print("=" * 40)
    print("Ouvrez http://localhost:5000 dans votre navigateur")
    print("=" * 40 + "\n")
    
    app.run(debug=True, host="0.0.0.0", port=5000)
