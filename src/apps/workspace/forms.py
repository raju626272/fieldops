from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from apps.sites.models import Site
from apps.ui.forms import (
    BootstrapFormMixin,
    validate_alphabetical_name,
    validate_phone_number,
    validate_safe_text,
)

from .models import Shift, TechnicianProfile

DAY_CHOICES = [
    ("0", "Monday"),
    ("1", "Tuesday"),
    ("2", "Wednesday"),
    ("3", "Thursday"),
    ("4", "Friday"),
    ("5", "Saturday"),
    ("6", "Sunday"),
]


class ShiftForm(BootstrapFormMixin, forms.ModelForm):
    days = forms.MultipleChoiceField(
        choices=DAY_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Working Days",
        help_text="Select all days when this shift is active.",
    )

    class Meta:
        model = Shift
        fields = [
            "code",
            "name",
            "start_time",
            "end_time",
            "site",
            "is_active",
            "notes",
        ]
        widgets = {
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, org=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.org = org
        if org:
            # Bind instance organization before ModelForm._post_clean invokes Shift.clean()
            if not self.instance.organization_id:
                self.instance.organization = org
            self.fields["site"].queryset = Site.objects.filter(organization=org).order_by("name")
        if self.instance and self.instance.pk:
            self.fields["days"].initial = [str(d) for d in (self.instance.days_of_week or [])]
        else:
            self.fields["days"].initial = ["0", "1", "2", "3", "4"]

    def clean_days(self):
        selected = self.cleaned_data.get("days") or []
        return [int(d) for d in selected]

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip().upper()
        if not code:
            raise ValidationError("Shift code is required.")
        qs = Shift.objects.filter(organization=self.org, code=code)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"A shift with code '{code}' already exists.")
        return code

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.days_of_week = self.cleaned_data["days"]
        if self.org:
            instance.organization = self.org
        if commit:
            instance.save()
        return instance


class TechnicianProfileForm(BootstrapFormMixin, forms.ModelForm):
    skills_text = forms.CharField(
        label="Skills (comma-separated)",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={
            "placeholder": "e.g. Electrical, HVAC, Hydraulics, PLC",
            "maxlength": "500",
            "data-live-validate": "true",
            "data-csv-alpha": "true",
        }),
        help_text="Enter relevant technical disciplines separated by commas.",
    )
    certifications_text = forms.CharField(
        label="Certifications (comma-separated)",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={
            "placeholder": "e.g. OSHA 30, EPA Universal, ISO 9001",
            "maxlength": "500",
            "data-live-validate": "true",
            "data-csv-alpha": "true",
        }),
        help_text="Enter recognized safety or professional certifications.",
    )

    class Meta:
        model = TechnicianProfile
        fields = [
            "shift",
            "primary_site",
            "hourly_rate",
            "max_active_jobs",
            "availability_status",
            "emergency_contact",
            "emergency_phone",
            "notes",
        ]
        widgets = {
            "max_active_jobs": forms.NumberInput(attrs={
                "min": "1",
                "max": "10000",
                "step": "1",
                "required": "required",
                "data-live-validate": "true",
            }),
            "hourly_rate": forms.NumberInput(attrs={
                "min": "0",
                "max": "999999.99",
                "step": "0.01",
                "placeholder": "e.g. 45.00",
                "data-live-validate": "true",
            }),
            "emergency_phone": forms.TextInput(attrs={
                "type": "tel",
                "maxlength": "32",
                "placeholder": "e.g. 9876543210 or +91 98765 43210",
                "autocomplete": "tel",
                "data-live-validate": "true",
            }),
            "emergency_contact": forms.TextInput(attrs={
                "maxlength": "100",
                "minlength": "2",
                "pattern": r"^[A-Za-z\s'-]+$",
                "title": "Emergency contact person must contain only alphabetical characters (min 2 characters).",
                "placeholder": "e.g. Priya Sharma",
                "data-live-validate": "true",
            }),
            "notes": forms.Textarea(attrs={
                "rows": 2,
                "maxlength": "2000",
                "placeholder": "Special dispatch instructions, PPE notes, or territory details...",
                "data-live-validate": "true",
            }),
        }

    def __init__(self, *args, org=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.org = org
        self.fields["max_active_jobs"].min_value = 1
        self.fields["max_active_jobs"].max_value = 10000
        self.fields["max_active_jobs"].widget.attrs["min"] = "1"
        self.fields["max_active_jobs"].widget.attrs["max"] = "10000"
        self.fields["hourly_rate"].min_value = Decimal("0")
        self.fields["hourly_rate"].max_value = Decimal("999999.99")
        self.fields["hourly_rate"].widget.attrs["min"] = "0"
        self.fields["hourly_rate"].widget.attrs["max"] = "999999.99"
        if org:
            self.fields["shift"].queryset = Shift.objects.filter(organization=org, is_active=True).order_by("name")
            self.fields["primary_site"].queryset = Site.objects.filter(organization=org).order_by("name")
        if self.instance and self.instance.pk:
            self.fields["skills_text"].initial = ", ".join(self.instance.skills or [])
            self.fields["certifications_text"].initial = ", ".join(self.instance.certifications or [])

    def _clean_csv_items(self, raw_text: str, *, field_label: str, item_max_len: int) -> list[str]:
        val = (raw_text or "").strip()
        if not val:
            return []
        validate_safe_text(val, field_label=field_label, max_len=500, required=False)
        items = [part.strip() for part in val.split(",") if part.strip()]
        if len(items) > 25:
            raise ValidationError(f"{field_label} cannot contain more than 25 entries.")
        deduped = []
        seen = set()
        for item in items:
            if len(item) > item_max_len:
                raise ValidationError(f"Each entry in {field_label.lower()} cannot exceed {item_max_len} characters.")
            if not any(ch.isalpha() for ch in item):
                raise ValidationError(
                    f"Each entry in {field_label.lower()} must include alphabetical characters (e.g. '{item}' is invalid)."
                )
            key = item.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(item)
        return deduped

    def clean_shift(self):
        shift = self.cleaned_data.get("shift")
        if shift and self.org and shift.organization_id != self.org.pk:
            raise ValidationError("Selected shift does not belong to this organization.")
        return shift

    def clean_primary_site(self):
        site = self.cleaned_data.get("primary_site")
        if site and self.org and site.organization_id != self.org.pk:
            raise ValidationError("Selected primary site does not belong to this organization.")
        return site

    def clean_max_active_jobs(self):
        val = self.cleaned_data.get("max_active_jobs")
        if val is None:
            raise ValidationError("Max active work orders is required.")
        if val < 1:
            raise ValidationError("Max active work orders must be at least 1.")
        if val > 10000:
            raise ValidationError("Max active work orders cannot exceed 10,000.")
        return val

    def clean_hourly_rate(self):
        val = self.cleaned_data.get("hourly_rate")
        if val is None:
            return None
        if val < Decimal("0"):
            raise ValidationError("Hourly labor rate cannot be negative.")
        if val > Decimal("999999.99"):
            raise ValidationError("Hourly labor rate cannot exceed 999,999.99.")
        return val

    def clean_emergency_phone(self):
        return validate_phone_number(self.cleaned_data.get("emergency_phone"))

    def clean_emergency_contact(self):
        val = (self.cleaned_data.get("emergency_contact") or "").strip()
        if not val:
            return ""
        return validate_alphabetical_name(val, field_label="Emergency contact person", min_len=2, required=False)

    def clean_skills_text(self):
        return self._clean_csv_items(
            self.cleaned_data.get("skills_text", ""),
            field_label="Skills",
            item_max_len=60,
        )

    def clean_certifications_text(self):
        return self._clean_csv_items(
            self.cleaned_data.get("certifications_text", ""),
            field_label="Certifications",
            item_max_len=80,
        )

    def clean_notes(self):
        val = (self.cleaned_data.get("notes") or "").strip()
        if not val:
            return ""
        return validate_safe_text(val, field_label="Operational notes", max_len=2000, required=False)

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.skills = self.cleaned_data["skills_text"]
        instance.certifications = self.cleaned_data["certifications_text"]
        if self.org and not instance.organization_id:
            instance.organization = self.org
        if commit:
            instance.save()
        return instance
