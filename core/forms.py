from django import forms
from core.models import ContactInquiry


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactInquiry
        fields = ["name", "email", "phone", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Your full name"}),
            "email": forms.EmailInput(attrs={"placeholder": "your@email.com"}),
            "phone": forms.TextInput(attrs={"placeholder": "(610) 555-0100"}),
            "message": forms.Textarea(attrs={"rows": 4, "placeholder": "Tell us about your home and what you need…"}),
        }
