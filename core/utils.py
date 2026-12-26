# core/utils.py
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings


def send_internship_decision_email(internship):
    """Send an approval or rejection email to the applicant."""
    subject_map = {
        'approved': 'Your internship application has been approved',
        'rejected': 'Your internship application — decision',
    }
    subject = subject_map.get(internship.status, 'Internship application update')

    html_body = render_to_string(
        'core/emails/internship_decision.html',
        {
            'internship': internship,
            'status': internship.status,
            'site_name': 'Realife Technologies',
            'contact_email': getattr(settings, 'DEFAULT_FROM_EMAIL', 'info@reallifetech.com'),
        },
    )

    text_body = (
        f"Hello {internship.full_name},\n\n"
        f"Your internship application has been {internship.status}.\n\n"
        f"Thank you for your interest in Realife Technologies.\n\n"
        f"— Realife Technologies"
    )

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[internship.email],
    )
    msg.attach_alternative(html_body, 'text/html')
    msg.send(fail_silently=True)