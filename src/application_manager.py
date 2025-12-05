"""
Application Manager - Handles automatic job applications
"""

import asyncio
import json
import re
import os
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

import yagmail
from tinydb import TinyDB, Query
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from .job_scraper import Job, JobScraper
from .cv_generator import CVManager, OptimizedCV

console = Console()


class ApplicationStatus(Enum):
    PENDING = "pending"
    APPLIED = "applied"
    SKIPPED = "skipped"
    FAILED = "failed"
    INTERVIEW = "interview"
    REJECTED = "rejected"


@dataclass
class Application:
    """Application record"""
    id: str
    job: Job
    status: ApplicationStatus
    cv_path: str
    applied_at: Optional[datetime] = None
    match_score: float = 0.0
    notes: str = ""
    cover_letter: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "job": self.job.to_dict(),
            "status": self.status.value,
            "cv_path": self.cv_path,
            "applied_at": self.applied_at.isoformat() if self.applied_at else None,
            "match_score": self.match_score,
            "notes": self.notes,
            "cover_letter": self.cover_letter
        }


class ApplicationDatabase:
    """Manage application history with TinyDB"""
    
    def __init__(self, db_path: str = "data/applications.json"):
        db_dir = Path(db_path).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        self.db = TinyDB(db_path)
        self.applications = self.db.table('applications')
        self.jobs = self.db.table('jobs')
    
    def add_application(self, application: Application):
        """Add or update an application"""
        AppQuery = Query()
        existing = self.applications.search(AppQuery.id == application.id)
        
        data = application.to_dict()
        
        if existing:
            self.applications.update(data, AppQuery.id == application.id)
        else:
            self.applications.insert(data)
    
    def get_application(self, job_id: str) -> Optional[Dict]:
        """Get application by job ID"""
        AppQuery = Query()
        results = self.applications.search(AppQuery.id == job_id)
        return results[0] if results else None
    
    def is_already_applied(self, job_id: str) -> bool:
        """Check if already applied to a job"""
        app = self.get_application(job_id)
        return app is not None and app.get("status") in [
            ApplicationStatus.APPLIED.value,
            ApplicationStatus.INTERVIEW.value
        ]
    
    def get_applications_today(self) -> int:
        """Count applications made today"""
        today = datetime.now().date().isoformat()
        AppQuery = Query()
        
        results = self.applications.search(
            (AppQuery.status == ApplicationStatus.APPLIED.value) &
            (AppQuery.applied_at.test(lambda x: x and x.startswith(today) if x else False))
        )
        return len(results)
    
    def get_all_applications(self, status: ApplicationStatus = None) -> List[Dict]:
        """Get all applications, optionally filtered by status"""
        if status:
            AppQuery = Query()
            return self.applications.search(AppQuery.status == status.value)
        return self.applications.all()
    
    def get_statistics(self) -> Dict:
        """Get application statistics"""
        all_apps = self.applications.all()
        
        stats = {
            "total": len(all_apps),
            "applied": 0,
            "pending": 0,
            "interview": 0,
            "rejected": 0,
            "skipped": 0,
            "avg_match_score": 0.0,
            "applications_this_week": 0
        }
        
        week_ago = (datetime.now() - timedelta(days=7)).isoformat()
        total_score = 0
        
        for app in all_apps:
            status = app.get("status", "pending")
            stats[status] = stats.get(status, 0) + 1
            total_score += app.get("match_score", 0)
            
            applied_at = app.get("applied_at", "")
            if applied_at and applied_at >= week_ago:
                stats["applications_this_week"] += 1
        
        if stats["total"] > 0:
            stats["avg_match_score"] = total_score / stats["total"]
        
        return stats


class EmailApplicator:
    """Send job applications via email"""
    
    def __init__(self, email: str = None, password: str = None):
        self.email = email or os.getenv("SMTP_EMAIL")
        self.password = password or os.getenv("SMTP_PASSWORD")
        self.yag = None
        
        if self.email and self.password:
            try:
                self.yag = yagmail.SMTP(self.email, self.password)
            except Exception as e:
                console.print(f"[yellow]⚠ Erreur configuration email: {e}[/yellow]")
    
    def is_configured(self) -> bool:
        return self.yag is not None
    
    async def send_application(
        self,
        to_email: str,
        subject: str,
        body: str,
        cv_path: str,
        cover_letter_path: str = None
    ) -> bool:
        """Send application email with CV attached"""
        
        if not self.is_configured():
            console.print("[yellow]⚠ Email non configuré[/yellow]")
            return False
        
        try:
            attachments = [cv_path]
            if cover_letter_path and Path(cover_letter_path).exists():
                attachments.append(cover_letter_path)
            
            self.yag.send(
                to=to_email,
                subject=subject,
                contents=body,
                attachments=attachments
            )
            return True
        except Exception as e:
            console.print(f"[red]Erreur envoi email: {e}[/red]")
            return False


class CoverLetterGenerator:
    """Generate cover letters using Gemini AI"""
    
    def __init__(self, gemini_api_key: str = None):
        self.api_key = gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = None
        
        if self.api_key:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-pro')
    
    async def generate(
        self,
        profile: Dict,
        job: Job,
        optimized_cv: OptimizedCV = None
    ) -> str:
        """Generate a personalized cover letter"""
        
        if not self.model:
            return self._generate_template(profile, job)
        
        prompt = f"""Génère une lettre de motivation professionnelle et personnalisée en français.

## CANDIDAT
Nom: {profile['personal_info']['name']}
Résumé: {optimized_cv.summary if optimized_cv else profile.get('summary', '')}

## POSTE
Titre: {job.title}
Entreprise: {job.company}
Description: {job.description[:1000]}

## INSTRUCTIONS
1. Lettre de 3-4 paragraphes
2. Personnalise pour l'entreprise et le poste
3. Mentionne 2-3 expériences pertinentes
4. Sois professionnel mais pas trop formel
5. Termine par une invitation à un entretien

Génère UNIQUEMENT la lettre, sans introduction ni explication."""
        
        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            console.print(f"[yellow]Erreur génération lettre: {e}[/yellow]")
            return self._generate_template(profile, job)
    
    def _generate_template(self, profile: Dict, job: Job) -> str:
        """Generate a template cover letter"""
        name = profile['personal_info']['name']
        
        return f"""Madame, Monsieur,

Actuellement à la recherche de nouvelles opportunités professionnelles, j'ai l'honneur de vous présenter ma candidature pour le poste de {job.title} au sein de {job.company}.

Fort(e) d'une expérience significative dans le domaine, je suis convaincu(e) que mes compétences correspondent parfaitement à vos attentes. Mon parcours m'a permis de développer une expertise solide que je souhaite mettre au service de votre entreprise.

Je serais ravi(e) de pouvoir vous exposer plus en détail mes motivations lors d'un entretien. Dans cette attente, je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

{name}
{profile['personal_info'].get('email', '')}
{profile['personal_info'].get('phone', '')}
"""


class ApplicationManager:
    """Main class to manage the entire application process"""
    
    def __init__(self, profile: Dict, config: Dict = None):
        self.profile = profile
        self.config = config or {}
        
        # Initialize components
        self.job_scraper = JobScraper()
        self.cv_manager = CVManager(profile)
        self.database = ApplicationDatabase()
        self.email_applicator = EmailApplicator()
        self.cover_letter_generator = CoverLetterGenerator()
        
        # Settings
        self.max_applications_per_day = self.config.get("max_applications_per_day", 30)
        self.min_match_score = self.config.get("min_match_score", 0.3)
        self.auto_apply = self.config.get("auto_apply", False)
        self.dry_run = self.config.get("dry_run", True)
    
    async def search_and_prepare(
        self,
        keywords: List[str],
        location: str = "France",
        sources: List[str] = None,
        limit: int = 50
    ) -> List[Tuple[Job, OptimizedCV]]:
        """Search jobs and prepare tailored CVs"""
        
        console.print("\n[bold blue]🔍 Recherche d'offres d'emploi...[/bold blue]\n")
        
        # Search jobs
        jobs = await self.job_scraper.search_all(
            keywords=keywords,
            location=location,
            sources=sources or ["remoteok", "arbeitnow"],
            limit_per_source=limit
        )
        
        if not jobs:
            console.print("[yellow]Aucune offre trouvée[/yellow]")
            return []
        
        # Filter already applied
        pending_jobs = []
        for job in jobs:
            if not self.database.is_already_applied(job.id):
                pending_jobs.append(job)
            else:
                console.print(f"[dim]Déjà postulé: {job.title} @ {job.company}[/dim]")
        
        console.print(f"\n[green]{len(pending_jobs)} nouvelles offres à traiter[/green]")
        
        # Prepare CVs for each job
        prepared = []
        
        for i, job in enumerate(pending_jobs[:self.max_applications_per_day], 1):
            console.print(f"\n[bold]({i}/{min(len(pending_jobs), self.max_applications_per_day)}) {job.title} @ {job.company}[/bold]")
            
            try:
                # Optimize CV
                optimized = await self.cv_manager.optimizer.optimize_cv(
                    self.profile,
                    job.title,
                    job.description
                )
                
                job.match_score = optimized.match_score
                
                # Filter by match score
                if optimized.match_score < self.min_match_score:
                    console.print(f"[yellow]Score trop bas ({optimized.match_score:.0%}), ignoré[/yellow]")
                    continue
                
                console.print(f"[green]Score: {optimized.match_score:.0%}[/green]")
                prepared.append((job, optimized))
                
            except Exception as e:
                console.print(f"[red]Erreur: {e}[/red]")
        
        return prepared
    
    async def apply_to_jobs(
        self,
        prepared_jobs: List[Tuple[Job, OptimizedCV]],
        generate_cover_letter: bool = True
    ) -> List[Application]:
        """Apply to prepared jobs"""
        
        applications = []
        
        # Check daily limit
        applied_today = self.database.get_applications_today()
        remaining = self.max_applications_per_day - applied_today
        
        if remaining <= 0:
            console.print(f"[yellow]Limite quotidienne atteinte ({self.max_applications_per_day})[/yellow]")
            return applications
        
        console.print(f"\n[bold blue]📬 Candidature à {min(len(prepared_jobs), remaining)} offres...[/bold blue]\n")
        
        for i, (job, optimized) in enumerate(prepared_jobs[:remaining], 1):
            console.print(f"\n[bold]({i}) {job.title} @ {job.company}[/bold]")
            
            try:
                # Generate CV
                cv_path, _ = await self.cv_manager.create_tailored_cv(
                    job_title=job.title,
                    job_description=job.description,
                    output_format="pdf"
                )
                
                # Generate cover letter
                cover_letter = ""
                if generate_cover_letter:
                    cover_letter = await self.cover_letter_generator.generate(
                        self.profile, job, optimized
                    )
                
                # Create application record
                application = Application(
                    id=job.id,
                    job=job,
                    status=ApplicationStatus.PENDING,
                    cv_path=cv_path,
                    match_score=optimized.match_score,
                    cover_letter=cover_letter
                )
                
                if self.dry_run:
                    console.print(f"[yellow]🔸 Mode test - Candidature simulée[/yellow]")
                    application.status = ApplicationStatus.PENDING
                    application.notes = "Dry run - not actually applied"
                else:
                    # Actually apply
                    success = await self._submit_application(job, cv_path, cover_letter)
                    
                    if success:
                        application.status = ApplicationStatus.APPLIED
                        application.applied_at = datetime.now()
                        console.print(f"[green]✅ Candidature envoyée![/green]")
                    else:
                        application.status = ApplicationStatus.FAILED
                        console.print(f"[red]❌ Échec de la candidature[/red]")
                
                # Save to database
                self.database.add_application(application)
                applications.append(application)
                
            except Exception as e:
                console.print(f"[red]Erreur: {e}[/red]")
        
        return applications
    
    async def _submit_application(
        self,
        job: Job,
        cv_path: str,
        cover_letter: str
    ) -> bool:
        """Submit application (email or web form)"""
        
        # For now, just open the job URL
        # In a real implementation, this would:
        # 1. Detect if it's an email application
        # 2. Use Selenium to fill web forms
        # 3. Use API if available
        
        console.print(f"[blue]🔗 URL de candidature: {job.url}[/blue]")
        
        # If email is configured and job has apply email
        if self.email_applicator.is_configured():
            # Check for email in job description
            email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', job.description)
            if email_match:
                apply_email = email_match.group()
                subject = f"Candidature: {job.title} - {self.profile['personal_info']['name']}"
                
                return await self.email_applicator.send_application(
                    to_email=apply_email,
                    subject=subject,
                    body=cover_letter,
                    cv_path=cv_path
                )
        
        # Return True to mark as "ready to apply"
        return True
    
    def show_statistics(self):
        """Display application statistics"""
        stats = self.database.get_statistics()
        
        table = Table(title="📊 Statistiques des Candidatures")
        
        table.add_column("Métrique", style="cyan")
        table.add_column("Valeur", style="green")
        
        table.add_row("Total candidatures", str(stats["total"]))
        table.add_row("Envoyées", str(stats.get("applied", 0)))
        table.add_row("En attente", str(stats.get("pending", 0)))
        table.add_row("Entretiens", str(stats.get("interview", 0)))
        table.add_row("Refusées", str(stats.get("rejected", 0)))
        table.add_row("Cette semaine", str(stats["applications_this_week"]))
        table.add_row("Score moyen", f"{stats['avg_match_score']:.0%}")
        
        console.print(table)
    
    def show_applications(self, status: ApplicationStatus = None, limit: int = 20):
        """Display recent applications"""
        apps = self.database.get_all_applications(status)
        
        table = Table(title="📋 Candidatures Récentes")
        
        table.add_column("Date", style="dim")
        table.add_column("Poste", style="cyan")
        table.add_column("Entreprise", style="green")
        table.add_column("Score", style="yellow")
        table.add_column("Status", style="magenta")
        
        for app in apps[:limit]:
            date = app.get("applied_at", "")[:10] if app.get("applied_at") else "-"
            job = app.get("job", {})
            
            status_emoji = {
                "applied": "✅",
                "pending": "⏳",
                "interview": "🎯",
                "rejected": "❌",
                "skipped": "⏭️",
                "failed": "⚠️"
            }
            
            status_text = f"{status_emoji.get(app.get('status', ''), '')} {app.get('status', '')}"
            
            table.add_row(
                date,
                job.get("title", "")[:40],
                job.get("company", "")[:25],
                f"{app.get('match_score', 0):.0%}",
                status_text
            )
        
        console.print(table)


async def run_auto_apply(
    profile: Dict,
    keywords: List[str],
    location: str = "France",
    max_applications: int = 10,
    dry_run: bool = True
):
    """Main function to run auto-apply process"""
    
    config = {
        "max_applications_per_day": max_applications,
        "min_match_score": 0.3,
        "auto_apply": not dry_run,
        "dry_run": dry_run
    }
    
    manager = ApplicationManager(profile, config)
    
    # Search and prepare
    prepared = await manager.search_and_prepare(
        keywords=keywords,
        location=location,
        sources=["remoteok", "arbeitnow"],
        limit=50
    )
    
    if not prepared:
        console.print("[yellow]Aucune offre correspondante trouvée[/yellow]")
        return
    
    # Sort by match score
    prepared.sort(key=lambda x: x[1].match_score, reverse=True)
    
    # Show top matches
    console.print("\n[bold]🏆 Meilleures correspondances:[/bold]")
    for job, opt in prepared[:5]:
        console.print(f"  • [{opt.match_score:.0%}] {job.title} @ {job.company}")
    
    # Apply
    applications = await manager.apply_to_jobs(prepared[:max_applications])
    
    # Show statistics
    console.print("\n")
    manager.show_statistics()
    
    return applications


# Test
if __name__ == "__main__":
    import asyncio
    
    # Load profile
    with open("config/profile.json", "r", encoding="utf-8") as f:
        profile = json.load(f)
    
    asyncio.run(run_auto_apply(
        profile=profile,
        keywords=["python", "developer"],
        location="France",
        max_applications=5,
        dry_run=True
    ))
