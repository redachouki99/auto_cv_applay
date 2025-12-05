"""
Job Scraper Module - Multi-platform job search
Supports: LinkedIn, Indeed, Glassdoor, WelcomeToTheJungle, Adzuna API
"""

import asyncio
import aiohttp
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime
import json
import re
import time
from abc import ABC, abstractmethod
import os

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()


@dataclass
class Job:
    """Job listing data class"""
    id: str
    title: str
    company: str
    location: str
    description: str
    url: str
    salary: Optional[str] = None
    job_type: Optional[str] = None
    remote: bool = False
    posted_date: Optional[str] = None
    source: str = "unknown"
    keywords: List[str] = field(default_factory=list)
    requirements: List[str] = field(default_factory=list)
    match_score: float = 0.0
    
    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "description": self.description,
            "url": self.url,
            "salary": self.salary,
            "job_type": self.job_type,
            "remote": self.remote,
            "posted_date": self.posted_date,
            "source": self.source,
            "keywords": self.keywords,
            "requirements": self.requirements,
            "match_score": self.match_score
        }


class BaseScraper(ABC):
    """Base class for job scrapers"""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self.session = None
    
    @abstractmethod
    async def search(self, keywords: List[str], location: str, **kwargs) -> List[Job]:
        pass
    
    def _clean_text(self, text: str) -> str:
        """Clean HTML and normalize text"""
        if not text:
            return ""
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', ' ', text)
        # Normalize whitespace
        text = ' '.join(text.split())
        return text.strip()
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract technical keywords from job description"""
        tech_keywords = [
            # Languages
            "python", "javascript", "typescript", "java", "go", "rust", "c++", "c#",
            "ruby", "php", "swift", "kotlin", "scala", "r", "sql",
            # Frameworks
            "django", "flask", "fastapi", "react", "vue", "angular", "node.js",
            "spring", "express", "rails", "laravel", ".net",
            # Databases
            "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "cassandra",
            "dynamodb", "sqlite", "oracle", "sql server",
            # Cloud & DevOps
            "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ansible",
            "jenkins", "gitlab", "github actions", "ci/cd", "linux",
            # Tools & Concepts
            "git", "agile", "scrum", "rest", "graphql", "microservices", "api",
            "machine learning", "deep learning", "data science", "ai",
            # Soft skills
            "leadership", "communication", "teamwork", "problem solving"
        ]
        
        text_lower = text.lower()
        found = []
        for kw in tech_keywords:
            if kw in text_lower:
                found.append(kw)
        return found


class AdzunaScraper(BaseScraper):
    """Adzuna API Scraper - Free API with good coverage"""
    
    BASE_URL = "https://api.adzuna.com/v1/api/jobs"
    
    def __init__(self, app_id: str = None, app_key: str = None):
        super().__init__()
        # Free tier API credentials (limited requests)
        self.app_id = app_id or os.getenv("ADZUNA_APP_ID", "")
        self.app_key = app_key or os.getenv("ADZUNA_APP_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "fr", **kwargs) -> List[Job]:
        """Search jobs on Adzuna"""
        jobs = []
        
        if not self.app_id or not self.app_key:
            console.print("[yellow]⚠ Adzuna API credentials not configured[/yellow]")
            return jobs
        
        query = " ".join(keywords)
        country = self._get_country_code(location)
        
        url = f"{self.BASE_URL}/{country}/search/1"
        params = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "what": query,
            "where": location,
            "results_per_page": kwargs.get("limit", 50),
            "content-type": "application/json"
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("results", []):
                            job = Job(
                                id=item.get("id", ""),
                                title=item.get("title", ""),
                                company=item.get("company", {}).get("display_name", ""),
                                location=item.get("location", {}).get("display_name", ""),
                                description=self._clean_text(item.get("description", "")),
                                url=item.get("redirect_url", ""),
                                salary=self._format_salary(item),
                                remote="remote" in item.get("title", "").lower() or 
                                       "remote" in item.get("description", "").lower(),
                                posted_date=item.get("created", ""),
                                source="adzuna",
                                keywords=self._extract_keywords(item.get("description", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[red]Erreur Adzuna: {e}[/red]")
        
        return jobs
    
    def _get_country_code(self, location: str) -> str:
        """Map location to country code"""
        location_lower = location.lower()
        if "france" in location_lower or "paris" in location_lower:
            return "fr"
        elif "uk" in location_lower or "london" in location_lower:
            return "gb"
        elif "germany" in location_lower or "berlin" in location_lower:
            return "de"
        return "fr"
    
    def _format_salary(self, item: dict) -> Optional[str]:
        """Format salary range"""
        min_sal = item.get("salary_min")
        max_sal = item.get("salary_max")
        if min_sal and max_sal:
            return f"{int(min_sal):,}€ - {int(max_sal):,}€"
        elif min_sal:
            return f"À partir de {int(min_sal):,}€"
        return None


class IndeedScraper(BaseScraper):
    """Indeed Web Scraper using ScraperAPI or direct scraping"""
    
    def __init__(self, scraper_api_key: str = None):
        super().__init__(scraper_api_key)
        self.scraper_api_key = scraper_api_key or os.getenv("SCRAPER_API_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        """Search jobs on Indeed France"""
        jobs = []
        query = "+".join(keywords)
        
        # Indeed France URL
        base_url = f"https://fr.indeed.com/jobs?q={query}&l={location}"
        
        try:
            if self.scraper_api_key:
                # Use ScraperAPI for reliable scraping
                url = f"http://api.scraperapi.com?api_key={self.scraper_api_key}&url={base_url}"
            else:
                url = base_url
            
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        html = await response.text()
                        jobs = self._parse_indeed_html(html)
        except Exception as e:
            console.print(f"[red]Erreur Indeed: {e}[/red]")
        
        return jobs
    
    def _parse_indeed_html(self, html: str) -> List[Job]:
        """Parse Indeed HTML response"""
        jobs = []
        soup = BeautifulSoup(html, 'lxml')
        
        # Find job cards
        job_cards = soup.find_all('div', class_=re.compile(r'job_seen_beacon|jobsearch-ResultsList'))
        
        for card in job_cards[:50]:  # Limit to 50 jobs
            try:
                title_elem = card.find('h2', class_=re.compile(r'jobTitle'))
                company_elem = card.find('span', class_=re.compile(r'companyName'))
                location_elem = card.find('div', class_=re.compile(r'companyLocation'))
                link_elem = card.find('a', href=True)
                
                if title_elem and link_elem:
                    job = Job(
                        id=link_elem.get('data-jk', str(hash(title_elem.text))),
                        title=title_elem.text.strip(),
                        company=company_elem.text.strip() if company_elem else "Non spécifié",
                        location=location_elem.text.strip() if location_elem else "Non spécifié",
                        description="",  # Need to fetch individual page
                        url=f"https://fr.indeed.com{link_elem['href']}" if link_elem['href'].startswith('/') else link_elem['href'],
                        source="indeed"
                    )
                    jobs.append(job)
            except Exception:
                continue
        
        return jobs


class RemoteOKScraper(BaseScraper):
    """RemoteOK API Scraper - Free API for remote jobs"""
    
    BASE_URL = "https://remoteok.com/api"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        """Search remote jobs on RemoteOK"""
        jobs = []
        
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (compatible; AutoCVApply/1.0)"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # First item is metadata, skip it
                        for item in data[1:]:
                            # Filter by keywords
                            title_lower = item.get("position", "").lower()
                            tags = [t.lower() for t in item.get("tags", [])]
                            
                            if any(kw.lower() in title_lower or kw.lower() in tags for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", "")),
                                    title=item.get("position", ""),
                                    company=item.get("company", ""),
                                    location="Remote",
                                    description=self._clean_text(item.get("description", "")),
                                    url=item.get("url", ""),
                                    salary=item.get("salary", None),
                                    remote=True,
                                    posted_date=item.get("date", ""),
                                    source="remoteok",
                                    keywords=item.get("tags", [])
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[red]Erreur RemoteOK: {e}[/red]")
        
        return jobs[:kwargs.get("limit", 50)]


class GitHubJobsScraper(BaseScraper):
    """GitHub Jobs alternative using Arbeitnow API - Free"""
    
    BASE_URL = "https://www.arbeitnow.com/api/job-board-api"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        """Search jobs on Arbeitnow (GitHub Jobs alternative)"""
        jobs = []
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        for item in data.get("data", []):
                            title_lower = item.get("title", "").lower()
                            desc_lower = item.get("description", "").lower()
                            
                            # Filter by keywords
                            if any(kw.lower() in title_lower or kw.lower() in desc_lower for kw in keywords):
                                job = Job(
                                    id=item.get("slug", ""),
                                    title=item.get("title", ""),
                                    company=item.get("company_name", ""),
                                    location=item.get("location", ""),
                                    description=self._clean_text(item.get("description", "")),
                                    url=item.get("url", ""),
                                    remote=item.get("remote", False),
                                    posted_date=item.get("created_at", ""),
                                    source="arbeitnow",
                                    job_type="full-time" if not item.get("remote") else "remote",
                                    keywords=item.get("tags", [])
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[red]Erreur Arbeitnow: {e}[/red]")
        
        return jobs[:kwargs.get("limit", 50)]


class JSearchScraper(BaseScraper):
    """JSearch API on RapidAPI - Good free tier"""
    
    BASE_URL = "https://jsearch.p.rapidapi.com/search"
    
    def __init__(self, rapidapi_key: str = None):
        super().__init__()
        self.rapidapi_key = rapidapi_key or os.getenv("RAPIDAPI_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        """Search jobs using JSearch API"""
        jobs = []
        
        if not self.rapidapi_key:
            return jobs
        
        query = " ".join(keywords) + f" in {location}"
        
        headers = {
            "X-RapidAPI-Key": self.rapidapi_key,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com"
        }
        
        params = {
            "query": query,
            "page": "1",
            "num_pages": "1",
            "date_posted": "week"
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=headers, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        for item in data.get("data", []):
                            job = Job(
                                id=item.get("job_id", ""),
                                title=item.get("job_title", ""),
                                company=item.get("employer_name", ""),
                                location=f"{item.get('job_city', '')}, {item.get('job_country', '')}",
                                description=self._clean_text(item.get("job_description", "")),
                                url=item.get("job_apply_link", ""),
                                salary=self._format_jsearch_salary(item),
                                job_type=item.get("job_employment_type", ""),
                                remote=item.get("job_is_remote", False),
                                posted_date=item.get("job_posted_at_datetime_utc", ""),
                                source="jsearch",
                                keywords=self._extract_keywords(item.get("job_description", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[red]Erreur JSearch: {e}[/red]")
        
        return jobs
    
    def _format_jsearch_salary(self, item: dict) -> Optional[str]:
        """Format JSearch salary"""
        min_sal = item.get("job_min_salary")
        max_sal = item.get("job_max_salary")
        currency = item.get("job_salary_currency", "€")
        period = item.get("job_salary_period", "year")
        
        if min_sal and max_sal:
            return f"{currency}{int(min_sal):,} - {currency}{int(max_sal):,} / {period}"
        return None


class JobScraper:
    """Main job scraper that aggregates multiple sources"""
    
    def __init__(self, config=None):
        self.config = config
        self.scrapers = {
            "remoteok": RemoteOKScraper(),
            "arbeitnow": GitHubJobsScraper(),
            "adzuna": AdzunaScraper(),
            "indeed": IndeedScraper(os.getenv("SCRAPER_API_KEY")),
            "jsearch": JSearchScraper()
        }
    
    async def search_all(
        self,
        keywords: List[str],
        location: str = "France",
        sources: List[str] = None,
        limit_per_source: int = 30
    ) -> List[Job]:
        """Search jobs across all sources"""
        
        if sources is None:
            sources = ["remoteok", "arbeitnow"]  # Free sources by default
        
        all_jobs = []
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            for source in sources:
                if source in self.scrapers:
                    task = progress.add_task(f"Recherche sur {source}...", total=None)
                    
                    try:
                        scraper = self.scrapers[source]
                        jobs = await scraper.search(
                            keywords=keywords,
                            location=location,
                            limit=limit_per_source
                        )
                        all_jobs.extend(jobs)
                        console.print(f"[green]✓ {source}: {len(jobs)} offres trouvées[/green]")
                    except Exception as e:
                        console.print(f"[red]✗ {source}: Erreur - {e}[/red]")
                    
                    progress.remove_task(task)
        
        # Remove duplicates by title + company
        seen = set()
        unique_jobs = []
        for job in all_jobs:
            key = f"{job.title.lower()}|{job.company.lower()}"
            if key not in seen:
                seen.add(key)
                unique_jobs.append(job)
        
        console.print(f"\n[bold green]Total: {len(unique_jobs)} offres uniques trouvées[/bold green]")
        return unique_jobs
    
    def filter_jobs(
        self,
        jobs: List[Job],
        exclude_companies: List[str] = None,
        exclude_keywords: List[str] = None,
        remote_only: bool = False,
        min_match_score: float = 0.0
    ) -> List[Job]:
        """Filter jobs based on criteria"""
        
        filtered = []
        exclude_companies = [c.lower() for c in (exclude_companies or [])]
        exclude_keywords = [k.lower() for k in (exclude_keywords or [])]
        
        for job in jobs:
            # Exclude certain companies
            if job.company.lower() in exclude_companies:
                continue
            
            # Exclude certain keywords
            title_lower = job.title.lower()
            if any(kw in title_lower for kw in exclude_keywords):
                continue
            
            # Remote filter
            if remote_only and not job.remote:
                continue
            
            # Match score filter
            if job.match_score < min_match_score:
                continue
            
            filtered.append(job)
        
        return filtered
    
    def calculate_match_score(self, job: Job, user_skills: List[str]) -> float:
        """Calculate how well a job matches user skills"""
        if not job.keywords and not job.description:
            return 0.5  # Neutral score if no info
        
        user_skills_lower = [s.lower() for s in user_skills]
        job_keywords_lower = [k.lower() for k in job.keywords]
        
        # Also check description
        desc_lower = job.description.lower()
        
        matches = 0
        total = len(user_skills_lower)
        
        for skill in user_skills_lower:
            if skill in job_keywords_lower or skill in desc_lower:
                matches += 1
        
        return matches / total if total > 0 else 0.0


# Test function
async def test_scrapers():
    """Test job scrapers"""
    scraper = JobScraper()
    
    jobs = await scraper.search_all(
        keywords=["python", "developer"],
        location="France",
        sources=["remoteok", "arbeitnow"],
        limit_per_source=10
    )
    
    for job in jobs[:5]:
        console.print(f"\n[bold]{job.title}[/bold]")
        console.print(f"  Company: {job.company}")
        console.print(f"  Location: {job.location}")
        console.print(f"  Remote: {job.remote}")
        console.print(f"  Source: {job.source}")
        console.print(f"  URL: {job.url}")


if __name__ == "__main__":
    asyncio.run(test_scrapers())
