from django import forms
from messaging.models import Message


class NewThreadForm(forms.Form):
    subject = forms.CharField(max_length=255, widget=forms.TextInput(attrs={"placeholder": "Subject"}))
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Your message…"}))


class ReplyForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 3, "placeholder": "Write your reply…"}),
        }
        labels = {"body": ""}
