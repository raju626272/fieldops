from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm

from apps.ui.forms import BootstrapFormMixin, validate_phone_number

from .models import User


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "username"}))
    error_messages = {
        "invalid_login": "Invalid email or password.",
        "inactive": "This account is inactive.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    full_name = forms.CharField(
        max_length=150,
        min_length=2,
        required=True,
        label="Full name",
        widget=forms.TextInput(attrs={
            "placeholder": "e.g. Dinuka Wijesinghe",
            "required": "required",
            "minlength": "2",
            "pattern": r"^[A-Za-z\s'-]+$",
            "title": "Full name must contain only alphabetical characters.",
        }),
    )
    phone = forms.CharField(
        max_length=32,
        required=False,
        label="Phone",
        help_text="Optional. International or national format (minimum 7 digits).",
        widget=forms.TextInput(attrs={"placeholder": "e.g. +94 11 289 9000", "type": "tel"}),
    )

    class Meta:
        model = User
        fields = ["full_name", "phone"]

    def clean_full_name(self):
        from apps.ui.forms import validate_alphabetical_name
        return validate_alphabetical_name(self.cleaned_data.get("full_name"), field_label="Full name")

    def clean_phone(self):
        return validate_phone_number(self.cleaned_data.get("phone"))


def _configure_password_widgets(form_obj, *, include_old: bool = False):
    """Apply consistent placeholders and autocomplete hints to password change/reset forms."""
    if include_old and "old_password" in form_obj.fields:
        form_obj.fields["old_password"].widget.attrs.update({
            "placeholder": "Enter your current password",
            "autocomplete": "current-password",
        })
    if "new_password1" in form_obj.fields:
        form_obj.fields["new_password1"].widget.attrs.update({
            "placeholder": "Enter new password (min 12 characters)",
            "autocomplete": "new-password",
        })
    if "new_password2" in form_obj.fields:
        form_obj.fields["new_password2"].widget.attrs.update({
            "placeholder": "Re-enter new password",
            "autocomplete": "new-password",
        })


class StyledPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    """Password change form styled with Bootstrap 5 form-control classes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _configure_password_widgets(self, include_old=True)


class StyledSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    """Password reset confirm form styled with Bootstrap 5 form-control classes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _configure_password_widgets(self, include_old=False)
