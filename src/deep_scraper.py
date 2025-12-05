"""
Deep Job Scraper - Recherche approfondie sur de nombreuses sources
Supporte: APIs gratuites, scraping web, agrégateurs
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
import os
import hashlib
from abc import ABC, abstractmethod
from urllib.parse import quote, urlencode

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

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
    
    SCRAPER_API_KEY = os.getenv("SCRAPER_API_KEY", "88b40956a056fdeafbcb3c0bbd7e5f7b")
    SCRAPER_API_URL = "http://api.scraperapi.com"
    
    def __init__(self, api_key: Optional[str] = None, use_scraper_api: bool = False):
        self.api_key = api_key
        self.use_scraper_api = use_scraper_api
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/html, */*",
            "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
        }
    
    def get_scraper_url(self, target_url: str, render_js: bool = False) -> str:
        """Build ScraperAPI URL for bypassing blocks"""
        params = {
            "api_key": self.SCRAPER_API_KEY,
            "url": target_url,
            "country_code": "us"
        }
        if render_js:
            params["render"] = "true"
        return f"{self.SCRAPER_API_URL}?{urlencode(params)}"
    
    async def fetch_with_scraper_api(self, session: aiohttp.ClientSession, url: str, render_js: bool = False) -> str:
        """Fetch URL using ScraperAPI proxy"""
        scraper_url = self.get_scraper_url(url, render_js)
        async with session.get(scraper_url, timeout=aiohttp.ClientTimeout(total=60)) as resp:
            if resp.status == 200:
                return await resp.text()
        return ""
    
    @abstractmethod
    async def search(self, keywords: List[str], location: str, **kwargs) -> List[Job]:
        pass
    
    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        text = re.sub(r'<[^>]+>', ' ', text)
        text = ' '.join(text.split())
        return text.strip()
    
    def _generate_id(self, *args) -> str:
        """Generate unique ID from job attributes"""
        content = "|".join(str(a) for a in args)
        return hashlib.md5(content.encode()).hexdigest()[:12]
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract technical keywords from job description"""
        tech_keywords = [
            # Programming Languages
            "python", "javascript", "typescript", "java", "c++", "c#", "go", "golang",
            "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "matlab", "perl",
            "haskell", "clojure", "elixir", "dart", "lua", "shell", "bash", "powershell",
            # Frontend
            "react", "reactjs", "vue", "vuejs", "angular", "svelte", "next.js", "nextjs",
            "nuxt", "gatsby", "html", "css", "sass", "less", "tailwind", "bootstrap",
            "webpack", "vite", "redux", "mobx", "graphql", "apollo",
            # Backend
            "node.js", "nodejs", "express", "fastify", "nest.js", "django", "flask",
            "fastapi", "spring", "spring boot", "rails", "laravel", "symfony", "asp.net",
            ".net", "gin", "fiber", "actix", "rocket",
            # Databases
            "sql", "mysql", "postgresql", "postgres", "mongodb", "redis", "elasticsearch",
            "cassandra", "dynamodb", "firebase", "supabase", "sqlite", "oracle", "mariadb",
            "neo4j", "couchdb", "influxdb", "timescaledb",
            # Cloud & DevOps
            "aws", "azure", "gcp", "google cloud", "docker", "kubernetes", "k8s",
            "terraform", "ansible", "puppet", "chef", "jenkins", "gitlab", "github actions",
            "circleci", "travis", "nginx", "apache", "linux", "unix", "windows server",
            # Data & AI/ML
            "machine learning", "deep learning", "tensorflow", "pytorch", "keras",
            "scikit-learn", "pandas", "numpy", "spark", "hadoop", "kafka", "airflow",
            "mlflow", "kubeflow", "data science", "nlp", "computer vision", "llm",
            "openai", "langchain", "hugging face",
            # Mobile
            "ios", "android", "react native", "flutter", "xamarin", "ionic", "capacitor",
            # Tools & Concepts
            "git", "agile", "scrum", "kanban", "jira", "confluence", "ci/cd", "devops",
            "microservices", "api", "rest", "restful", "soap", "grpc", "websocket",
            "oauth", "jwt", "security", "testing", "tdd", "bdd", "unit testing",
            # Architecture
            "system design", "architecture", "distributed systems", "high availability",
            "scalability", "performance", "optimization", "caching", "load balancing"
        ]
        
        text_lower = text.lower()
        found = []
        for kw in tech_keywords:
            if kw in text_lower:
                found.append(kw)
        return list(set(found))


# ==================== FREE API SCRAPERS ====================

class RemoteOKScraper(BaseScraper):
    """RemoteOK API - 100% Free, no key needed"""
    
    BASE_URL = "https://remoteok.com/api"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data[1:]:  # Skip metadata
                            title_lower = item.get("position", "").lower()
                            tags = [t.lower() for t in item.get("tags", [])]
                            desc_lower = item.get("description", "").lower()
                            
                            if any(kw.lower() in title_lower or kw.lower() in tags or kw.lower() in desc_lower for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", self._generate_id(item.get("position"), item.get("company")))),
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
            console.print(f"[dim]RemoteOK: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class ArbeitnowScraper(BaseScraper):
    """Arbeitnow API - Free, Europe focused"""
    
    BASE_URL = "https://www.arbeitnow.com/api/job-board-api"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("data", []):
                            title_lower = item.get("title", "").lower()
                            desc_lower = item.get("description", "").lower()
                            
                            if any(kw.lower() in title_lower or kw.lower() in desc_lower for kw in keywords):
                                job = Job(
                                    id=item.get("slug", self._generate_id(item.get("title"), item.get("company_name"))),
                                    title=item.get("title", ""),
                                    company=item.get("company_name", ""),
                                    location=item.get("location", ""),
                                    description=self._clean_text(item.get("description", "")),
                                    url=item.get("url", ""),
                                    remote=item.get("remote", False),
                                    posted_date=item.get("created_at", ""),
                                    source="arbeitnow",
                                    keywords=item.get("tags", [])
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Arbeitnow: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class HimalayanScraper(BaseScraper):
    """Himalayas.app API - Free remote jobs"""
    
    BASE_URL = "https://himalayas.app/jobs/api"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            params = {"limit": kwargs.get("limit", 100)}
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("jobs", []):
                            title_lower = item.get("title", "").lower()
                            desc_lower = item.get("description", "").lower()
                            
                            if any(kw.lower() in title_lower or kw.lower() in desc_lower for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", self._generate_id(item.get("title"), item.get("companyName")))),
                                    title=item.get("title", ""),
                                    company=item.get("companyName", ""),
                                    location=item.get("locationRestrictions", ["Remote"])[0] if item.get("locationRestrictions") else "Remote",
                                    description=self._clean_text(item.get("description", "")),
                                    url=f"https://himalayas.app/jobs/{item.get('slug', '')}",
                                    salary=self._format_salary(item),
                                    remote=True,
                                    posted_date=item.get("pubDate", ""),
                                    source="himalayas",
                                    keywords=item.get("categories", [])
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Himalayas: {e}[/dim]")
        return jobs
    
    def _format_salary(self, item: dict) -> Optional[str]:
        min_sal = item.get("minSalary")
        max_sal = item.get("maxSalary")
        if min_sal and max_sal:
            return f"${int(min_sal):,} - ${int(max_sal):,}"
        return None


class JobicyScraper(BaseScraper):
    """Jobicy API - Free remote jobs"""
    
    BASE_URL = "https://jobicy.com/api/v2/remote-jobs"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            params = {
                "count": kwargs.get("limit", 50),
                "tag": keywords[0] if keywords else "developer"
            }
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("jobs", []):
                            job = Job(
                                id=str(item.get("id", "")),
                                title=item.get("jobTitle", ""),
                                company=item.get("companyName", ""),
                                location=item.get("jobGeo", "Remote"),
                                description=self._clean_text(item.get("jobDescription", "")),
                                url=item.get("url", ""),
                                salary=item.get("annualSalaryMin", None),
                                job_type=item.get("jobType", ""),
                                remote=True,
                                posted_date=item.get("pubDate", ""),
                                source="jobicy",
                                keywords=self._extract_keywords(item.get("jobDescription", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Jobicy: {e}[/dim]")
        return jobs


class FindworkScraper(BaseScraper):
    """Findwork.dev API - Free developer jobs"""
    
    BASE_URL = "https://findwork.dev/api/jobs/"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            params = {
                "search": " ".join(keywords),
                "location": location if location else "",
            }
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("results", []):
                            job = Job(
                                id=str(item.get("id", "")),
                                title=item.get("role", ""),
                                company=item.get("company_name", ""),
                                location=item.get("location", ""),
                                description=self._clean_text(item.get("text", "")),
                                url=item.get("url", ""),
                                remote=item.get("remote", False),
                                posted_date=item.get("date_posted", ""),
                                source="findwork",
                                keywords=item.get("keywords", [])
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Findwork: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class DevITJobsScraper(BaseScraper):
    """DevITJobs API - Free IT jobs"""
    
    BASE_URL = "https://devitjobs.com/api/jobsLight"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data:
                            title_lower = item.get("title", "").lower()
                            
                            if any(kw.lower() in title_lower for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", "")),
                                    title=item.get("title", ""),
                                    company=item.get("companyName", ""),
                                    location=item.get("location", ""),
                                    description=item.get("description", ""),
                                    url=f"https://devitjobs.com/jobs/{item.get('slug', '')}",
                                    salary=item.get("salary", None),
                                    remote=item.get("remote", False),
                                    source="devitjobs",
                                    keywords=item.get("technologies", [])
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[dim]DevITJobs: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class FourDayWeekScraper(BaseScraper):
    """4dayweek.io API - Free"""
    
    BASE_URL = "https://4dayweek.io/api/jobs"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data:
                            title_lower = item.get("position", "").lower()
                            
                            if any(kw.lower() in title_lower for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", "")),
                                    title=item.get("position", ""),
                                    company=item.get("company", ""),
                                    location=item.get("location", "Remote"),
                                    description=self._clean_text(item.get("description", "")),
                                    url=item.get("url", ""),
                                    remote=True,
                                    source="4dayweek",
                                    keywords=self._extract_keywords(item.get("description", ""))
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[dim]4DayWeek: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class WorkingNomadsScraper(BaseScraper):
    """Working Nomads API - Free remote jobs"""
    
    BASE_URL = "https://www.workingnomads.com/api/exposed_jobs/"
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data:
                            title_lower = item.get("title", "").lower()
                            desc_lower = item.get("description", "").lower()
                            
                            if any(kw.lower() in title_lower or kw.lower() in desc_lower for kw in keywords):
                                job = Job(
                                    id=str(item.get("id", "")),
                                    title=item.get("title", ""),
                                    company=item.get("company_name", ""),
                                    location=item.get("location", "Remote"),
                                    description=self._clean_text(item.get("description", "")),
                                    url=item.get("url", ""),
                                    remote=True,
                                    posted_date=item.get("pub_date", ""),
                                    source="workingnomads",
                                    keywords=self._extract_keywords(item.get("description", ""))
                                )
                                jobs.append(job)
        except Exception as e:
            console.print(f"[dim]WorkingNomads: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class JoobbleScraper(BaseScraper):
    """Jooble API - Aggregator, needs free API key"""
    
    BASE_URL = "https://jooble.org/api/"
    
    def __init__(self, api_key: str = None):
        super().__init__(api_key)
        self.api_key = api_key or os.getenv("JOOBLE_API_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        jobs = []
        if not self.api_key:
            return jobs
        
        try:
            url = f"{self.BASE_URL}{self.api_key}"
            payload = {
                "keywords": " ".join(keywords),
                "location": location,
                "page": 1
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("jobs", []):
                            job = Job(
                                id=self._generate_id(item.get("title"), item.get("company")),
                                title=item.get("title", ""),
                                company=item.get("company", ""),
                                location=item.get("location", ""),
                                description=self._clean_text(item.get("snippet", "")),
                                url=item.get("link", ""),
                                salary=item.get("salary", None),
                                posted_date=item.get("updated", ""),
                                source="jooble",
                                keywords=self._extract_keywords(item.get("snippet", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Jooble: {e}[/dim]")
        return jobs[:kwargs.get("limit", 100)]


class AdzunaScraper(BaseScraper):
    """Adzuna API - Free tier available"""
    
    BASE_URL = "https://api.adzuna.com/v1/api/jobs"
    
    def __init__(self, app_id: str = None, app_key: str = None):
        super().__init__()
        self.app_id = app_id or os.getenv("ADZUNA_APP_ID", "")
        self.app_key = app_key or os.getenv("ADZUNA_APP_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "fr", **kwargs) -> List[Job]:
        jobs = []
        if not self.app_id or not self.app_key:
            return jobs
        
        country = self._get_country_code(location)
        url = f"{self.BASE_URL}/{country}/search/1"
        params = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "what": " ".join(keywords),
            "results_per_page": kwargs.get("limit", 50)
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("results", []):
                            job = Job(
                                id=str(item.get("id", "")),
                                title=item.get("title", ""),
                                company=item.get("company", {}).get("display_name", ""),
                                location=item.get("location", {}).get("display_name", ""),
                                description=self._clean_text(item.get("description", "")),
                                url=item.get("redirect_url", ""),
                                salary=self._format_salary(item),
                                posted_date=item.get("created", ""),
                                source="adzuna",
                                keywords=self._extract_keywords(item.get("description", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Adzuna: {e}[/dim]")
        return jobs
    
    def _get_country_code(self, location: str) -> str:
        loc = location.lower()
        if "france" in loc or "paris" in loc:
            return "fr"
        elif "uk" in loc or "london" in loc or "england" in loc:
            return "gb"
        elif "germany" in loc or "berlin" in loc:
            return "de"
        elif "spain" in loc or "madrid" in loc:
            return "es"
        elif "usa" in loc or "united states" in loc:
            return "us"
        return "fr"
    
    def _format_salary(self, item: dict) -> Optional[str]:
        min_sal = item.get("salary_min")
        max_sal = item.get("salary_max")
        if min_sal and max_sal:
            return f"€{int(min_sal):,} - €{int(max_sal):,}"
        return None


class ReedScraper(BaseScraper):
    """Reed.co.uk API - Free tier available (UK jobs)"""
    
    BASE_URL = "https://www.reed.co.uk/api/1.0/search"
    
    def __init__(self, api_key: str = None):
        super().__init__(api_key)
        self.api_key = api_key or os.getenv("REED_API_KEY", "")
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        if not self.api_key:
            return jobs
        
        params = {
            "keywords": " ".join(keywords),
            "locationName": location if location else "London",
            "resultsToTake": kwargs.get("limit", 50)
        }
        
        try:
            auth = aiohttp.BasicAuth(self.api_key, "")
            async with aiohttp.ClientSession(auth=auth) as session:
                async with session.get(self.BASE_URL, params=params, headers=self.headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("results", []):
                            job = Job(
                                id=str(item.get("jobId", "")),
                                title=item.get("jobTitle", ""),
                                company=item.get("employerName", ""),
                                location=item.get("locationName", ""),
                                description=self._clean_text(item.get("jobDescription", "")),
                                url=item.get("jobUrl", ""),
                                salary=f"£{item.get('minimumSalary', '')} - £{item.get('maximumSalary', '')}" if item.get('minimumSalary') else None,
                                posted_date=item.get("date", ""),
                                source="reed",
                                keywords=self._extract_keywords(item.get("jobDescription", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]Reed: {e}[/dim]")
        return jobs


class USAJobsScraper(BaseScraper):
    """USAJobs.gov API - Free (US Government jobs)"""
    
    BASE_URL = "https://data.usajobs.gov/api/search"
    
    def __init__(self, api_key: str = None, email: str = None):
        super().__init__(api_key)
        self.api_key = api_key or os.getenv("USAJOBS_API_KEY", "")
        self.email = email or os.getenv("USAJOBS_EMAIL", "")
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        if not self.api_key:
            return jobs
        
        headers = {
            **self.headers,
            "Authorization-Key": self.api_key,
            "User-Agent": self.email
        }
        params = {
            "Keyword": " ".join(keywords),
            "ResultsPerPage": kwargs.get("limit", 50)
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, params=params, headers=headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        for item in data.get("SearchResult", {}).get("SearchResultItems", []):
                            match = item.get("MatchedObjectDescriptor", {})
                            job = Job(
                                id=match.get("PositionID", ""),
                                title=match.get("PositionTitle", ""),
                                company=match.get("OrganizationName", ""),
                                location=match.get("PositionLocationDisplay", ""),
                                description=self._clean_text(match.get("QualificationSummary", "")),
                                url=match.get("PositionURI", ""),
                                salary=match.get("PositionRemuneration", [{}])[0].get("Description", "") if match.get("PositionRemuneration") else None,
                                source="usajobs",
                                keywords=self._extract_keywords(match.get("QualificationSummary", ""))
                            )
                            jobs.append(job)
        except Exception as e:
            console.print(f"[dim]USAJobs: {e}[/dim]")
        return jobs


# ==================== WEB SCRAPERS ====================

class LinkedInScraper(BaseScraper):
    """LinkedIn Jobs Scraper (public listings) - Direct scraping with pagination"""
    
    BASE_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        jobs = []
        query = " ".join(keywords)
        limit = kwargs.get("limit", 50)
        
        # LinkedIn returns ~25 jobs per page, we'll fetch multiple pages
        pages_to_fetch = min(4, (limit // 25) + 1)  # Max 4 pages = ~100 jobs
        
        try:
            async with aiohttp.ClientSession() as session:
                for page in range(pages_to_fetch):
                    start = page * 25
                    
                    params = {
                        "keywords": query,
                        "location": location,
                        "start": start,
                        "f_TPR": "r604800",  # Past week
                    }
                    
                    url = f"{self.BASE_URL}?{urlencode(params)}"
                    
                    try:
                        async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                            if resp.status == 200:
                                html = await resp.text()
                                soup = BeautifulSoup(html, 'lxml')
                                
                                cards = soup.find_all('div', class_='base-card')
                                if not cards:
                                    break  # No more results
                                
                                for card in cards:
                                    try:
                                        title_elem = card.find('h3', class_='base-search-card__title')
                                        company_elem = card.find('h4', class_='base-search-card__subtitle')
                                        location_elem = card.find('span', class_='job-search-card__location')
                                        link_elem = card.find('a', class_='base-card__full-link')
                                        date_elem = card.find('time', class_='job-search-card__listdate')
                                        
                                        if title_elem and link_elem:
                                            job = Job(
                                                id=self._generate_id(title_elem.text.strip(), company_elem.text.strip() if company_elem else ""),
                                                title=title_elem.text.strip(),
                                                company=company_elem.text.strip() if company_elem else "",
                                                location=location_elem.text.strip() if location_elem else "",
                                                description="",
                                                url=link_elem.get('href', ''),
                                                source="linkedin",
                                                remote="remote" in (location_elem.text.lower() if location_elem else ""),
                                                posted_date=date_elem.get('datetime', '') if date_elem else "",
                                                keywords=self._extract_keywords(title_elem.text)
                                            )
                                            jobs.append(job)
                                    except Exception:
                                        continue
                                
                                # Small delay between pages to be polite
                                if page < pages_to_fetch - 1:
                                    await asyncio.sleep(0.5)
                            else:
                                break
                    except asyncio.TimeoutError:
                        continue
                        
        except Exception as e:
            console.print(f"[dim]LinkedIn: {e}[/dim]")
        
        return jobs[:limit]


class IndeedScraper(BaseScraper):
    """Indeed Jobs Scraper - Direct scraping"""
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        jobs = []
        query = "+".join(keywords)
        
        # Try multiple Indeed domains
        domains = [
            f"https://fr.indeed.com/jobs?q={query}&l={location}",
            f"https://www.indeed.com/jobs?q={query}&l={location}",
        ]
        
        for base_url in domains:
            try:
                async with aiohttp.ClientSession() as session:
                    # Direct request
                    async with session.get(base_url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status == 200:
                            html = await resp.text()
                            soup = BeautifulSoup(html, 'lxml')
                            
                            for card in soup.find_all('div', class_=re.compile(r'job_seen_beacon|cardOutline|resultContent')):
                                try:
                                    title_elem = card.find(['h2', 'a', 'span'], class_=re.compile(r'jobTitle|jcs-JobTitle|title'))
                                    company_elem = card.find('span', class_=re.compile(r'companyName|company'))
                                    location_elem = card.find('div', class_=re.compile(r'companyLocation|location'))
                                    link = card.find('a', href=True)
                                    
                                    if title_elem:
                                        job = Job(
                                            id=self._generate_id(title_elem.text.strip(), company_elem.text.strip() if company_elem else ""),
                                            title=title_elem.text.strip(),
                                            company=company_elem.text.strip() if company_elem else "",
                                            location=location_elem.text.strip() if location_elem else "",
                                            description="",
                                            url=f"https://indeed.com{link['href']}" if link and link['href'].startswith('/') else (link['href'] if link else ""),
                                            source="indeed",
                                            keywords=self._extract_keywords(title_elem.text)
                                        )
                                        jobs.append(job)
                                except Exception:
                                    continue
                            if jobs:
                                break
            except Exception as e:
                console.print(f"[dim]Indeed: {e}[/dim]")
        return jobs[:kwargs.get("limit", 50)]


class GlassdoorScraper(BaseScraper):
    """Glassdoor Jobs Scraper - Direct scraping"""
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "France", **kwargs) -> List[Job]:
        jobs = []
        query = "+".join(keywords)
        url = f"https://www.glassdoor.com/Job/jobs.htm?sc.keyword={query}&locT=N&locId=86"  # 86 = France
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        soup = BeautifulSoup(html, 'lxml')
                        
                        for card in soup.find_all(['li', 'div'], class_=re.compile(r'job|JobCard|react-job')):
                            try:
                                title_elem = card.find(['a', 'div'], class_=re.compile(r'jobTitle|JobCard_jobTitle'))
                                company_elem = card.find(['div', 'span'], class_=re.compile(r'employer|company'))
                                location_elem = card.find(['span', 'div'], class_=re.compile(r'loc|location'))
                                link = card.find('a', href=True)
                                
                                if title_elem and title_elem.text.strip():
                                    job = Job(
                                        id=self._generate_id(title_elem.text.strip()),
                                        title=title_elem.text.strip(),
                                        company=company_elem.text.strip() if company_elem else "",
                                        location=location_elem.text.strip() if location_elem else "France",
                                        description="",
                                        url=f"https://www.glassdoor.com{link.get('href', '')}" if link and link.get('href', '').startswith('/') else (link.get('href', '') if link else ""),
                                        source="glassdoor",
                                        keywords=self._extract_keywords(title_elem.text)
                                    )
                                    jobs.append(job)
                            except Exception:
                                continue
        except Exception as e:
            console.print(f"[dim]Glassdoor: {e}[/dim]")
        return jobs[:kwargs.get("limit", 50)]


class WelcomeToTheJungleScraper(BaseScraper):
    """Welcome to the Jungle Scraper (French tech jobs) - Direct API"""
    
    API_URL = "https://api.welcometothejungle.com/api/v1/jobs"
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        query = " ".join(keywords)
        
        # Try the public search page directly
        url = f"https://www.welcometothejungle.com/fr/jobs?query={query}&refinementList%5Boffices.country_code%5D%5B%5D=FR"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        soup = BeautifulSoup(html, 'lxml')
                        
                        # Look for job listings in various formats
                        for card in soup.find_all(['article', 'div', 'li'], class_=re.compile(r'job|card|listing', re.I)):
                            try:
                                title_elem = card.find(['h3', 'h4', 'a', 'div'], class_=re.compile(r'title|name', re.I))
                                company_elem = card.find(['span', 'div', 'p'], class_=re.compile(r'company|organization', re.I))
                                link = card.find('a', href=True)
                                
                                if title_elem and title_elem.text.strip() and len(title_elem.text.strip()) > 3:
                                    job = Job(
                                        id=self._generate_id(title_elem.text.strip()),
                                        title=title_elem.text.strip(),
                                        company=company_elem.text.strip() if company_elem else "",
                                        location="France",
                                        description="",
                                        url=f"https://www.welcometothejungle.com{link['href']}" if link and link['href'].startswith('/') else (link['href'] if link else ""),
                                        source="wttj",
                                        keywords=self._extract_keywords(title_elem.text)
                                    )
                                    jobs.append(job)
                            except Exception:
                                continue
        except Exception as e:
            console.print(f"[dim]WTTJ: {e}[/dim]")
        return jobs[:kwargs.get("limit", 50)]


class StackOverflowScraper(BaseScraper):
    """Stack Overflow Jobs - Now redirects to LinkedIn, skip it"""
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        # Stack Overflow Jobs was shut down and redirects to LinkedIn
        return []


class AngelListScraper(BaseScraper):
    """AngelList/Wellfound Jobs Scraper (Startup jobs) - Direct scraping"""
    
    def __init__(self):
        super().__init__(use_scraper_api=False)
    
    async def search(self, keywords: List[str], location: str = "", **kwargs) -> List[Job]:
        jobs = []
        query = "-".join(keywords)
        url = f"https://wellfound.com/role/{query}"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        soup = BeautifulSoup(html, 'lxml')
                        
                        for card in soup.find_all(['div', 'article'], class_=re.compile(r'styles_component|job|listing', re.I)):
                            try:
                                title_elem = card.find('a', class_=re.compile(r'styles_defaultLink|title'))
                                company_elem = card.find(['span', 'div'], class_=re.compile(r'styles_startup|company'))
                                
                                if title_elem and title_elem.text.strip():
                                    job = Job(
                                        id=self._generate_id(title_elem.text.strip()),
                                        title=title_elem.text.strip(),
                                        company=company_elem.text.strip() if company_elem else "",
                                        location=location or "Remote",
                                        description="",
                                        url=f"https://wellfound.com{title_elem.get('href', '')}" if title_elem.get('href', '').startswith('/') else title_elem.get('href', ''),
                                        source="wellfound",
                                        remote=True,
                                        keywords=self._extract_keywords(title_elem.text)
                                    )
                                    jobs.append(job)
                            except Exception:
                                continue
        except Exception as e:
            console.print(f"[dim]Wellfound: {e}[/dim]")
        return jobs[:kwargs.get("limit", 50)]


# ==================== MAIN AGGREGATOR ====================

class DeepJobScraper:
    """Main job scraper that aggregates ALL sources"""
    
    def __init__(self):
        # Free API scrapers (no key needed)
        self.free_scrapers = {
            "remoteok": RemoteOKScraper(),
            "arbeitnow": ArbeitnowScraper(),
            "himalayas": HimalayanScraper(),
            "jobicy": JobicyScraper(),
            "findwork": FindworkScraper(),
            "devitjobs": DevITJobsScraper(),
            "4dayweek": FourDayWeekScraper(),
            "workingnomads": WorkingNomadsScraper(),
        }
        
        # API scrapers (need free key)
        self.api_scrapers = {
            "jooble": JoobbleScraper(),
            "adzuna": AdzunaScraper(),
            "reed": ReedScraper(),
            "usajobs": USAJobsScraper(),
        }
        
        # Web scrapers
        self.web_scrapers = {
            "linkedin": LinkedInScraper(),
            "indeed": IndeedScraper(),
            "glassdoor": GlassdoorScraper(),
            "wttj": WelcomeToTheJungleScraper(),
            "wellfound": AngelListScraper(),
        }
    
    async def search_all(
        self,
        keywords: List[str],
        location: str = "France",
        sources: List[str] = None,
        limit_per_source: int = 50,
        include_web_scraping: bool = True
    ) -> List[Job]:
        """Search jobs across ALL available sources"""
        
        all_jobs = []
        
        # Determine which scrapers to use
        if sources is None:
            # Use all free scrapers by default
            scrapers_to_use = {**self.free_scrapers}
            if include_web_scraping:
                scrapers_to_use.update(self.web_scrapers)
            # Add API scrapers if configured
            scrapers_to_use.update(self.api_scrapers)
        else:
            scrapers_to_use = {}
            for source in sources:
                if source in self.free_scrapers:
                    scrapers_to_use[source] = self.free_scrapers[source]
                elif source in self.api_scrapers:
                    scrapers_to_use[source] = self.api_scrapers[source]
                elif source in self.web_scrapers:
                    scrapers_to_use[source] = self.web_scrapers[source]
        
        console.print(f"\n[bold blue]🔍 Recherche approfondie sur {len(scrapers_to_use)} sources...[/bold blue]\n")
        
        # Create tasks for parallel execution
        async def search_source(name: str, scraper: BaseScraper) -> tuple:
            try:
                jobs = await scraper.search(
                    keywords=keywords,
                    location=location,
                    limit=limit_per_source
                )
                return (name, jobs, None)
            except Exception as e:
                return (name, [], str(e))
        
        # Run all scrapers in parallel
        tasks = [search_source(name, scraper) for name, scraper in scrapers_to_use.items()]
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            console=console
        ) as progress:
            task = progress.add_task("Recherche en cours...", total=len(tasks))
            
            results = await asyncio.gather(*tasks)
            
            source_stats = {}
            for name, jobs, error in results:
                progress.advance(task)
                if jobs:
                    console.print(f"[green]✓ {name}: {len(jobs)} offres[/green]")
                    all_jobs.extend(jobs)
                    source_stats[name] = len(jobs)
                elif error:
                    console.print(f"[dim]✗ {name}: {error[:50]}[/dim]")
                else:
                    console.print(f"[dim]○ {name}: 0 offres[/dim]")
        
        # Remove duplicates
        seen = set()
        unique_jobs = []
        for job in all_jobs:
            # Create unique key from title + company (normalized)
            key = f"{job.title.lower().strip()}|{job.company.lower().strip()}"
            if key not in seen:
                seen.add(key)
                unique_jobs.append(job)
        
        console.print(f"\n[bold green]📊 Total: {len(unique_jobs)} offres uniques trouvées (sur {len(all_jobs)} résultats)[/bold green]")
        
        # Store source_stats as instance attribute
        self._last_source_stats = source_stats
        
        return unique_jobs
    
    async def search_all_with_stats(
        self,
        keywords: List[str],
        location: str = "France",
        sources: List[str] = None,
        limit_per_source: int = 50,
        include_web_scraping: bool = True
    ) -> tuple:
        """Search jobs and return tuple of (jobs, source_stats)"""
        jobs = await self.search_all(
            keywords=keywords,
            location=location,
            sources=sources,
            limit_per_source=limit_per_source,
            include_web_scraping=include_web_scraping
        )
        stats = getattr(self, '_last_source_stats', {})
        # Convert jobs to dict for web
        jobs_dict = [j.to_dict() for j in jobs]
        return jobs_dict, stats
    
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
            if job.company.lower() in exclude_companies:
                continue
            title_lower = job.title.lower()
            if any(kw in title_lower for kw in exclude_keywords):
                continue
            if remote_only and not job.remote:
                continue
            if job.match_score < min_match_score:
                continue
            filtered.append(job)
        
        return filtered
    
    def calculate_match_scores(self, jobs: List[Job], user_skills: List[str]) -> List[Job]:
        """Calculate match scores for all jobs"""
        user_skills_lower = [s.lower() for s in user_skills]
        
        for job in jobs:
            if not job.keywords:
                job.keywords = BaseScraper._extract_keywords(None, job.description + " " + job.title)
            
            job_keywords_lower = [k.lower() for k in job.keywords]
            desc_lower = job.description.lower()
            
            matches = 0
            for skill in user_skills_lower:
                if skill in job_keywords_lower or skill in desc_lower:
                    matches += 1
            
            job.match_score = matches / len(user_skills_lower) if user_skills_lower else 0.5
        
        return sorted(jobs, key=lambda x: x.match_score, reverse=True)


# Backward compatibility
JobScraper = DeepJobScraper


# Test
async def test_deep_search():
    scraper = DeepJobScraper()
    
    jobs = await scraper.search_all(
        keywords=["python", "developer"],
        location="France",
        limit_per_source=20,
        include_web_scraping=True
    )
    
    console.print(f"\n[bold]Top 10 résultats:[/bold]")
    for i, job in enumerate(jobs[:10], 1):
        console.print(f"{i}. [{job.source}] {job.title} @ {job.company}")


if __name__ == "__main__":
    asyncio.run(test_deep_search())
