"""
CV Generator Module - Uses Gemini AI to customize CV based on job descriptions
"""

import os
import json
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

import google.generativeai as genai
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()


@dataclass
class OptimizedCV:
    """Optimized CV data structure"""
    summary: str
    experience: List[Dict]
    skills_highlighted: List[str]
    keywords_added: List[str]
    match_score: float
    recommendations: List[str]


class GeminiCVOptimizer:
    """Uses Google Gemini AI to optimize CV for specific job descriptions"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = None
        
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-pro')
    
    def is_configured(self) -> bool:
        """Check if Gemini is properly configured"""
        return bool(self.api_key and self.model)
    
    async def optimize_cv(
        self,
        profile: Dict,
        job_title: str,
        job_description: str,
        job_requirements: List[str] = None
    ) -> OptimizedCV:
        """Optimize CV content for a specific job using Gemini AI"""
        
        if not self.is_configured():
            console.print("[yellow]⚠ Gemini API non configurée, utilisation du mode basique[/yellow]")
            return self._basic_optimization(profile, job_description)
        
        prompt = self._build_optimization_prompt(profile, job_title, job_description, job_requirements)
        
        try:
            response = self.model.generate_content(prompt)
            return self._parse_gemini_response(response.text, profile)
        except Exception as e:
            console.print(f"[red]Erreur Gemini: {e}[/red]")
            return self._basic_optimization(profile, job_description)
    
    def _build_optimization_prompt(
        self,
        profile: Dict,
        job_title: str,
        job_description: str,
        job_requirements: List[str] = None
    ) -> str:
        """Build the prompt for Gemini"""
        
        requirements_text = "\n".join(f"- {req}" for req in (job_requirements or []))
        
        prompt = f"""Tu es un expert en recrutement et optimisation de CV. Analyse le profil candidat et l'offre d'emploi ci-dessous, puis génère une version optimisée du CV.

## OFFRE D'EMPLOI
**Titre:** {job_title}

**Description:**
{job_description}

**Exigences:**
{requirements_text if requirements_text else "Non spécifiées"}

## PROFIL CANDIDAT
**Résumé actuel:**
{profile.get('summary', '')}

**Expériences:**
{json.dumps(profile.get('experience', []), indent=2, ensure_ascii=False)}

**Compétences:**
{json.dumps(profile.get('skills', {}), indent=2, ensure_ascii=False)}

## TÂCHE
Génère une réponse JSON avec la structure suivante:

```json
{{
    "optimized_summary": "Un résumé professionnel de 2-3 phrases adapté au poste, mettant en avant les compétences clés demandées",
    "experience_modifications": [
        {{
            "original_title": "titre original",
            "suggested_keywords": ["mot-clé1", "mot-clé2"],
            "enhanced_achievements": ["réalisation reformulée avec mots-clés du poste"]
        }}
    ],
    "skills_to_highlight": ["compétence1", "compétence2"],
    "keywords_to_add": ["mot-clé ATS 1", "mot-clé ATS 2"],
    "match_score": 0.85,
    "recommendations": ["conseil1", "conseil2"]
}}
```

IMPORTANT:
1. Garde le contenu véridique - n'invente pas d'expériences
2. Reformule les réalisations pour inclure les mots-clés de l'offre
3. Mets en avant les compétences qui matchent avec le poste
4. Ajoute des mots-clés ATS (Applicant Tracking System) pertinents
5. Le score doit refléter la compatibilité réelle du profil (0.0 à 1.0)
"""
        return prompt
    
    def _parse_gemini_response(self, response_text: str, profile: Dict) -> OptimizedCV:
        """Parse Gemini response into OptimizedCV"""
        try:
            # Extract JSON from response
            json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group(1))
            else:
                # Try parsing entire response as JSON
                data = json.loads(response_text)
            
            # Build optimized experience
            optimized_experience = []
            exp_mods = {mod.get("original_title", "").lower(): mod 
                       for mod in data.get("experience_modifications", [])}
            
            for exp in profile.get("experience", []):
                mod = exp_mods.get(exp.get("title", "").lower(), {})
                optimized_exp = {
                    **exp,
                    "keywords": list(set(exp.get("keywords", []) + mod.get("suggested_keywords", []))),
                    "achievements": mod.get("enhanced_achievements", exp.get("achievements", []))
                }
                optimized_experience.append(optimized_exp)
            
            return OptimizedCV(
                summary=data.get("optimized_summary", profile.get("summary", "")),
                experience=optimized_experience,
                skills_highlighted=data.get("skills_to_highlight", []),
                keywords_added=data.get("keywords_to_add", []),
                match_score=float(data.get("match_score", 0.5)),
                recommendations=data.get("recommendations", [])
            )
        except (json.JSONDecodeError, KeyError) as e:
            console.print(f"[yellow]Erreur parsing réponse Gemini: {e}[/yellow]")
            return self._basic_optimization(profile, "")
    
    def _basic_optimization(self, profile: Dict, job_description: str) -> OptimizedCV:
        """Basic optimization without AI - keyword matching"""
        
        # Extract keywords from job description
        tech_keywords = self._extract_tech_keywords(job_description)
        
        # Find matching skills from profile
        all_skills = []
        for category, skills in profile.get("skills", {}).items():
            all_skills.extend([s.lower() for s in skills])
        
        matching = [kw for kw in tech_keywords if kw.lower() in all_skills]
        
        return OptimizedCV(
            summary=profile.get("summary", ""),
            experience=profile.get("experience", []),
            skills_highlighted=matching[:10],
            keywords_added=tech_keywords[:10],
            match_score=len(matching) / max(len(tech_keywords), 1),
            recommendations=[
                "Ajoutez plus de mots-clés techniques de l'offre",
                "Quantifiez vos réalisations avec des chiffres"
            ]
        )
    
    def _extract_tech_keywords(self, text: str) -> List[str]:
        """Extract technical keywords from text"""
        tech_patterns = [
            r'\b(python|javascript|java|c\+\+|ruby|go|rust|typescript)\b',
            r'\b(react|vue|angular|django|flask|fastapi|node\.?js|spring)\b',
            r'\b(aws|azure|gcp|docker|kubernetes|terraform)\b',
            r'\b(postgresql|mysql|mongodb|redis|elasticsearch)\b',
            r'\b(git|ci/cd|agile|scrum|devops|microservices)\b',
            r'\b(machine learning|deep learning|data science|ai|ml)\b',
        ]
        
        found = set()
        text_lower = text.lower()
        
        for pattern in tech_patterns:
            matches = re.findall(pattern, text_lower)
            found.update(matches)
        
        return list(found)


class CVGenerator:
    """Generate PDF and DOCX CVs with optimized content"""
    
    def __init__(self, output_dir: str = "output/generated_cvs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_pdf(
        self,
        profile: Dict,
        optimized: OptimizedCV = None,
        filename: str = None
    ) -> str:
        """Generate a professional PDF CV"""
        
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"CV_{profile['personal_info']['name'].replace(' ', '_')}_{timestamp}.pdf"
        
        filepath = self.output_dir / filename
        
        doc = SimpleDocTemplate(
            str(filepath),
            pagesize=A4,
            rightMargin=1.5*cm,
            leftMargin=1.5*cm,
            topMargin=1.5*cm,
            bottomMargin=1.5*cm
        )
        
        styles = getSampleStyleSheet()
        story = []
        
        # Custom styles
        name_style = ParagraphStyle(
            'NameStyle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#2C3E50'),
            spaceAfter=6,
            alignment=1  # Center
        )
        
        section_style = ParagraphStyle(
            'SectionStyle',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#3498DB'),
            spaceBefore=12,
            spaceAfter=6,
            borderWidth=1,
            borderColor=colors.HexColor('#3498DB'),
            borderPadding=3
        )
        
        body_style = ParagraphStyle(
            'BodyStyle',
            parent=styles['Normal'],
            fontSize=10,
            leading=14,
            spaceAfter=6
        )
        
        # Header - Name and Contact
        personal = profile['personal_info']
        story.append(Paragraph(personal['name'], name_style))
        
        contact_info = f"{personal.get('email', '')} | {personal.get('phone', '')} | {personal.get('location', '')}"
        story.append(Paragraph(contact_info, ParagraphStyle('Contact', parent=body_style, alignment=1)))
        
        # Links
        links = []
        if personal.get('linkedin'):
            links.append(f"<link href='{personal['linkedin']}'>LinkedIn</link>")
        if personal.get('github'):
            links.append(f"<link href='{personal['github']}'>GitHub</link>")
        if personal.get('portfolio'):
            links.append(f"<link href='{personal['portfolio']}'>Portfolio</link>")
        
        if links:
            story.append(Paragraph(" | ".join(links), ParagraphStyle('Links', parent=body_style, alignment=1, textColor=colors.HexColor('#3498DB'))))
        
        story.append(Spacer(1, 12))
        
        # Professional Summary
        story.append(Paragraph("PROFIL PROFESSIONNEL", section_style))
        summary = optimized.summary if optimized else profile.get('summary', '')
        story.append(Paragraph(summary, body_style))
        
        # Experience
        story.append(Paragraph("EXPÉRIENCE PROFESSIONNELLE", section_style))
        
        experiences = optimized.experience if optimized else profile.get('experience', [])
        for exp in experiences:
            # Title and company
            exp_header = f"<b>{exp['title']}</b> | {exp['company']}"
            story.append(Paragraph(exp_header, body_style))
            
            # Date and location
            date_line = f"{exp.get('start_date', '')} - {exp.get('end_date', '')} | {exp.get('location', '')}"
            story.append(Paragraph(date_line, ParagraphStyle('Date', parent=body_style, textColor=colors.gray)))
            
            # Achievements
            for achievement in exp.get('achievements', []):
                story.append(Paragraph(f"• {achievement}", body_style))
            
            # Keywords
            if exp.get('keywords'):
                keywords_text = "<i>Technologies: " + ", ".join(exp['keywords'][:8]) + "</i>"
                story.append(Paragraph(keywords_text, ParagraphStyle('Keywords', parent=body_style, textColor=colors.HexColor('#7F8C8D'))))
            
            story.append(Spacer(1, 6))
        
        # Education
        story.append(Paragraph("FORMATION", section_style))
        
        for edu in profile.get('education', []):
            edu_text = f"<b>{edu['degree']}</b> | {edu['school']} | {edu.get('graduation_year', '')}"
            story.append(Paragraph(edu_text, body_style))
            if edu.get('details'):
                story.append(Paragraph(edu['details'], ParagraphStyle('EduDetails', parent=body_style, textColor=colors.gray)))
        
        # Skills
        story.append(Paragraph("COMPÉTENCES", section_style))
        
        skills = profile.get('skills', {})
        
        # Highlight skills if optimized
        highlighted = set(optimized.skills_highlighted) if optimized else set()
        
        for category, skill_list in skills.items():
            category_name = category.replace('_', ' ').title()
            # Mark highlighted skills in bold
            formatted_skills = []
            for s in skill_list:
                if s.lower() in [h.lower() for h in highlighted]:
                    formatted_skills.append(f"<b>{s}</b>")
                else:
                    formatted_skills.append(s)
            
            skill_text = f"<b>{category_name}:</b> {', '.join(formatted_skills)}"
            story.append(Paragraph(skill_text, body_style))
        
        # Certifications
        if profile.get('certifications'):
            story.append(Paragraph("CERTIFICATIONS", section_style))
            for cert in profile['certifications']:
                cert_text = f"• <b>{cert['name']}</b> - {cert.get('issuer', '')} ({cert.get('year', '')})"
                story.append(Paragraph(cert_text, body_style))
        
        # Languages
        if profile.get('languages'):
            story.append(Paragraph("LANGUES", section_style))
            lang_text = " | ".join([f"{l['language']}: {l['level']}" for l in profile['languages']])
            story.append(Paragraph(lang_text, body_style))
        
        # Build PDF
        doc.build(story)
        
        console.print(f"[green]✓ CV PDF généré: {filepath}[/green]")
        return str(filepath)
    
    def generate_docx(
        self,
        profile: Dict,
        optimized: OptimizedCV = None,
        filename: str = None
    ) -> str:
        """Generate a DOCX CV"""
        
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"CV_{profile['personal_info']['name'].replace(' ', '_')}_{timestamp}.docx"
        
        filepath = self.output_dir / filename
        
        doc = Document()
        
        # Title - Name
        personal = profile['personal_info']
        title = doc.add_heading(personal['name'], 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # Contact info
        contact = doc.add_paragraph()
        contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
        contact.add_run(f"{personal.get('email', '')} | {personal.get('phone', '')} | {personal.get('location', '')}")
        
        # Links
        links_para = doc.add_paragraph()
        links_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        links = []
        if personal.get('linkedin'):
            links.append(personal['linkedin'])
        if personal.get('github'):
            links.append(personal['github'])
        links_para.add_run(" | ".join(links))
        
        # Professional Summary
        doc.add_heading('Profil Professionnel', 1)
        summary = optimized.summary if optimized else profile.get('summary', '')
        doc.add_paragraph(summary)
        
        # Experience
        doc.add_heading('Expérience Professionnelle', 1)
        
        experiences = optimized.experience if optimized else profile.get('experience', [])
        for exp in experiences:
            # Title and company
            p = doc.add_paragraph()
            p.add_run(f"{exp['title']}").bold = True
            p.add_run(f" | {exp['company']}")
            
            # Date
            date_p = doc.add_paragraph()
            date_run = date_p.add_run(f"{exp.get('start_date', '')} - {exp.get('end_date', '')} | {exp.get('location', '')}")
            date_run.italic = True
            
            # Achievements
            for achievement in exp.get('achievements', []):
                doc.add_paragraph(achievement, style='List Bullet')
            
            # Keywords
            if exp.get('keywords'):
                kw_p = doc.add_paragraph()
                kw_run = kw_p.add_run(f"Technologies: {', '.join(exp['keywords'][:8])}")
                kw_run.italic = True
        
        # Education
        doc.add_heading('Formation', 1)
        for edu in profile.get('education', []):
            p = doc.add_paragraph()
            p.add_run(f"{edu['degree']}").bold = True
            p.add_run(f" | {edu['school']} | {edu.get('graduation_year', '')}")
            if edu.get('details'):
                doc.add_paragraph(edu['details'])
        
        # Skills
        doc.add_heading('Compétences', 1)
        skills = profile.get('skills', {})
        highlighted = set(optimized.skills_highlighted) if optimized else set()
        
        for category, skill_list in skills.items():
            category_name = category.replace('_', ' ').title()
            p = doc.add_paragraph()
            p.add_run(f"{category_name}: ").bold = True
            p.add_run(", ".join(skill_list))
        
        # Certifications
        if profile.get('certifications'):
            doc.add_heading('Certifications', 1)
            for cert in profile['certifications']:
                doc.add_paragraph(f"{cert['name']} - {cert.get('issuer', '')} ({cert.get('year', '')})", style='List Bullet')
        
        # Languages
        if profile.get('languages'):
            doc.add_heading('Langues', 1)
            lang_text = " | ".join([f"{l['language']}: {l['level']}" for l in profile['languages']])
            doc.add_paragraph(lang_text)
        
        doc.save(filepath)
        
        console.print(f"[green]✓ CV DOCX généré: {filepath}[/green]")
        return str(filepath)


class CVManager:
    """Main CV management class combining optimization and generation"""
    
    def __init__(self, profile: Dict = None, gemini_api_key: str = None):
        self.profile = profile
        self.optimizer = GeminiCVOptimizer(gemini_api_key)
        self.generator = CVGenerator()
    
    async def create_tailored_cv(
        self,
        job_title: str,
        job_description: str,
        job_requirements: List[str] = None,
        output_format: str = "pdf"  # "pdf", "docx", or "both"
    ) -> Tuple[str, OptimizedCV]:
        """Create a tailored CV for a specific job"""
        
        console.print(f"\n[bold blue]📝 Optimisation du CV pour: {job_title}[/bold blue]")
        
        # Optimize CV
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("Analyse de l'offre avec Gemini AI...", total=None)
            optimized = await self.optimizer.optimize_cv(
                self.profile,
                job_title,
                job_description,
                job_requirements
            )
            progress.remove_task(task)
        
        # Show match score
        score_color = "green" if optimized.match_score >= 0.7 else "yellow" if optimized.match_score >= 0.5 else "red"
        console.print(f"[{score_color}]Score de compatibilité: {optimized.match_score:.0%}[/{score_color}]")
        
        # Show recommendations
        if optimized.recommendations:
            console.print("\n[yellow]💡 Recommandations:[/yellow]")
            for rec in optimized.recommendations:
                console.print(f"  • {rec}")
        
        # Generate CV
        safe_title = re.sub(r'[^\w\s-]', '', job_title)[:30].strip().replace(' ', '_')
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        output_paths = []
        
        if output_format in ["pdf", "both"]:
            pdf_path = self.generator.generate_pdf(
                self.profile,
                optimized,
                f"CV_{safe_title}_{timestamp}.pdf"
            )
            output_paths.append(pdf_path)
        
        if output_format in ["docx", "both"]:
            docx_path = self.generator.generate_docx(
                self.profile,
                optimized,
                f"CV_{safe_title}_{timestamp}.docx"
            )
            output_paths.append(docx_path)
        
        return output_paths[0] if len(output_paths) == 1 else output_paths, optimized


# Test function
async def test_cv_generator():
    """Test CV generation"""
    import json
    
    # Load profile
    with open("config/profile.json", "r", encoding="utf-8") as f:
        profile = json.load(f)
    
    manager = CVManager(profile)
    
    job_description = """
    Nous recherchons un Développeur Python Senior pour rejoindre notre équipe.
    
    Responsabilités:
    - Développer des APIs REST avec Django/FastAPI
    - Concevoir des architectures microservices
    - Travailler avec des bases de données PostgreSQL et MongoDB
    - Déployer sur AWS avec Docker et Kubernetes
    
    Exigences:
    - 5+ ans d'expérience en Python
    - Expérience avec Django ou FastAPI
    - Connaissance de Docker et CI/CD
    - Bon niveau d'anglais
    """
    
    cv_path, optimized = await manager.create_tailored_cv(
        job_title="Développeur Python Senior",
        job_description=job_description,
        output_format="both"
    )
    
    console.print(f"\n[bold green]CV généré: {cv_path}[/bold green]")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_cv_generator())
