import logging
from django.conf import settings
from django.urls import reverse
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

logger = logging.getLogger(__name__)


class AccountAdapter(DefaultAccountAdapter):
    def get_login_redirect_url(self, request) -> str:
        if request.user.email == settings.OWNER_EMAIL:
            return reverse("admin:index")
        return reverse("portal:dashboard")


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        if user.email != settings.OWNER_EMAIL:
            from accounts.models import Customer
            Customer.objects.get_or_create(user=user)
            logger.info("Auto-created Customer record for new user %s", user.email)
        else:
            user.is_staff = True
            user.is_superuser = True
            user.save(update_fields=["is_staff", "is_superuser"])
            logger.info("Owner account signed in for the first time: %s", user.email)
        return user
