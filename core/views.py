from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.mail import send_mail, EmailMultiAlternatives
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.urls import reverse
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.http import JsonResponse, HttpResponse, Http404
from django.template.loader import render_to_string
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.utils import timezone
from io import BytesIO

from .models import (
    ContactMessage, UserProfile, Services, Project, Client,
    Internship, TeamMember,
)


# ============================================
# EMAIL HELPERS
# ============================================
def send_internship_decision_email(internship, request=None):
    """Send an approval or rejection email to the applicant.

    For approved applicants, includes a signed 30-day download link to the
    placement letter PDF.
    """
    if internship.status == 'approved':
        subject = 'Your internship application has been approved'
    else:
        subject = 'Your internship application — decision'

    # Build a signed download URL (only for approved)
    download_url = ''
    if internship.status == 'approved':
        signer = TimestampSigner()
        token = signer.sign(str(internship.id))
        path = reverse('core:download_placement_letter_public', args=[token])
        if request is not None:
            base = request.build_absolute_uri('/').rstrip('/')
        else:
            base = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000').rstrip('/')
        download_url = f"{base}{path}"

    try:
        html_body = render_to_string(
            'core/emails/internship_decision.html',
            {
                'internship': internship,
                'status': internship.status,
                'download_url': download_url,
                'site_name': 'Realife Technologies',
                'contact_email': getattr(settings, 'DEFAULT_FROM_EMAIL',
                                         'info@reallifetechnologies.com'),
            },
        )
    except Exception:
        html_body = None

    text_body = (
        f"Hello {internship.full_name},\n\n"
        f"Your internship application has been {internship.status}.\n\n"
    )
    if download_url:
        text_body += f"Download your placement letter: {download_url}\n\n"
    text_body += "Thank you for your interest in Realife Technologies.\n\n— Realife Technologies"

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[internship.email],
        )
        if html_body:
            msg.attach_alternative(html_body, 'text/html')
        msg.send(fail_silently=True)
    except Exception:
        pass


def _build_placement_pdf(internship):
    """Generate the placement letter as PDF bytes.

    Uses WeasyPrint if available, otherwise falls back to reportlab.
    """
    html_string = render_to_string(
        'core/placement_letter.html',
        {'internship': internship},
    )

    # Preferred: WeasyPrint (HTML → PDF, exact rendering)
    try:
        from weasyprint import HTML
        return HTML(string=html_string).write_pdf()
    except Exception:
        pass

    # Fallback: reportlab (pure Python)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            rightMargin=2 * cm, leftMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('Title', parent=styles['Heading1'],
                                 textColor=HexColor('#1a1a2e'),
                                 fontSize=20, spaceAfter=12)
    body = styles['BodyText']

    story = []
    story.append(Paragraph('Realife Technologies', title_style))
    story.append(Paragraph('The Technology that Inspires', body))
    story.append(Spacer(1, 18))
    story.append(Paragraph('Internship Placement Letter', styles['Heading2']))
    story.append(Spacer(1, 12))
    story.append(Paragraph(f'Dear {internship.full_name},', body))
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        'Following your recent application and our review process, we are pleased '
        'to confirm your placement as an Intern at Realife Technologies.', body))
    story.append(Spacer(1, 14))

    data = [
        ['Full Name', internship.full_name],
        ['Email', internship.email],
        ['Institution', internship.institution or '—'],
        ['Field', internship.field_of_study or '—'],
        ['Duration', internship.duration or '—'],
        ['Start Date', internship.start_date.strftime('%b %d, %Y') if internship.start_date else '—'],
    ]
    table = Table(data, colWidths=[4 * cm, 11 * cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), HexColor('#fff9ec')),
        ('BOX', (0, 0), (-1, -1), 0.5, HexColor('#f5c842')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(table)
    story.append(Spacer(1, 18))
    story.append(Paragraph('Sincerely,', body))
    story.append(Spacer(1, 36))
    story.append(Paragraph('<b>Human Resources</b><br/>Realife Technologies', body))

    doc.build(story)
    return buf.getvalue()


# ============================================
# PUBLIC PAGES
# ============================================
def home(request):
    services = Services.objects.filter(is_active=True)[:6]
    projects_posts = (
        Project.objects.filter(is_active=True)
        .order_by('order', '-created_at')[:6]
    )
    clients = (
        Client.objects.filter(is_active=True)
        .order_by('order', '-created_at')[:4]
    )
    context = {
        'services': services,
        'projects_posts': projects_posts,
        'clients': clients,
        'company_name': 'Real Life Technologies',
    }
    return render(request, 'core/home.html', context)


def about(request):
    context = {
        'company_name': 'Real Life Technologies',
        'founded_year': '2024',
    }
    return render(request, 'core/about.html', context)


def team_api(request):
    members = TeamMember.objects.filter(is_active=True)
    data = []
    for m in members:
        data.append({
            'name': m.name,
            'role': m.role,
            'bio': m.bio,
            'photo': m.photo.url if m.photo else None,
            'email': m.email,
            'linkedin': m.linkedin,
            'twitter': m.twitter,
            'instagram': m.instagram,
        })
    return JsonResponse(data, safe=False)


def services_page(request):
    services = Services.objects.filter(is_active=True)
    context = {
        'services': services,
        'company_name': 'Real Life Technologies',
    }
    return render(request, 'core/services.html', context)


def projects_list(request):
    projects_qs = (
        Project.objects.filter(is_active=True)
        .order_by('order', '-created_at')
    )
    paginator = Paginator(projects_qs, 9)
    page = request.GET.get('page', 1)
    try:
        projects = paginator.page(page)
    except PageNotAnInteger:
        projects = paginator.page(1)
    except EmptyPage:
        projects = paginator.page(paginator.num_pages)

    context = {
        'projects': projects,
        'paginator': paginator,
        'title': 'Our Projects',
        'description': 'Real work, real impact — across communities and causes.',
    }
    return render(request, 'core/projects_list.html', context)


def project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id, is_active=True)
    related_projects = (
        Project.objects.filter(is_active=True)
        .exclude(id=project.id)
        .order_by('order', '-created_at')[:3]
    )
    context = {
        'project': project,
        'related_projects': related_projects,
    }
    return render(request, 'core/project_detail.html', context)


def clients_list(request):
    clients_qs = (
        Client.objects.filter(is_active=True)
        .order_by('order', '-created_at')
    )
    paginator = Paginator(clients_qs, 12)
    page = request.GET.get('page', 1)
    try:
        clients = paginator.page(page)
    except PageNotAnInteger:
        clients = paginator.page(1)
    except EmptyPage:
        clients = paginator.page(paginator.num_pages)

    context = {
        'clients': clients,
        'paginator': paginator,
        'title': 'Our Clients',
        'description': 'Organisations that trust us to build and deliver.',
    }
    return render(request, 'core/clients_list.html', context)

def contact(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        phone = (request.POST.get('phone') or '').strip()
        subject = request.POST.get('subject')
        message = request.POST.get('message')

        if not name or not email or not subject or not message:
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'core/contact.html')

        try:
            ContactMessage.objects.create(
                name=name,
                email=email,
                phone=phone,
                subject=subject,
                message=message,
            )
            try:
                send_mail(
                    subject=f"Contact Form: {subject}",
                    message=(
                        f"From: {name} ({email})\n"
                        f"Phone: {phone or '—'}\n\n"
                        f"{message}"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[getattr(settings, 'ADMIN_EMAIL',
                                            'info@reallifetech.com')],
                    fail_silently=True,
                )
            except Exception:
                pass
            messages.success(request, 'Thank you for your message! We will get back to you soon. 🙏')
            return redirect('core:contact')
        except Exception as e:
            messages.error(request, f'Error sending message: {str(e)}')
            return render(request, 'core/contact.html')

    return render(request, 'core/contact.html')

def internship(request):
    """Public internship application page."""
    if request.method == 'POST':
        full_name = (request.POST.get('full_name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        phone = (request.POST.get('phone') or '').strip()
        institution = (request.POST.get('institution') or '').strip()
        field_of_study = (request.POST.get('field_of_study') or '').strip()
        duration = (request.POST.get('duration') or '').strip()
        message = (request.POST.get('message') or '').strip()

        if not full_name or not email:
            messages.error(request, 'Name and email are required.')
            return render(request, 'core/internship.html')

        try:
            Internship.objects.create(
                full_name=full_name, email=email, phone=phone,
                institution=institution, field_of_study=field_of_study,
                duration=duration, message=message,
            )
            messages.success(
                request,
                'Your application has been submitted. We will get back to you soon.'
            )
            return redirect('core:internship')
        except Exception as e:
            messages.error(request, f'Error submitting application: {str(e)}')

    return render(request, 'core/internship.html')


# ============================================
# AUTH
# ============================================
def register_page(request):
    if request.user.is_authenticated:
        return redirect('core:home')

    admin_exists = UserProfile.objects.filter(role='admin', status='approved').exists()

    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip().lower()
        phone = (request.POST.get('phone') or '').strip()
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')
        role = request.POST.get('role', 'it_specialist')

        if not email or not phone or not password1 or not password2:
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if '@' not in email or '.' not in email.split('@')[-1]:
            messages.error(request, 'Enter a valid email address.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        digits = ''.join(c for c in phone if c.isdigit())
        if len(digits) < 9:
            messages.error(request, 'Enter a valid phone number.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if password1 != password2:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if len(password1) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if role not in ('admin', 'it_specialist'):
            messages.error(request, 'Invalid role.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if role == 'admin' and admin_exists:
            messages.error(request, 'An admin already exists. Only one admin can register.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'This email is already registered.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        if UserProfile.objects.filter(phone=phone).exists():
            messages.error(request, 'This phone number is already registered.')
            return render(request, 'core/register.html', {'admin_exists': admin_exists})

        try:
            user = User.objects.create_user(
                username=email, email=email, password=password1,
            )
            if role == 'admin':
                user.is_staff = True
                user.is_active = True
                user.save()
                UserProfile.objects.create(
                    user=user, phone=phone, role='admin', status='approved',
                )
                login(request, user)
                messages.success(request, 'Welcome! Your admin account is ready.')
                return redirect('core:admin_dashboard')
            else:
                user.is_active = False
                user.save()
                UserProfile.objects.create(
                    user=user, phone=phone, role='it_specialist', status='pending',
                )
                messages.success(request, 'Your account is pending approval by the admin.')
                return redirect('core:login')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')

    return render(request, 'core/register.html', {'admin_exists': admin_exists})


def login_page(request):
    if request.user.is_authenticated:
        try:
            if request.user.profile.role == 'admin':
                return redirect('core:admin_dashboard')
        except UserProfile.DoesNotExist:
            pass
        return redirect('core:home')

    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip().lower()
        password = request.POST.get('password', '')

        if not email or not password:
            messages.error(request, 'Please enter your email and password.')
            return render(request, 'core/login.html')

        try:
            user_obj = User.objects.get(email__iexact=email)
            username = user_obj.username
        except User.DoesNotExist:
            messages.error(request, 'Invalid email or password.')
            return render(request, 'core/login.html')

        try:
            profile = UserProfile.objects.get(user=user_obj)
            if profile.status == 'pending':
                messages.error(request, 'Your account is still pending approval.')
                return render(request, 'core/login.html')
            if profile.status == 'rejected':
                messages.error(request, 'Your account was rejected by an admin.')
                return render(request, 'core/login.html')
        except UserProfile.DoesNotExist:
            pass

        user = authenticate(request, username=username, password=password)
        if user is not None:
            if not user.is_active:
                messages.error(request, 'Your account is not yet active.')
                return render(request, 'core/login.html')

            login(request, user)
            if not request.POST.get('remember_me'):
                request.session.set_expiry(0)
            messages.success(request, 'Welcome back!')

            try:
                if user.profile.role == 'admin':
                    return redirect('core:admin_dashboard')
            except UserProfile.DoesNotExist:
                pass
            return redirect('core:home')

        messages.error(request, 'Invalid email or password.')

    return render(request, 'core/login.html')


def logout_page(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('core:home')


@login_required(login_url='core:login')
def profile(request):
    try:
        profile = UserProfile.objects.get(user=request.user)
    except UserProfile.DoesNotExist:
        profile = None
    context = {'profile': profile, 'user': request.user}
    return render(request, 'core/profile.html', context)


# ============================================
# DASHBOARD
# ============================================
@login_required(login_url='core:login')
def admin_dashboard(request):
    try:
        if request.user.profile.role != 'admin':
            messages.error(request, 'Only admins can view the dashboard.')
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    pending_users = UserProfile.objects.filter(role='it_specialist', status='pending').count()
    total_clients = Client.objects.filter(is_active=True).count()
    total_projects = Project.objects.filter(is_active=True).count()
    pending_internships = Internship.objects.filter(status='pending').count()
    unread_messages = ContactMessage.objects.filter(is_read=False).count()

    recent_internships = Internship.objects.filter(status='pending').order_by('-created_at')[:5]
    recent_messages = ContactMessage.objects.filter(is_read=False).order_by('-created_at')[:5]

    context = {
        'pending_users': pending_users,
        'total_clients': total_clients,
        'total_projects': total_projects,
        'pending_internships': pending_internships,
        'unread_messages': unread_messages,
        'recent_internships': recent_internships,
        'recent_messages': recent_messages,
    }
    return render(request, 'core/dashboard/admin_dashboard.html', context)


# ============================================
# USERS (approvals)
# ============================================
@login_required(login_url='core:login')
def admin_pending(request):
    try:
        if request.user.profile.role != 'admin':
            messages.error(request, 'Only admins can view this page.')
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    pending = UserProfile.objects.filter(role='it_specialist', status='pending').order_by('-registered_at')
    approved = UserProfile.objects.filter(role='it_specialist', status='approved').order_by('-approved_at')
    rejected = UserProfile.objects.filter(role='it_specialist', status='rejected').order_by('-registered_at')

    context = {
        'pending': pending, 'approved': approved, 'rejected': rejected,
        'pending_count': pending.count(),
        'approved_count': approved.count(),
        'rejected_count': rejected.count(),
    }
    return render(request, 'core/dashboard/admin_pending.html', context)


@login_required(login_url='core:login')
def admin_approve(request, user_id):
    try:
        if request.user.profile.role != 'admin':
            messages.error(request, 'Only admins can approve accounts.')
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    profile = get_object_or_404(UserProfile, id=user_id, role='it_specialist')
    profile.approve()
    profile.user.is_active = True
    profile.user.save()
    messages.success(request, f'{profile.user.email} has been approved.')
    return redirect('core:admin_pending')


@login_required(login_url='core:login')
def admin_reject(request, user_id):
    try:
        if request.user.profile.role != 'admin':
            messages.error(request, 'Only admins can reject accounts.')
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    profile = get_object_or_404(UserProfile, id=user_id, role='it_specialist')
    profile.reject()
    profile.user.is_active = False
    profile.user.save()
    messages.warning(request, f'{profile.user.email} has been rejected.')
    return redirect('core:admin_pending')


# ============================================
# CLIENTS (admin)
# ============================================
@login_required(login_url='core:login')
def admin_clients(request):
    try:
        if request.user.profile.role != 'admin':
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            name = (request.POST.get('name') or '').strip()
            website_url = (request.POST.get('website_url') or '').strip()
            logo = request.FILES.get('logo')
            if not name:
                messages.error(request, 'Client name is required.')
            else:
                Client.objects.create(
                    name=name, website_url=website_url or None, logo=logo,
                    order=request.POST.get('order', 0) or 0, is_active=True,
                )
                messages.success(request, f'Client "{name}" added.')

        elif action == 'edit':
            client = get_object_or_404(Client, id=request.POST.get('client_id'))
            name = (request.POST.get('name') or '').strip()
            website_url = (request.POST.get('website_url') or '').strip()
            if not name:
                messages.error(request, 'Client name is required.')
            else:
                client.name = name
                client.website_url = website_url or None
                client.order = request.POST.get('order', 0) or 0
                client.is_active = request.POST.get('is_active') == 'on'
                logo = request.FILES.get('logo')
                if logo:
                    if client.logo:
                        client.logo.delete()
                    client.logo = logo
                client.save()
                messages.success(request, f'Client "{name}" updated.')

        elif action == 'delete':
            client = get_object_or_404(Client, id=request.POST.get('client_id'))
            client_name = client.name
            client.delete()
            messages.success(request, f'Client "{client_name}" deleted.')

        return redirect('core:admin_clients')

    clients = Client.objects.all().order_by('order', '-created_at')
    return render(request, 'core/dashboard/admin_clients.html', {'clients': clients})


# ============================================
# PROJECTS (admin)
# ============================================
@login_required(login_url='core:login')
def admin_projects(request):
    try:
        if request.user.profile.role != 'admin':
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            title = (request.POST.get('title') or '').strip()
            description = (request.POST.get('description') or '').strip()
            website_url = (request.POST.get('website_url') or '').strip()
            if not title or not description:
                messages.error(request, 'Title and description are required.')
            else:
                Project.objects.create(
                    title=title, description=description,
                    website_url=website_url or None,
                    order=request.POST.get('order', 0) or 0, is_active=True,
                )
                messages.success(request, f'Project "{title}" added.')

        elif action == 'edit':
            project = get_object_or_404(Project, id=request.POST.get('project_id'))
            title = (request.POST.get('title') or '').strip()
            description = (request.POST.get('description') or '').strip()
            website_url = (request.POST.get('website_url') or '').strip()
            if not title or not description:
                messages.error(request, 'Title and description are required.')
            else:
                project.title = title
                project.description = description
                project.website_url = website_url or None
                project.order = request.POST.get('order', 0) or 0
                project.is_active = request.POST.get('is_active') == 'on'
                project.save()
                messages.success(request, f'Project "{title}" updated.')

        elif action == 'delete':
            project = get_object_or_404(Project, id=request.POST.get('project_id'))
            title = project.title
            project.delete()
            messages.success(request, f'Project "{title}" deleted.')

        return redirect('core:admin_projects')

    projects = Project.objects.all().order_by('order', '-created_at')
    return render(request, 'core/dashboard/admin_projects.html', {'projects': projects})


# ============================================
# TEAM MEMBERS (admin)
# ============================================
@login_required(login_url='core:login')
def admin_team(request):
    try:
        if request.user.profile.role != 'admin':
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            name = (request.POST.get('name') or '').strip()
            role = (request.POST.get('role') or '').strip()
            bio = (request.POST.get('bio') or '').strip()
            photo = request.FILES.get('photo')
            email = (request.POST.get('email') or '').strip()
            linkedin = (request.POST.get('linkedin') or '').strip()
            twitter = (request.POST.get('twitter') or '').strip()
            instagram = (request.POST.get('instagram') or '').strip()
            if not name or not role:
                messages.error(request, 'Name and role are required.')
            else:
                TeamMember.objects.create(
                    name=name, role=role, bio=bio, photo=photo,
                    email=email, linkedin=linkedin, twitter=twitter,
                    instagram=instagram,
                    order=request.POST.get('order', 0) or 0, is_active=True,
                )
                messages.success(request, f'Team member "{name}" added.')

        elif action == 'edit':
            member = get_object_or_404(TeamMember, id=request.POST.get('member_id'))
            name = (request.POST.get('name') or '').strip()
            role = (request.POST.get('role') or '').strip()
            bio = (request.POST.get('bio') or '').strip()
            if not name or not role:
                messages.error(request, 'Name and role are required.')
            else:
                member.name = name
                member.role = role
                member.bio = bio
                member.email = (request.POST.get('email') or '').strip()
                member.linkedin = (request.POST.get('linkedin') or '').strip()
                member.twitter = (request.POST.get('twitter') or '').strip()
                member.instagram = (request.POST.get('instagram') or '').strip()
                member.order = request.POST.get('order', 0) or 0
                member.is_active = request.POST.get('is_active') == 'on'
                photo = request.FILES.get('photo')
                if photo:
                    if member.photo:
                        member.photo.delete()
                    member.photo = photo
                member.save()
                messages.success(request, f'Team member "{name}" updated.')

        elif action == 'delete':
            member = get_object_or_404(TeamMember, id=request.POST.get('member_id'))
            name = member.name
            member.delete()
            messages.success(request, f'Team member "{name}" deleted.')

        return redirect('core:admin_team')

    members = TeamMember.objects.all().order_by('order', 'name')
    return render(request, 'core/dashboard/admin_team.html', {'members': members})


# ============================================
# MESSAGES (dashboard)
# ============================================
@login_required(login_url='core:login')
def admin_messages(request):
    try:
        if request.user.profile.role != 'admin':
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    if request.method == 'POST':
        action = request.POST.get('action')
        message_id = request.POST.get('message_id')

        if action == 'delete' and message_id:
            msg = get_object_or_404(ContactMessage, id=message_id)
            msg.delete()
            messages.success(request, 'Message deleted.')
        elif action == 'mark_read' and message_id:
            msg = get_object_or_404(ContactMessage, id=message_id)
            msg.is_read = True
            msg.save()
            messages.success(request, 'Message marked as read.')

        return redirect('core:admin_messages')

    msgs = ContactMessage.objects.all().order_by('-created_at')
    context = {
        'messages_list': msgs,
        'total_count': msgs.count(),
        'unread_count': msgs.filter(is_read=False).count(),
    }
    return render(request, 'core/dashboard/admin_messages.html', context)


# ============================================
# INTERNSHIPS (admin)
# ============================================
@login_required(login_url='core:login')
def admin_internships(request):
    try:
        if request.user.profile.role != 'admin':
            return redirect('core:home')
    except UserProfile.DoesNotExist:
        return redirect('core:home')

    if request.method == 'POST':
        action = request.POST.get('action')
        internship_id = request.POST.get('internship_id')

        if action == 'approve' and internship_id:
            internship = get_object_or_404(Internship, id=internship_id)
            internship.status = 'approved'
            # Store approval time if the field exists
            if hasattr(internship, 'approved_at'):
                internship.approved_at = timezone.now()
            internship.save()
            send_internship_decision_email(internship, request=request)
            messages.success(request, f'{internship.full_name} approved — email sent.')

        elif action == 'reject' and internship_id:
            internship = get_object_or_404(Internship, id=internship_id)
            internship.status = 'rejected'
            internship.save()
            send_internship_decision_email(internship, request=request)
            messages.warning(request, f'{internship.full_name} rejected — email sent.')

        elif action == 'edit' and internship_id:
            internship = get_object_or_404(Internship, id=internship_id)
            old_status = internship.status
            internship.full_name = (request.POST.get('full_name') or internship.full_name).strip()
            internship.email = (request.POST.get('email') or internship.email).strip()
            internship.phone = (request.POST.get('phone') or '').strip()
            internship.institution = (request.POST.get('institution') or '').strip()
            internship.field_of_study = (request.POST.get('field_of_study') or '').strip()
            internship.duration = (request.POST.get('duration') or '').strip()
            internship.message = request.POST.get('message', '')
            status = request.POST.get('status')
            if status in ('pending', 'approved', 'rejected'):
                internship.status = status
            if hasattr(internship, 'approved_at') and status == 'approved' and old_status != 'approved':
                internship.approved_at = timezone.now()
            internship.save()

            # If status changed to approved/rejected via edit, send email too
            if status != old_status and status in ('approved', 'rejected'):
                send_internship_decision_email(internship, request=request)

            messages.success(request, f'{internship.full_name} updated.')

        elif action == 'delete' and internship_id:
            internship = get_object_or_404(Internship, id=internship_id)
            name = internship.full_name
            internship.delete()
            messages.success(request, f'{name} deleted.')

        return redirect('core:admin_internships')

    pending = Internship.objects.filter(status='pending').order_by('-created_at')
    approved = Internship.objects.filter(status='approved').order_by('-created_at')
    rejected = Internship.objects.filter(status='rejected').order_by('-created_at')

    context = {
        'pending': pending, 'approved': approved, 'rejected': rejected,
        'pending_count': pending.count(),
        'approved_count': approved.count(),
        'rejected_count': rejected.count(),
    }
    return render(request, 'core/dashboard/admin_internships.html', context)


# ============================================
# PLACEMENT LETTER PDF
# ============================================
@login_required(login_url='core:login')
def download_placement_letter(request, internship_id):
    """Admin-only download of the placement letter PDF."""
    internship = get_object_or_404(Internship, id=internship_id)

    is_admin = (
        hasattr(request.user, 'profile')
        and getattr(request.user.profile, 'role', None) == 'admin'
    )
    if not is_admin:
        raise Http404

    if internship.status != 'approved':
        return HttpResponse(
            'Placement letter is only available for approved internships.',
            status=403, content_type='text/plain',
        )

    pdf_bytes = _build_placement_pdf(internship)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    safe_name = internship.full_name.replace(' ', '_')
    response['Content-Disposition'] = (
        f'attachment; filename="Placement_Letter_{safe_name}.pdf"'
    )
    return response


def download_placement_letter_public(request, token):
    """Public, signed-link download of the placement letter PDF.

    Token is signed with TimestampSigner and valid for 30 days.
    """
    signer = TimestampSigner()
    try:
        internship_id = signer.unsign(token, max_age=60 * 60 * 24 * 30)
    except SignatureExpired:
        return HttpResponse('This download link has expired.', status=410,
                            content_type='text/plain')
    except BadSignature:
        raise Http404

    internship = get_object_or_404(Internship, id=internship_id, status='approved')
    pdf_bytes = _build_placement_pdf(internship)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    safe_name = internship.full_name.replace(' ', '_')
    response['Content-Disposition'] = (
        f'attachment; filename="Placement_Letter_{safe_name}.pdf"'
    )
    return response


# ============================================
# PASSWORD RESET
# ============================================
def forgot_password(request):
    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip().lower()
        if not email:
            messages.error(request, 'Please enter your email address.')
            return render(request, 'core/forgot_password.html')

        try:
            user = User.objects.get(email__iexact=email)
            try:
                profile = UserProfile.objects.get(user=user)
                if profile.status in ('pending', 'rejected'):
                    raise User.DoesNotExist
            except UserProfile.DoesNotExist:
                raise User.DoesNotExist

            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_path = reverse('core:reset_password', kwargs={
                'uidb64': uid, 'token': token,
            })
            reset_url = f"{settings.SITE_URL.rstrip('/')}{reset_path}"

            subject = "Reset your Real Life Technologies password"
            message = (
                f"Hello,\n\n"
                f"We received a request to reset the password for the account "
                f"associated with this email address.\n\n"
                f"Click the link below to set a new password:\n\n"
                f"{reset_url}\n\n"
                f"If you did not request a password reset, you can safely ignore this email.\n\n"
                f"— Real Life Technologies"
            )
            send_mail(
                subject=subject, message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email], fail_silently=False,
            )
        except (User.DoesNotExist, Exception):
            pass

        messages.success(
            request,
            'If an account exists for that email, we have sent a password reset link.'
        )
        return redirect('core:login')

    return render(request, 'core/forgot_password.html')


def reset_password(request, uidb64, token):
    user = None
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    token_ok = user is not None and default_token_generator.check_token(user, token)
    if not token_ok:
        messages.error(request, 'This password reset link is invalid or has expired.')
        return redirect('core:forgot_password')

    if request.method == 'POST':
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')

        if not password1 or not password2:
            messages.error(request, 'Please fill in both password fields.')
            return render(request, 'core/reset_password.html',
                          {'uidb64': uidb64, 'token': token})
        if password1 != password2:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'core/reset_password.html',
                          {'uidb64': uidb64, 'token': token})
        if len(password1) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
            return render(request, 'core/reset_password.html',
                          {'uidb64': uidb64, 'token': token})

        user.set_password(password1)
        user.save()
        messages.success(request, 'Your password has been reset. You can now log in.')
        return redirect('core:login')

    return render(request, 'core/reset_password.html',
                  {'uidb64': uidb64, 'token': token})
