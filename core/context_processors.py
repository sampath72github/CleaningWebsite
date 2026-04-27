from django.conf import settings


def site_settings(request) -> dict:
    return {
        "COMPANY_NAME": "CleanLife LLC",
        "COMPANY_TAGLINE": "Clean without compromise.",
        "COMPANY_PHONE": "(610) 555-0182",
        "COMPANY_EMAIL": "hello@cleanlifellc.com",
        "COMPANY_ADDRESS": "Allentown, PA 18101",
        "SERVICE_AREA": "Lehigh County, Pennsylvania",
        "STRIPE_PUBLIC_KEY": settings.STRIPE_PUBLIC_KEY,
    }
