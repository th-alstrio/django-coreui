from django import forms
from django.core.exceptions import ValidationError
from home.models import SystemSettings, ControlJob

AGAIN_CHOICES = [(1, "x1"), (2, "x2"), (4, "x4"), (8, "x8"),
                 (16, "x16"), (32, "x32"), (64, "x64"),
                 (128, "x128"), (256, "x256"), (512, "x512")]

class SettingsForm(forms.ModelForm):
    # Override to force dropdown choices even if model field is IntegerField
    again = forms.ChoiceField(choices=AGAIN_CHOICES, widget=forms.Select(attrs={"class": "form-select"}))

    class Meta:
        model = SystemSettings
        fields = [
            "cycle_count", "num_levels",
            "cycle_duration_s", "temp_low", "temp_high",
            "astep", "atime", "again",
        ]
        help_texts = {
            "cycle_count": "≥ 0",
            "num_levels": "≥ 0",
            "cycle_duration_s": "≥ 0 (seconds)",
            "temp_low": "LOW must be ≤ HIGH",
            "temp_high": "LOW must be ≤ HIGH",
            "astep": "0–65535",
            "atime": "0–255",
            "again": "2^n up to x512",
        }
        widgets = {
            "cycle_count": forms.NumberInput(attrs={"min": 0, "class": "form-control", "inputmode": "numeric"}),
            "num_levels": forms.NumberInput(attrs={"min": 0, "class": "form-control", "inputmode": "numeric"}),
            "cycle_duration_s": forms.NumberInput(attrs={"min": 0, "step": "any", "class": "form-control"}),
            "temp_low": forms.NumberInput(attrs={"step": "any", "class": "form-control"}),
            "temp_high": forms.NumberInput(attrs={"step": "any", "class": "form-control"}),
            "astep": forms.NumberInput(attrs={"min": 0, "max": 65535, "class": "form-control", "inputmode": "numeric"}),
            "atime": forms.NumberInput(attrs={"min": 0, "max": 255, "class": "form-control", "inputmode": "numeric"}),
        }

    # Server-side enforcement
    def clean_astep(self):
        v = self.cleaned_data.get("astep")
        if v is not None and not (0 <= v <= 65535):
            raise ValidationError("ASTEP must be between 0 and 65535.")
        return v

    def clean_atime(self):
        v = self.cleaned_data.get("atime")
        if v is not None and not (0 <= v <= 255):
            raise ValidationError("ATIME must be between 0 and 255.")
        return v

    def clean(self):
        cleaned = super().clean()
        low, high = cleaned.get("temp_low"), cleaned.get("temp_high")
        if low is not None and high is not None and low > high:
            self.add_error("temp_low", "LOW must be ≤ HIGH.")
            self.add_error("temp_high", "HIGH must be ≥ LOW.")
        return cleaned
    
class StartJobForm(forms.Form):
    mode = forms.ChoiceField(
        choices=ControlJob.Mode.choices,
        widget=forms.RadioSelect,
    )
    cycles_target = forms.IntegerField(min_value=1, required=False, widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "Number of cycles"}))
    samples_target = forms.IntegerField(min_value=1, required=False, widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "Samples in machine"}))

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("mode")
        if mode == ControlJob.Mode.FIXED and not cleaned.get("cycles_target"):
            self.add_error("cycles_target", "Required for 'Run N cycles'.")
        if mode == ControlJob.Mode.BY_SAMPLES and not cleaned.get("samples_target"):
            self.add_error("samples_target", "Required for 'Run by samples'.")
        return cleaned
