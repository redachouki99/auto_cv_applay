#!/usr/bin/env python3
"""
Auto CV Apply - Interface en ligne de commande
Application automatique de candidatures avec CV personnalisé
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Config, config
from src.job_scraper import JobScraper, Job
from src.cv_generator import CVManager, CVGenerator
from src.application_manager import ApplicationManager, ApplicationStatus, run_auto_apply

app = typer.Typer(
    name="auto-cv-apply",
    help="🚀 Application automatique aux offres d'emploi avec CV personnalisé",
    add_completion=False
)

console = Console()


def show_banner():
    """Display application banner"""
    banner = """
    ╔═══════════════════════════════════════════════════════════╗
    ║       🎯 AUTO CV APPLY - Candidatures Automatiques        ║
    ║                                                           ║
    ║   Recherche d'emplois • CV personnalisé • Candidature    ║
    ╚═══════════════════════════════════════════════════════════╝
    """
    console.print(Panel(banner, style="bold blue"))


@app.command()
def search(
    keywords: str = typer.Argument(..., help="Mots-clés de recherche (séparés par des virgules)"),
    location: str = typer.Option("France", "--location", "-l", help="Lieu de recherche"),
    remote: bool = typer.Option(False, "--remote", "-r", help="Uniquement les offres en télétravail"),
    limit: int = typer.Option(30, "--limit", "-n", help="Nombre maximum d'offres"),
    sources: str = typer.Option("remoteok,arbeitnow", "--sources", "-s", help="Sources de recherche")
):
    """🔍 Rechercher des offres d'emploi"""
    
    show_banner()
    
    keyword_list = [k.strip() for k in keywords.split(",")]
    source_list = [s.strip() for s in sources.split(",")]
    
    console.print(f"\n[bold]Recherche:[/bold] {', '.join(keyword_list)}")
    console.print(f"[bold]Lieu:[/bold] {location}")
    console.print(f"[bold]Sources:[/bold] {', '.join(source_list)}\n")
    
    async def do_search():
        scraper = JobScraper()
        jobs = await scraper.search_all(
            keywords=keyword_list,
            location=location,
            sources=source_list,
            limit_per_source=limit
        )
        
        if remote:
            jobs = [j for j in jobs if j.remote]
        
        return jobs
    
    jobs = asyncio.run(do_search())
    
    if not jobs:
        console.print("[yellow]Aucune offre trouvée[/yellow]")
        return
    
    # Display results
    table = Table(title=f"📋 {len(jobs)} Offres Trouvées")
    
    table.add_column("#", style="dim", width=4)
    table.add_column("Poste", style="cyan", max_width=40)
    table.add_column("Entreprise", style="green", max_width=25)
    table.add_column("Lieu", style="yellow", max_width=20)
    table.add_column("Remote", style="magenta", width=8)
    table.add_column("Source", style="blue", width=10)
    
    for i, job in enumerate(jobs[:50], 1):
        table.add_row(
            str(i),
            job.title[:40],
            job.company[:25],
            job.location[:20],
            "✅" if job.remote else "❌",
            job.source
        )
    
    console.print(table)
    
    # Option to save results
    if Confirm.ask("\n💾 Sauvegarder les résultats?"):
        output_path = Path("output/search_results.json")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([j.to_dict() for j in jobs], f, indent=2, ensure_ascii=False)
        
        console.print(f"[green]✓ Résultats sauvegardés: {output_path}[/green]")


@app.command()
def apply(
    keywords: str = typer.Argument(..., help="Mots-clés de recherche"),
    location: str = typer.Option("France", "--location", "-l", help="Lieu"),
    max_apps: int = typer.Option(10, "--max", "-m", help="Nombre max de candidatures"),
    min_score: float = typer.Option(0.3, "--min-score", help="Score minimum (0-1)"),
    dry_run: bool = typer.Option(True, "--dry-run", help="Mode test (pas d'envoi réel)")
):
    """📬 Rechercher et postuler automatiquement"""
    
    show_banner()
    
    # Check configuration
    if not config.profile:
        console.print("[red]❌ Profil non configuré![/red]")
        console.print("Lancez d'abord: [cyan]python main.py setup[/cyan]")
        return
    
    if not config.gemini_api_key:
        console.print("[yellow]⚠ Clé API Gemini non configurée - Optimisation basique[/yellow]")
    
    keyword_list = [k.strip() for k in keywords.split(",")]
    
    console.print(f"\n[bold blue]🚀 Lancement de la candidature automatique[/bold blue]")
    console.print(f"[bold]Recherche:[/bold] {', '.join(keyword_list)}")
    console.print(f"[bold]Lieu:[/bold] {location}")
    console.print(f"[bold]Max candidatures:[/bold] {max_apps}")
    console.print(f"[bold]Score minimum:[/bold] {min_score:.0%}")
    console.print(f"[bold]Mode:[/bold] {'🔸 Test (dry run)' if dry_run else '🟢 Réel'}\n")
    
    if not dry_run:
        if not Confirm.ask("[yellow]⚠ Mode réel - Confirmer l'envoi des candidatures?[/yellow]"):
            console.print("Annulé")
            return
    
    # Convert profile to dict
    profile_dict = {
        "personal_info": {
            "name": config.profile.personal_info.name,
            "email": config.profile.personal_info.email,
            "phone": config.profile.personal_info.phone,
            "location": config.profile.personal_info.location,
            "linkedin": config.profile.personal_info.linkedin,
            "github": config.profile.personal_info.github,
            "portfolio": config.profile.personal_info.portfolio,
        },
        "summary": config.profile.summary,
        "experience": [
            {
                "title": exp.title,
                "company": exp.company,
                "location": exp.location,
                "start_date": exp.start_date,
                "end_date": exp.end_date,
                "description": exp.description,
                "achievements": exp.achievements,
                "keywords": exp.keywords
            }
            for exp in config.profile.experience
        ],
        "education": [
            {
                "degree": edu.degree,
                "school": edu.school,
                "location": edu.location,
                "graduation_year": edu.graduation_year,
                "details": edu.details
            }
            for edu in config.profile.education
        ],
        "skills": config.profile.skills,
        "certifications": config.profile.certifications,
        "languages": config.profile.languages
    }
    
    asyncio.run(run_auto_apply(
        profile=profile_dict,
        keywords=keyword_list,
        location=location,
        max_applications=max_apps,
        dry_run=dry_run
    ))


@app.command()
def generate_cv(
    job_title: str = typer.Argument(..., help="Titre du poste"),
    job_description: str = typer.Option("", "--desc", "-d", help="Description du poste"),
    output_format: str = typer.Option("pdf", "--format", "-f", help="Format: pdf, docx, both")
):
    """📄 Générer un CV personnalisé pour un poste"""
    
    show_banner()
    
    if not config.profile:
        console.print("[red]❌ Profil non configuré![/red]")
        return
    
    # Get job description interactively if not provided
    if not job_description:
        console.print("[yellow]Entrez la description du poste (terminez par une ligne vide):[/yellow]")
        lines = []
        while True:
            line = input()
            if not line:
                break
            lines.append(line)
        job_description = "\n".join(lines)
    
    # Load profile as dict
    with open("config/profile.json", "r", encoding="utf-8") as f:
        profile_dict = json.load(f)
    
    async def generate():
        manager = CVManager(profile_dict)
        cv_path, optimized = await manager.create_tailored_cv(
            job_title=job_title,
            job_description=job_description,
            output_format=output_format
        )
        return cv_path, optimized
    
    cv_path, optimized = asyncio.run(generate())
    
    console.print(f"\n[bold green]✅ CV généré avec succès![/bold green]")
    console.print(f"[cyan]Fichier: {cv_path}[/cyan]")
    console.print(f"\n[bold]Score de correspondance: {optimized.match_score:.0%}[/bold]")
    
    if optimized.skills_highlighted:
        console.print(f"\n[yellow]Compétences mises en avant:[/yellow]")
        console.print(f"  {', '.join(optimized.skills_highlighted)}")


@app.command()
def stats():
    """📊 Afficher les statistiques des candidatures"""
    
    show_banner()
    
    from src.application_manager import ApplicationDatabase
    
    db = ApplicationDatabase()
    stats = db.get_statistics()
    
    # Stats table
    table = Table(title="📊 Statistiques des Candidatures")
    
    table.add_column("Métrique", style="cyan")
    table.add_column("Valeur", style="green", justify="right")
    
    table.add_row("Total candidatures", str(stats["total"]))
    table.add_row("Envoyées", str(stats.get("applied", 0)))
    table.add_row("En attente", str(stats.get("pending", 0)))
    table.add_row("Entretiens obtenus", str(stats.get("interview", 0)))
    table.add_row("Refusées", str(stats.get("rejected", 0)))
    table.add_row("Cette semaine", str(stats["applications_this_week"]))
    table.add_row("Score moyen", f"{stats['avg_match_score']:.0%}")
    
    console.print(table)
    
    # Success rate
    if stats.get("applied", 0) > 0:
        success_rate = stats.get("interview", 0) / stats["applied"] * 100
        console.print(f"\n[bold]Taux de réponse positive: {success_rate:.1f}%[/bold]")


@app.command()
def history(
    status: str = typer.Option(None, "--status", "-s", help="Filtrer par status: applied, pending, interview, rejected"),
    limit: int = typer.Option(20, "--limit", "-n", help="Nombre de résultats")
):
    """📋 Afficher l'historique des candidatures"""
    
    show_banner()
    
    from src.application_manager import ApplicationDatabase, ApplicationStatus
    
    db = ApplicationDatabase()
    
    filter_status = None
    if status:
        try:
            filter_status = ApplicationStatus(status)
        except ValueError:
            console.print(f"[red]Status invalide: {status}[/red]")
            return
    
    apps = db.get_all_applications(filter_status)
    
    if not apps:
        console.print("[yellow]Aucune candidature trouvée[/yellow]")
        return
    
    table = Table(title=f"📋 Historique ({len(apps)} candidatures)")
    
    table.add_column("Date", style="dim", width=12)
    table.add_column("Poste", style="cyan", max_width=35)
    table.add_column("Entreprise", style="green", max_width=20)
    table.add_column("Score", style="yellow", width=8)
    table.add_column("Status", style="magenta", width=12)
    
    status_emoji = {
        "applied": "✅ Envoyée",
        "pending": "⏳ En attente",
        "interview": "🎯 Entretien",
        "rejected": "❌ Refusée",
        "skipped": "⏭️ Ignorée",
        "failed": "⚠️ Échec"
    }
    
    for app in apps[:limit]:
        date = app.get("applied_at", "")[:10] if app.get("applied_at") else "-"
        job = app.get("job", {})
        
        table.add_row(
            date,
            job.get("title", "")[:35],
            job.get("company", "")[:20],
            f"{app.get('match_score', 0):.0%}",
            status_emoji.get(app.get("status", ""), app.get("status", ""))
        )
    
    console.print(table)


@app.command()
def setup():
    """⚙️ Configuration initiale"""
    
    show_banner()
    
    console.print("[bold]Configuration de Auto CV Apply[/bold]\n")
    
    # Check .env
    env_path = Path(".env")
    if not env_path.exists():
        console.print("[yellow]Création du fichier .env...[/yellow]")
        
        gemini_key = Prompt.ask("Clé API Gemini (optionnel)", default="")
        
        with open(".env", "w") as f:
            f.write(f"GEMINI_API_KEY={gemini_key}\n")
            f.write("SCRAPER_API_KEY=\n")
            f.write("SMTP_EMAIL=\n")
            f.write("SMTP_PASSWORD=\n")
        
        console.print("[green]✓ Fichier .env créé[/green]")
    
    # Check profile
    profile_path = Path("config/profile.json")
    if profile_path.exists():
        if Confirm.ask("Profil existant trouvé. Le modifier?"):
            console.print("\n[cyan]Éditez le fichier config/profile.json[/cyan]")
    else:
        console.print("\n[yellow]Configurez votre profil dans config/profile.json[/yellow]")
    
    console.print("\n[bold green]✅ Configuration terminée![/bold green]")
    console.print("\nProchaines étapes:")
    console.print("  1. Éditez [cyan]config/profile.json[/cyan] avec vos informations")
    console.print("  2. Ajoutez votre clé Gemini API dans [cyan].env[/cyan]")
    console.print("  3. Lancez une recherche: [cyan]python main.py search 'python developer'[/cyan]")


@app.command()
def test():
    """🧪 Tester la configuration"""
    
    show_banner()
    
    console.print("[bold]Test de la configuration...[/bold]\n")
    
    errors = config.validate()
    
    if errors:
        console.print("[red]❌ Erreurs de configuration:[/red]")
        for error in errors:
            console.print(f"  • {error}")
    else:
        console.print("[green]✅ Configuration valide![/green]")
    
    # Test Gemini API
    if config.gemini_api_key:
        console.print("\n[yellow]Test API Gemini...[/yellow]")
        try:
            import google.generativeai as genai
            genai.configure(api_key=config.gemini_api_key)
            model = genai.GenerativeModel('gemini-pro')
            response = model.generate_content("Dis 'OK' si tu fonctionnes.")
            console.print(f"[green]✅ Gemini API: {response.text[:50]}...[/green]")
        except Exception as e:
            console.print(f"[red]❌ Gemini API: {e}[/red]")
    
    # Test job search
    console.print("\n[yellow]Test recherche d'emploi...[/yellow]")
    
    async def test_search():
        scraper = JobScraper()
        jobs = await scraper.search_all(
            keywords=["python"],
            location="France",
            sources=["remoteok"],
            limit_per_source=5
        )
        return jobs
    
    try:
        jobs = asyncio.run(test_search())
        console.print(f"[green]✅ Recherche: {len(jobs)} offres trouvées[/green]")
    except Exception as e:
        console.print(f"[red]❌ Recherche: {e}[/red]")


@app.callback()
def main():
    """
    🚀 Auto CV Apply - Candidatures automatiques aux offres d'emploi
    
    Recherche d'emplois sur plusieurs plateformes, personnalisation
    automatique du CV avec IA, et candidature automatisée.
    """
    pass


if __name__ == "__main__":
    app()
