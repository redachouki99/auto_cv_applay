"""
Configuration loader and manager
"""

import os
import json
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


@dataclass
class PersonalInfo:
    name: str
    email: str
    phone: str
    location: str
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""


@dataclass
class Experience:
    title: str
    company: str
    location: str
    start_date: str
    end_date: str
    description: str
    achievements: List[str]
    keywords: List[str]


@dataclass
class Education:
    degree: str
    school: str
    location: str
    graduation_year: int
    details: str = ""


@dataclass
class UserProfile:
    personal_info: PersonalInfo
    summary: str
    experience: List[Experience]
    education: List[Education]
    skills: Dict[str, List[str]]
    certifications: List[Dict]
    languages: List[Dict]


@dataclass
class SearchSettings:
    keywords: List[str]
    locations: List[str]
    remote_only: bool = False
    experience_levels: List[str] = field(default_factory=lambda: ["mid", "senior"])
    job_types: List[str] = field(default_factory=lambda: ["full-time"])
    salary_min: int = 0
    exclude_companies: List[str] = field(default_factory=list)
    exclude_keywords: List[str] = field(default_factory=list)


@dataclass
class ApplicationSettings:
    max_applications_per_day: int = 30
    auto_apply: bool = False
    dry_run: bool = True
    save_applied_jobs: bool = True
    skip_already_applied: bool = True


class Config:
    """Main configuration class"""
    
    def __init__(self, config_dir: str = "config"):
        self.config_dir = Path(config_dir)
        self.profile: Optional[UserProfile] = None
        self.search_settings: Optional[SearchSettings] = None
        self.application_settings: Optional[ApplicationSettings] = None
        
        # API Keys from environment
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "")
        self.scraper_api_key = os.getenv("SCRAPER_API_KEY", "")
        
        # Load configurations
        self._load_profile()
        self._load_settings()
    
    def _load_profile(self):
        """Load user profile from JSON"""
        profile_path = self.config_dir / "profile.json"
        if profile_path.exists():
            with open(profile_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            self.profile = UserProfile(
                personal_info=PersonalInfo(**data["personal_info"]),
                summary=data["summary"],
                experience=[Experience(**exp) for exp in data["experience"]],
                education=[Education(**edu) for edu in data["education"]],
                skills=data["skills"],
                certifications=data.get("certifications", []),
                languages=data.get("languages", [])
            )
    
    def _load_settings(self):
        """Load application settings from JSON"""
        settings_path = self.config_dir / "settings.json"
        if settings_path.exists():
            with open(settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            self.search_settings = SearchSettings(**data.get("search_settings", {}))
            self.application_settings = ApplicationSettings(**data.get("application_settings", {}))
    
    def save_profile(self, profile_data: dict):
        """Save user profile to JSON"""
        profile_path = self.config_dir / "profile.json"
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump(profile_data, f, indent=4, ensure_ascii=False)
        self._load_profile()
    
    def save_settings(self, settings_data: dict):
        """Save settings to JSON"""
        settings_path = self.config_dir / "settings.json"
        with open(settings_path, "w", encoding="utf-8") as f:
            json.dump(settings_data, f, indent=4, ensure_ascii=False)
        self._load_settings()
    
    def validate(self) -> List[str]:
        """Validate configuration and return list of errors"""
        errors = []
        
        if not self.gemini_api_key:
            errors.append("GEMINI_API_KEY non configurée dans .env")
        
        if not self.profile:
            errors.append("Profil utilisateur non configuré (config/profile.json)")
        
        if not self.search_settings:
            errors.append("Paramètres de recherche non configurés (config/settings.json)")
        
        return errors


# Global config instance
config = Config()
