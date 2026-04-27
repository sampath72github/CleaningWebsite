from django import forms
from scheduling.models import ScheduleChangeRequest, Feedback


class ScheduleChangeRequestForm(forms.ModelForm):
    class Meta:
        model = ScheduleChangeRequest
        fields = ["requested_date", "requested_time", "reason"]
        widgets = {
            "requested_date": forms.DateInput(attrs={"type": "date"}),
            "requested_time": forms.TimeInput(attrs={"type": "time"}),
            "reason": forms.Textarea(attrs={"rows": 3, "placeholder": "Let us know why you need to reschedule…"}),
        }


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["rating", "comment"]
        widgets = {
            "rating": forms.RadioSelect(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(1, 6)]),
            "comment": forms.Textarea(attrs={"rows": 3, "placeholder": "Tell us about your cleaning experience…"}),
        }
