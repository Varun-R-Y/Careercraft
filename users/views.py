from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from .forms import SignupForm
from .models import ResumeTemplate, Resume, Activity, UserProfile
from django.http import HttpResponse, FileResponse
from django.template.loader import get_template
from io import BytesIO
import base64
import os
from django.conf import settings
from django.views.decorators.http import require_GET
from django.views.decorators.clickjacking import xframe_options_exempt
from django.utils import timezone
from datetime import datetime
from urllib.parse import urlencode

# Constants for the four HTML templates (keys map to display names)
TEMPLATE_CHOICES = [
    ("bold-modern", "Bold Modern Resume"),
    ("modern-simple-it", "Modern Simple Resume"),
    ("modern-professional", "Modern Professional Resume"),
    ("simple-with-photo", "Simple Professional Resume"),
]
ALLOWED_MS_WORD_NAMES = [name for _, name in TEMPLATE_CHOICES]

def _ensure_core_templates_exist():
    template_descriptions = {
        "Bold Modern Resume": "Two-column resume with dark sidebar skill bars, ideal for creatives and developers to display technical expertise visually.",
        "Modern Simple Resume": "Single-column blue-themed resume highlighting skills and experience, ideal for IT professionals, developers, and technical roles.",
        "Modern Professional Resume": "Elegant two-column resume with professional typography, ideal for corporate roles, management roles, and traditional industries.",
        "Simple Professional Resume": "Header with photo and balanced two-column layout, ideal for client-facing roles, sales, and presentation-focused positions."
    }
    
    for _, name in TEMPLATE_CHOICES:
        # Ensure the template exists
        desired_description = template_descriptions.get(name, 'Professional resume template for various career fields.')
        tmpl, created = ResumeTemplate.objects.get_or_create(
            ms_word_name=name,
            defaults={
                'name': name,
                'description': desired_description,
            }
        )
        # If it already existed, keep the code as source of truth for description and name
        if not created:
            fields_to_update = []
            if tmpl.name != name:
                tmpl.name = name
                fields_to_update.append('name')
            if (tmpl.description or '') != desired_description:
                tmpl.description = desired_description
                fields_to_update.append('description')
            if fields_to_update:
                tmpl.save(update_fields=fields_to_update)


def _redirect_to_login_modal(extra_params=None):
    """
    Central helper to bounce users to home with the global login modal open.
    Accepts optional query params (e.g., next/error) and handles safe URL building.
    """
    params = {'login': '1'}
    if extra_params:
        for key, value in extra_params.items():
            if value:
                params[key] = value
    try:
        base = reverse('index')
    except Exception:
        base = '/'
    query = urlencode(params, doseq=True)
    separator = '&' if '?' in base else '?'
    return redirect(f"{base}{separator}{query}")

def index(request):
    # Visiting Home should require re-login when returning to dashboards
    request.session['force_dashboard_relogin'] = True
    was_authenticated = request.user.is_authenticated
    # Remember if we need to auto-open the login modal (e.g., coming from protected pages)
    auto_login_modal = was_authenticated or request.GET.get('login') == '1'
    if was_authenticated:
        logout(request)
    return render(request, 'index.html', {'auto_login_modal': auto_login_modal})

@login_required
def dashboard(request):
    # If user returned from public pages (Home/Contact/About), force re-login
    if request.session.pop('force_dashboard_relogin', False):
        logout(request)
        return _redirect_to_login_modal({'next': reverse('dashboard')})
    # Check if user is admin
    if request.user.is_superuser:
        return redirect('admin_dashboard')
    _ensure_core_templates_exist()
    qs = ResumeTemplate.objects.filter(is_active=True, ms_word_name__in=ALLOWED_MS_WORD_NAMES)
    # Order per ALLOWED_MS_WORD_NAMES and cap to 4
    ms_to_tmpl = {t.ms_word_name: t for t in qs}
    ordered = [ms_to_tmpl[name] for name in ALLOWED_MS_WORD_NAMES if name in ms_to_tmpl][:4]
    return render(request, 'dashboard.html', {"db_templates": ordered})

@login_required
def template_gallery(request):
    _ensure_core_templates_exist()
    qs = ResumeTemplate.objects.filter(is_active=True, ms_word_name__in=ALLOWED_MS_WORD_NAMES)
    ms_to_tmpl = {t.ms_word_name: t for t in qs}
    ordered = [ms_to_tmpl[name] for name in ALLOWED_MS_WORD_NAMES if name in ms_to_tmpl][:4]
    return render(request, 'template_gallery.html', {"db_templates": ordered})

@login_required
def create_resume(request, template_key: str):
    # Simple role toggle via query param ?role=student|professional
    role = request.GET.get('role') or 'student'
    if request.method == 'POST':
        # Collect form fields for both roles
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        summary = request.POST.get('summary', '').strip()
        skills = request.POST.get('skills', '').strip()
        # Student specific
        education = request.POST.get('education', '').strip()
        projects = request.POST.get('projects', '').strip()
        internships = request.POST.get('internships', '').strip()
        achievements = request.POST.get('achievements', '').strip()
        hobbies = request.POST.get('hobbies', '').strip()
        # Professional specific
        experience = request.POST.get('experience', '').strip()
        certifications = request.POST.get('certifications', '').strip()
        prof_achievements = request.POST.get('prof_achievements', '').strip()
        # Optional profile photo
        photo_b64 = None
        if 'photo' in request.FILES:
            try:
                photo_b64 = base64.b64encode(request.FILES['photo'].read()).decode('ascii')
            except Exception:
                photo_b64 = None

        # Store minimal resume record
        template_obj, _ = ResumeTemplate.objects.get_or_create(
            name=dict(TEMPLATE_CHOICES).get(template_key, template_key),
            defaults={"description": template_key}
        )
        resume = Resume.objects.create(
            user=request.user,
            name=f"{full_name or request.user.username} - {template_obj.name}",
            template=template_obj,
        )
        Activity.objects.create(user=request.user, action=f"Created resume {resume.name}")

        # Stash collected fields in session for quick generation
        request.session['resume_data'] = {
            'template_key': template_key,
            'role': role,
            'full_name': full_name,
            'email': email,
            'phone': phone,
            'address': address,
            'summary': summary,
            'skills': skills,
            'education': education,
            'projects': projects,
            'internships': internships,
            'achievements': achievements,
            'hobbies': hobbies,
            'experience': experience,
            'certifications': certifications,
            'prof_achievements': prof_achievements,
            'photo_b64': photo_b64,
        }
        return redirect('resume_ready')

    return render(request, 'create_resume.html', {
        'template_key': template_key,
        'role': role,
        'template_name': dict(TEMPLATE_CHOICES).get(template_key, template_key)
    })

@login_required
def create_resume_db(request, template_id: int):
    role = request.GET.get('role') or 'student'
    template_obj = get_object_or_404(ResumeTemplate, id=template_id, is_active=True)
    if request.method == 'POST':
        # Reuse same POST handling as create_resume
        request.POST = request.POST.copy()
        # Tag selected DB template id in session data later
        # Collect fields
        full_name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        summary = request.POST.get('summary', '').strip()
        skills = request.POST.get('skills', '').strip()
        education = request.POST.get('education', '').strip()
        projects = request.POST.get('projects', '').strip()
        internships = request.POST.get('internships', '').strip()
        achievements = request.POST.get('achievements', '').strip()
        hobbies = request.POST.get('hobbies', '').strip()
        experience = request.POST.get('experience', '').strip()
        certifications = request.POST.get('certifications', '').strip()
        prof_achievements = request.POST.get('prof_achievements', '').strip()
        photo_b64 = None
        if 'photo' in request.FILES:
            try:
                photo_b64 = base64.b64encode(request.FILES['photo'].read()).decode('ascii')
            except Exception:
                photo_b64 = None

        resume = Resume.objects.create(
            user=request.user,
            name=f"{full_name or request.user.username} - {template_obj.name}",
            template=template_obj,
        )
        Activity.objects.create(user=request.user, action=f"Created resume {resume.name}")

        # Map human template name back to internal key used for layout generation
        name_to_key = {v: k for k, v in TEMPLATE_CHOICES}
        mapped_key = name_to_key.get(template_obj.ms_word_name or template_obj.name, 'bold-modern')
        request.session['resume_data'] = {
            'template_key': mapped_key,
            'template_id': template_obj.id,
            'role': role,
            'full_name': full_name,
            'email': email,
            'phone': phone,
            'address': address,
            'summary': summary,
            'skills': skills,
            'education': education,
            'projects': projects,
            'internships': internships,
            'achievements': achievements,
            'hobbies': hobbies,
            'experience': experience,
            'certifications': certifications,
            'prof_achievements': prof_achievements,
            'photo_b64': photo_b64,
        }
        return redirect('resume_ready')

    # Map human template name back to internal key for initial render too
    name_to_key = {v: k for k, v in TEMPLATE_CHOICES}
    mapped_key = name_to_key.get(template_obj.ms_word_name or template_obj.name, 'bold-modern')
    return render(request, 'create_resume.html', {
        'template_key': mapped_key,
        'role': role,
        'template_name': template_obj.name
    })

@login_required
def resume_ready(request):
    data = request.session.get('resume_data') or {}
    return render(request, 'resume_ready.html', {'data': data, 'template_choices': TEMPLATE_CHOICES})

def _generate_docx_bytes(data: dict) -> bytes:
    try:
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except Exception:
        # Fallback simple text bytes if package missing
        buffer = BytesIO()
        buffer.write((data.get('full_name', 'Resume') + "\n\n" + data.get('summary', '')).encode('utf-8'))
        return buffer.getvalue()
    # If an uploaded DOCX exists for this template, try using docxtpl to render placeholders
    template_key = data.get('template_key', '')
    tmpl = None
    template_id = data.get('template_id')
    if template_id:
        tmpl = ResumeTemplate.objects.filter(id=template_id).first()
    if tmpl is None:
        tmpl = ResumeTemplate.objects.filter(name__iexact=dict(TEMPLATE_CHOICES).get(template_key, template_key)).first()
    if tmpl and tmpl.docx_file:
        try:
            from docxtpl import DocxTemplate, InlineImage
            from docx.shared import Inches
            tpl = DocxTemplate(tmpl.docx_file.path)
            # Optional profile photo as InlineImage if template uses {{ photo }}
            photo_inline = None
            b64 = data.get('photo_b64')
            if b64:
                try:
                    img_bytes = base64.b64decode(b64)
                    photo_inline = InlineImage(tpl, BytesIO(img_bytes), width=Inches(1.2))
                except Exception:
                    photo_inline = None
            context = {
                'full_name': data.get('full_name',''),
                'email': data.get('email',''),
                'phone': data.get('phone',''),
                'address': data.get('address',''),
                'summary': data.get('summary',''),
                'skills': data.get('skills',''),
                'education': data.get('education',''),
                'projects': data.get('projects','') or data.get('internships',''),
                'internships': data.get('internships',''),
                'achievements': data.get('achievements','') or data.get('prof_achievements',''),
                'hobbies': data.get('hobbies',''),
                'experience': data.get('experience',''),
                'certifications': data.get('certifications',''),
                'photo': photo_inline,
            }
            bio = BytesIO()
            tpl.render(context)
            tpl.save(bio)
            return bio.getvalue()
        except Exception:
            pass
    # If no uploaded file, try to resolve file from MEDIA_ROOT/msword_templates/<name>.docx
    if tmpl:
        docx_path = os.path.join(getattr(settings, 'MEDIA_ROOT', ''), 'msword_templates', f"{tmpl.name}.docx")
        if os.path.exists(docx_path):
            try:
                from docxtpl import DocxTemplate, InlineImage
                from docx.shared import Inches
                tpl = DocxTemplate(docx_path)
                photo_inline = None
                b64 = data.get('photo_b64')
                if b64:
                    try:
                        img_bytes = base64.b64decode(b64)
                        photo_inline = InlineImage(tpl, BytesIO(img_bytes), width=Inches(1.2))
                    except Exception:
                        photo_inline = None
                context = {
                    'full_name': data.get('full_name',''),
                    'email': data.get('email',''),
                    'phone': data.get('phone',''),
                    'address': data.get('address',''),
                    'summary': data.get('summary',''),
                    'skills': data.get('skills',''),
                    'education': data.get('education',''),
                    'projects': data.get('projects','') or data.get('internships',''),
                    'internships': data.get('internships',''),
                    'achievements': data.get('achievements','') or data.get('prof_achievements',''),
                    'hobbies': data.get('hobbies',''),
                    'experience': data.get('experience',''),
                    'certifications': data.get('certifications',''),
                    'photo': photo_inline,
                }
                bio = BytesIO()
                tpl.render(context)
                tpl.save(bio)
                return bio.getvalue()
            except Exception:
                pass
    # Final fallback: load bundled DOCX templates from the app directory
    try:
        from docxtpl import DocxTemplate, InlineImage  # type: ignore
        from docx.shared import Inches
    except Exception:
        DocxTemplate = None  # type: ignore
    if DocxTemplate is not None:
        # Map internal keys to existing filenames in users/templates/resume_templates/
        key_to_filename = {
            'bold-modern': 'bold_modern.docx',
            'modern-simple-it': 'Modern_simple.docx',
            'modern-professional': 'modern_professional.docx',
            'simple-with-photo': 'simple_photo.docx',
        }
        key = data.get('template_key', '')
        filename = key_to_filename.get(key)
        if filename:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            candidate = os.path.join(app_dir, 'templates', 'resume_templates', filename)
            if os.path.exists(candidate):
                try:
                    tpl = DocxTemplate(candidate)
                    photo_inline = None
                    b64 = data.get('photo_b64')
                    if b64:
                        try:
                            img_bytes = base64.b64decode(b64)
                            photo_inline = InlineImage(tpl, BytesIO(img_bytes), width=Inches(1.2))
                        except Exception:
                            photo_inline = None
                    context = {
                        'full_name': data.get('full_name',''),
                        'email': data.get('email',''),
                        'phone': data.get('phone',''),
                        'address': data.get('address',''),
                        'summary': data.get('summary',''),
                        'skills': data.get('skills',''),
                        'education': data.get('education',''),
                        'projects': data.get('projects','') or data.get('internships',''),
                        'internships': data.get('internships',''),
                        'achievements': data.get('achievements','') or data.get('prof_achievements',''),
                        'hobbies': data.get('hobbies',''),
                        'experience': data.get('experience',''),
                        'certifications': data.get('certifications',''),
                        'photo': photo_inline,
                    }
                    bio = BytesIO()
                    tpl.render(context)
                    tpl.save(bio)
                    return bio.getvalue()
                except Exception:
                    pass
    document = Document()
    key = data.get('template_key', '')

    def add_contact(doc: 'Document'):
        doc.add_heading('Contact', level=1)
        p = doc.add_paragraph(f"Email: {data.get('email','')}")
        doc.add_paragraph(f"Phone: {data.get('phone','')}")
        if data.get('address'):
            doc.add_paragraph(f"Address: {data.get('address')}")

    def add_skills(doc: 'Document', title_color=None):
        h = doc.add_heading('Skills', level=1)
        if title_color:
            run = h.runs[0]
            run.font.color.rgb = title_color
        for skill in [s.strip() for s in data.get('skills','').split(',') if s.strip()]:
            doc.add_paragraph(skill, style='List Bullet')

    def add_section(doc: 'Document', title: str, text: str, title_color=None):
        if not text:
            return
        h = doc.add_heading(title, level=1)
        if title_color:
            run = h.runs[0]
            run.font.color.rgb = title_color
        doc.add_paragraph(text)
    
    def add_experience_section(doc: 'Document', title: str, data: dict, title_color=None):
        # Parse experience JSON if provided
        experience_items = []
        try:
            import json
            raw_exp = data.get('experience') or ''
            parsed_exp = json.loads(raw_exp)
            if isinstance(parsed_exp, list):
                for item in parsed_exp:
                    if not isinstance(item, dict):
                        continue
                    designation = (item.get('designation') or '').strip()
                    duration = (item.get('duration') or '').strip()
                    description = (item.get('description') or '').strip()
                    if designation or duration or description:
                        experience_items.append({
                            'designation': designation,
                            'duration': duration,
                            'description': description,
                        })
        except Exception:
            experience_items = []
        
        h = doc.add_heading(title, level=1)
        if title_color:
            run = h.runs[0]
            run.font.color.rgb = title_color
        
        if experience_items:
            for exp in experience_items:
                if exp.get('designation'):
                    p = doc.add_paragraph()
                    run = p.add_run(exp['designation'])
                    run.bold = True
                    run.font.size = Pt(11)
                if exp.get('duration'):
                    p = doc.add_paragraph(exp['duration'])
                    p.style = 'Intense Quote'
                if exp.get('description'):
                    doc.add_paragraph(exp['description'])
                doc.add_paragraph()  # Add spacing between experiences
        elif data.get('experience') and data.get('experience') != '[]':
            doc.add_paragraph(data['experience'])

    # Bold Modern: bold colored headings, summary top, then skills, experience/education
    if key == 'bold-modern':
        # Add photo if available
        b64 = data.get('photo_b64')
        if b64:
            try:
                img_bytes = base64.b64decode(b64)
                img_stream = BytesIO(img_bytes)
                paragraph = document.add_paragraph()
                run = paragraph.add_run()
                run.add_picture(img_stream, width=Inches(1.2))
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            except Exception:
                pass
        heading = document.add_heading(data.get('full_name', 'Resume'), 0)
        for r in heading.runs:
            r.font.bold = True
        if data.get('summary'):
            p = document.add_paragraph(data['summary'])
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        color = RGBColor(0x00, 0x4a, 0xad)
        add_contact(document)
        add_skills(document, title_color=color)
        if data.get('role') == 'student':
            add_section(document, 'Education', data.get('education',''), title_color=color)
            add_section(document, 'Internships / Projects', data.get('projects','') or data.get('internships',''), title_color=color)
            add_section(document, 'Achievements', data.get('achievements',''), title_color=color)
            add_section(document, 'Hobbies', data.get('hobbies',''), title_color=color)
        else:
            add_experience_section(document, 'Experience', data, title_color=color)
            add_section(document, 'Certifications', data.get('certifications',''), title_color=color)
            add_section(document, 'Achievements', data.get('prof_achievements',''), title_color=color)

    # Modern simple IT: skills first, tech-forward, then experience/education, then summary
    elif key == 'modern-simple-it':
        heading = document.add_heading(data.get('full_name', 'Resume'), 0)
        add_skills(document)
        if data.get('role') == 'student':
            add_section(document, 'Internships / Projects', data.get('projects','') or data.get('internships',''))
            add_section(document, 'Education', data.get('education',''))
            add_section(document, 'Achievements', data.get('achievements',''))
            add_section(document, 'Hobbies', data.get('hobbies',''))
        else:
            add_experience_section(document, 'Experience', data)
            add_section(document, 'Certifications', data.get('certifications',''))
            add_section(document, 'Achievements', data.get('prof_achievements',''))
        add_contact(document)
        if data.get('summary'):
            add_section(document, 'Summary', data.get('summary',''))

    # Modern professional: summary, experience, skills, contact
    elif key == 'modern-professional':
        # Add photo if available
        b64 = data.get('photo_b64')
        if b64:
            try:
                img_bytes = base64.b64decode(b64)
                img_stream = BytesIO(img_bytes)
                paragraph = document.add_paragraph()
                run = paragraph.add_run()
                run.add_picture(img_stream, width=Inches(1.2))
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            except Exception:
                pass
        document.add_heading(data.get('full_name', 'Resume'), 0)
        add_section(document, 'Professional Summary', data.get('summary',''))
        if data.get('role') == 'student':
            add_section(document, 'Education', data.get('education',''))
            add_section(document, 'Internships / Projects', data.get('projects','') or data.get('internships',''))
            add_section(document, 'Achievements', data.get('achievements',''))
            add_section(document, 'Hobbies', data.get('hobbies',''))
        else:
            add_experience_section(document, 'Experience', data)
            add_section(document, 'Certifications', data.get('certifications',''))
            add_section(document, 'Achievements', data.get('prof_achievements',''))
        add_skills(document)
        add_contact(document)

    # Basic professional branch retained for backward compatibility if key provided, not shown in UI
    elif key == 'basic-professional':
        h = document.add_heading(data.get('full_name', 'Resume'), 0)
        for r in h.runs:
            r.font.bold = True
            r.font.size = Pt(20)
        add_contact(document)
        if data.get('role') == 'student':
            add_section(document, 'Education', data.get('education',''))
            add_section(document, 'Internships / Projects', data.get('projects','') or data.get('internships',''))
            add_section(document, 'Achievements', data.get('achievements',''))
            add_section(document, 'Hobbies', data.get('hobbies',''))
        else:
            add_experience_section(document, 'Experience', data)
            add_section(document, 'Certifications', data.get('certifications',''))
            add_section(document, 'Achievements', data.get('prof_achievements',''))
        add_skills(document)
        add_section(document, 'Summary', data.get('summary',''))

    # Simple with photo: name only (no photo)
    elif key == 'simple-with-photo':
        heading = document.add_heading(data.get('full_name', 'Resume'), 0)
        for r in heading.runs:
            r.font.bold = True
            r.font.size = Pt(22)
        add_section(document, 'Summary', data.get('summary',''))
        add_contact(document)
        if data.get('role') == 'student':
            add_section(document, 'Education', data.get('education',''))
            add_section(document, 'Projects', data.get('projects',''))
        else:
            add_experience_section(document, 'Experience', data)
            add_section(document, 'Certifications', data.get('certifications',''))
        add_skills(document)

    else:
        # Default to a basic layout of an existing template
        document.add_heading(data.get('full_name', 'Resume'), 0)
        add_section(document, 'Summary', data.get('summary',''))
        add_contact(document)
        add_skills(document)
        if data.get('role') == 'student':
            add_section(document, 'Education', data.get('education',''))
            add_section(document, 'Projects', data.get('projects',''))
        else:
            add_experience_section(document, 'Experience', data)
            add_section(document, 'Certifications', data.get('certifications',''))
    bio = BytesIO()
    document.save(bio)
    return bio.getvalue()

def _generate_pdf_bytes(data: dict) -> bytes:
    # Render HTML template and convert to PDF with xhtml2pdf
    try:
        html = _render_resume_html(data)
        return _html_to_pdf(html)
    except Exception:
        # If HTML conversion fails, fallback to DOCX bytes
        return _generate_docx_bytes(data)

def _render_resume_html(data: dict) -> str:
    key = data.get('template_key') or 'bold-modern'
    template_map = {
        'bold-modern': 'resume_html/bold-modern.html',
        'modern-simple-it': 'resume_html/modern-simple-it.html',
        'modern-professional': 'resume_html/modern-professional.html',
        'simple-with-photo': 'resume_html/simple-with-photo.html',
    }
    template_name = template_map.get(key, 'resume_html/bold-modern.html')
    template = get_template(template_name)
    # Parse projects JSON if provided
    projects_items = []
    try:
        import json
        raw = data.get('projects') or ''
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                title = (item.get('title') or '').strip()
                duration = (item.get('duration') or '').strip()
                description = (item.get('description') or '').strip()
                if title or duration or description:
                    projects_items.append({
                        'title': title,
                        'duration': duration,
                        'description': description,
                    })
    except Exception:
        projects_items = []
    # Parse internships JSON if provided
    internships_items = []
    try:
        import json
        raw_intern = data.get('internships') or ''
        parsed_intern = json.loads(raw_intern)
        if isinstance(parsed_intern, list):
            for item in parsed_intern:
                if not isinstance(item, dict):
                    continue
                title = (item.get('title') or '').strip()
                duration = (item.get('duration') or '').strip()
                tech = (item.get('tech') or '').strip()
                description = (item.get('description') or '').strip()
                if title or duration or tech or description:
                    internships_items.append({
                        'title': title,
                        'duration': duration,
                        'tech': tech,
                        'description': description,
                    })
    except Exception:
        internships_items = []
    # Parse education JSON if provided
    education_items = []
    try:
        import json
        raw_edu = data.get('education') or ''
        parsed_edu = json.loads(raw_edu)
        if isinstance(parsed_edu, list):
            for item in parsed_edu:
                if not isinstance(item, dict):
                    continue
                institution = (item.get('institution') or '').strip()
                year = (item.get('year') or '').strip()
                marks = (item.get('marks') or '').strip()
                if institution or year or marks:
                    education_items.append({
                        'institution': institution,
                        'year': year,
                        'marks': marks,
                    })
    except Exception:
        education_items = []
    # Parse experience JSON if provided
    experience_items = []
    try:
        import json
        raw_exp = data.get('experience') or ''
        parsed_exp = json.loads(raw_exp)
        if isinstance(parsed_exp, list):
            for item in parsed_exp:
                if not isinstance(item, dict):
                    continue
                designation = (item.get('designation') or '').strip()
                duration = (item.get('duration') or '').strip()
                description = (item.get('description') or '').strip()
                if designation or duration or description:
                    experience_items.append({
                        'designation': designation,
                        'duration': duration,
                        'description': description,
                    })
    except Exception:
        experience_items = []
    context = {
        'data': data,
        'skills_list': [s.strip() for s in (data.get('skills') or '').split(',') if s.strip()],
        'hobbies_list': [s.strip() for s in (data.get('hobbies') or '').split(',') if s.strip()],
        'projects_items': projects_items,
        'internships_items': internships_items,
        'education_items': education_items,
        'experience_items': experience_items,
    }
    return template.render(context)

def _html_to_pdf(html: str) -> bytes:
    try:
        # Preferred: xhtml2pdf (pure python)
        from xhtml2pdf import pisa
        bio = BytesIO()
        pisa_status = pisa.CreatePDF(html, dest=bio, encoding='utf-8')
        if pisa_status.err:
            raise Exception('xhtml2pdf error')
        return bio.getvalue()
    except Exception:
        # Optional fallback to WeasyPrint if installed
        try:
            from weasyprint import HTML
            bio = BytesIO()
            HTML(string=html).write_pdf(bio)
            return bio.getvalue()
        except Exception:
            # Final fallback: return HTML bytes so user can at least download
            return html.encode('utf-8')

@xframe_options_exempt  # Allow this view in iframes (needed for preview in resume_ready.html)
@login_required
def download_resume(request):
    data = request.session.get('resume_data') or {}
    fmt = request.GET.get('format', 'pdf')  # 'pdf' or 'docx' or 'preview'
    template_name = (data.get('template_key') or '').replace(' ', '_')
    filename_base = ((data.get('full_name') or 'resume') + (f"-{template_name}" if template_name else '')).replace(' ', '_')
    if fmt == 'docx':
        content = _generate_docx_bytes(data)
        response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.docx"'
        return response
    if fmt == 'preview':
        # Return HTML preview inline
        html = _render_resume_html(data)
        response = HttpResponse(html, content_type='text/html; charset=utf-8')
        response['Content-Disposition'] = 'inline; filename="preview.html"'
        return response
    else:
        content = _generate_pdf_bytes(data)
        # If content looks like HTML (fallback), serve as HTML; else PDF
        if content[:15].lstrip().lower().startswith(b'<!doctype html') or content[:6].lstrip().lower().startswith(b'<html>'):
            response = HttpResponse(content, content_type='text/html; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename_base}.html"'
            return response
        response = HttpResponse(content, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.pdf"'
        return response

@login_required
def download_all_templates(request):
    import zipfile
    bio = BytesIO()
    fmt = request.GET.get('format', 'pdf')
    data = request.session.get('resume_data') or {}
    with zipfile.ZipFile(bio, 'w', zipfile.ZIP_DEFLATED) as zf:
        for key, name in TEMPLATE_CHOICES:
            data['template_key'] = key
            base = (data.get('full_name') or 'resume').replace(' ', '_')
            if fmt == 'docx':
                blob = _generate_docx_bytes(data)
                zf.writestr(f"{base}-{key}.docx", blob)
            else:
                blob = _generate_pdf_bytes(data)
                zf.writestr(f"{base}-{key}.pdf", blob)
    response = HttpResponse(bio.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = 'attachment; filename="resumes_all_templates.zip"'
    return response

@login_required
def admin_dashboard(request):
    # If admin returned from public pages (Home/Contact/About), force re-login
    if request.session.pop('force_dashboard_relogin', False):
        logout(request)
        return _redirect_to_login_modal({'next': reverse('admin_dashboard')})
    # Only allow Admin user to access this
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    # Get statistics
    total_users = User.objects.filter(is_superuser=False).count()
    total_templates = ResumeTemplate.objects.count()
    total_resumes = Resume.objects.count()
    recent_activities = Activity.objects.order_by('-timestamp')[:10]
    
    context = {
        'total_users': total_users,
        'total_templates': total_templates,
        'total_resumes': total_resumes,
        'recent_activities': recent_activities,
    }
    return render(request, 'admin_dashboard.html', context)

@login_required
@require_GET
def preview_template(request, template_id: int):
    tmpl = get_object_or_404(ResumeTemplate, id=template_id, is_active=True)
    # Map to internal key for rendering HTML
    name_to_key = {v: k for k, v in TEMPLATE_CHOICES}
    mapped_key = name_to_key.get(tmpl.ms_word_name or tmpl.name, 'bold-modern')
    # Provide lightweight sample data for preview
    sample = {
        'template_key': mapped_key,
        'role': 'professional',
        'full_name': 'Alex Johnson',
        'email': 'alex.johnson@example.com',
        'phone': '(555) 123-4567',
        'address': 'New York, NY',
        'summary': 'IT specialist with 5+ years improving reliability and automating workflows.',
        'skills': 'Python, Django, Docker, AWS, CI/CD, Git, Linux',
        'education': 'B.S. in Computer Science, 2018',
        'experience': 'Led migration to AWS, reduced costs by 20%; built CI/CD pipelines.',
        'certifications': 'AWS SAA, Linux+, ITIL',
        'prof_achievements': 'Employee of the Year 2023',
    }
    html = _render_resume_html(sample)
    
    # Wrap with back button
    back_button_html = '''
    <div style="position: fixed; top: 20px; left: 20px; z-index: 1000;">
        <a href="{% url 'dashboard' %}" style="background: #004aad; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px; font-weight: bold; box-shadow: 0 2px 5px rgba(0,0,0,0.2);">
            ← Back to Dashboard
        </a>
    </div>
    '''
    
    # Replace the template tag with actual URL
    from django.urls import reverse
    dashboard_url = reverse('dashboard')
    back_button_html = back_button_html.replace("{% url 'dashboard' %}", dashboard_url)
    
    # Insert back button at the beginning of body
    if '<body>' in html:
        html = html.replace('<body>', f'<body>{back_button_html}')
    else:
        html = back_button_html + html
    
    return HttpResponse(html, content_type='text/html; charset=utf-8')

@login_required
@require_GET
def download_activities_pdf(request):
    # Only admins can download activities
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    # Fetch activities (latest 200 for practicality)
    activities = Activity.objects.select_related('user').order_by('-timestamp')[:200]
    # Render HTML table and convert to PDF
    template = get_template('admin/activities_pdf.html')
    html = template.render({
        'generated_at': Activity.objects.order_by('-timestamp').first().timestamp if activities else None,
        'activities': activities,
    })
    pdf_bytes = _html_to_pdf(html)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="recent_activities.pdf"'
    return response

def logout_view(request):
    logout(request)
    return redirect('index')


def getstarted(request):
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Create UserProfile with is_approved=False
            UserProfile.objects.create(user=user, is_approved=False)
            # Don't auto-login - user must wait for admin approval
            messages.success(request, 'Registration successful! Please wait for admin approval before logging in.')
            return redirect('index')
    else:
        form = SignupForm()
    return render(request, 'getstarted.html', {'form': form})


def login_view(request):
    def _safe_redirect_to_modal(error=None, next_url=None):
        extra = {}
        if error:
            extra['error'] = error
        if next_url:
            extra['next'] = next_url
        return _redirect_to_login_modal(extra)

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        role = request.POST.get('role')
        next_url = request.POST.get('next')
        
        print(f"Login attempt - Username: {username}, Role: {role}")  # Debug line
        
        user = authenticate(request, username=username, password=password)
        if user:
            print(f"Authentication successful for user: {user.username}")  # Debug line
            
            # Check if user is approved (skip for superusers)
            if not user.is_superuser:
                # Auto-approve users created before the approval feature (Nov 10, 2025)
                approval_feature_date = timezone.make_aware(datetime(2025, 11, 10))
                
                try:
                    profile = user.profile
                    # If user was created before approval feature but not approved, auto-approve
                    if not profile.is_approved and user.date_joined < approval_feature_date:
                        profile.is_approved = True
                        profile.approved_at = timezone.now()
                        profile.save()
                    elif not profile.is_approved:
                        messages.error(request, 'Your account is pending admin approval. Please wait for approval before logging in.')
                        return _safe_redirect_to_modal(error='approval', next_url=next_url)
                except UserProfile.DoesNotExist:
                    # If profile doesn't exist, it's an old user - auto-approve them
                    is_old_user = user.date_joined < approval_feature_date
                    profile = UserProfile.objects.create(
                        user=user, 
                        is_approved=is_old_user,
                        approved_at=timezone.now() if is_old_user else None
                    )
                    if not is_old_user:
                        # New user without profile needs approval
                        messages.error(request, 'Your account is pending admin approval. Please wait for approval before logging in.')
                        return _safe_redirect_to_modal(error='approval', next_url=next_url)
                    # Old user is auto-approved, continue with login
            
            login(request, user)
            # Clear any pending re-login requirement upon fresh auth
            request.session.pop('force_dashboard_relogin', None)
            # Honor ?next= when it's a safe local URL
            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            # Check if user is admin and redirect accordingly
            if user.is_superuser:
                return redirect('admin_dashboard')
            else:
                return redirect('dashboard')
        else:
            print(f"Authentication failed for username: {username}")  # Debug line
            # Add error message for invalid credentials
            messages.error(request, 'Invalid username or password. Please check your credentials and try again.')
            # Redirect to home and open the global login modal
            return _safe_redirect_to_modal(error='credentials', next_url=next_url)
    
    # For GET requests, redirect to home and open the global login modal
    next_url = request.GET.get('next')
    error = request.GET.get('error')
    return _safe_redirect_to_modal(error=error, next_url=next_url)

@login_required
def manage_users(request):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    users = User.objects.filter(is_superuser=False).order_by('-date_joined')
    # Ensure all users have profiles (for existing users)
    # Auto-approve users created before the approval feature (Nov 10, 2025)
    approval_feature_date = timezone.make_aware(datetime(2025, 11, 10))
    
    for user in users:
        profile, created = UserProfile.objects.get_or_create(user=user)
        # Auto-approve existing users (created before approval feature)
        if created and user.date_joined < approval_feature_date:
            profile.is_approved = True
            profile.approved_at = timezone.now()
            profile.save()
    
    return render(request, 'manage_users.html', {'users': users})

@login_required
def approve_user(request, user_id):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    user = get_object_or_404(User, id=user_id, is_superuser=False)
    profile, created = UserProfile.objects.get_or_create(user=user, defaults={'is_approved': False})
    
    if not profile.is_approved:
        from django.utils import timezone
        profile.is_approved = True
        profile.approved_at = timezone.now()
        profile.save()
        messages.success(request, f'User {user.username} has been approved successfully.')
    else:
        messages.info(request, f'User {user.username} is already approved.')
    
    return redirect('manage_users')

@login_required
def delete_user(request, user_id):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    user = get_object_or_404(User, id=user_id, is_superuser=False)
    if request.method == 'POST':
        username = user.username
        user.delete()
        messages.success(request, f'User {username} has been deleted successfully.')
        return redirect('manage_users')
    
    return render(request, 'confirm_delete_user.html', {'user': user})

@login_required
def manage_templates(request):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    templates = ResumeTemplate.objects.all().order_by('-created_at')
    return render(request, 'manage_templates.html', {'templates': templates})

@login_required
def add_template(request):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    if request.method == 'POST':
        # Admin provides only the MS Word template name, we mirror it to name
        ms_word_name = (request.POST.get('ms_word_name') or '').strip()
        if ms_word_name:
            tmpl = ResumeTemplate(name=ms_word_name, description='', ms_word_name=ms_word_name)
            tmpl.save()
            messages.success(request, 'Template added successfully.')
            return redirect('manage_templates')
        else:
            messages.error(request, 'Please provide the MS Word template name.')
    
    return render(request, 'add_template.html')

@login_required
def edit_template(request, template_id):
    if not request.user.is_superuser:
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    tmpl = get_object_or_404(ResumeTemplate, id=template_id)
    if request.method == 'POST':
        # Allow updating the MS Word template name and description
        ms_word_name = (request.POST.get('ms_word_name') or '').strip()
        description = (request.POST.get('description') or '').strip()
        if ms_word_name:
            tmpl.name = ms_word_name
            tmpl.ms_word_name = ms_word_name
        # Description is optional; allow clearing as well
        tmpl.description = description
        tmpl.save()
        messages.success(request, 'Template updated successfully.')
        return redirect('manage_templates')
    return render(request, 'edit_template.html', {'template': tmpl})

@login_required
def delete_template(request, template_id):
    if request.user.username != 'Admin':
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    template = get_object_or_404(ResumeTemplate, id=template_id)
    if request.method == 'POST':
        template_name = template.name
        template.delete()
        messages.success(request, f'Template {template_name} has been deleted successfully.')
        return redirect('manage_templates')
    
    return render(request, 'confirm_delete_template.html', {'template': template})
