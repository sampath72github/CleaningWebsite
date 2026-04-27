from django import forms
from accounts.models import Customer


class CustomerProfileForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["phone", "address", "city", "state", "zip_code"]
        widgets = {
            "address": forms.TextInput(attrs={"placeholder": "123 Maple Street"}),
            "city": forms.TextInput(),
            "state": forms.TextInput(attrs={"maxlength": 2}),
            "zip_code": forms.TextInput(attrs={"maxlength": 10}),
        }
