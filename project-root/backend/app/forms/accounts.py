from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils.text import slugify

from app.models import ApprovalStatus, CustomUser, Role, VendorProfile


def control_attrs(placeholder, autocomplete, extra=None):
    attrs = {
        "class": "form-control",
        "placeholder": placeholder,
        "autocomplete": autocomplete,
    }
    if extra:
        attrs.update(extra)
    return attrs


class BootstrapErrorMixin:
    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            attrs = self.fields[field].widget.attrs
            classes = set(str(attrs.get("class", "")).split())
            classes.add("is-invalid")
            attrs["class"] = " ".join(sorted(classes))


class StyledAuthenticationForm(BootstrapErrorMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            control_attrs("Username", "username", {"autofocus": "autofocus"})
        )
        self.fields["password"].widget.attrs.update(control_attrs("Password", "current-password"))


class SignupForm(BootstrapErrorMixin, UserCreationForm):
    role = forms.ChoiceField(
        choices=(
            (Role.CUSTOMER, "Customer"),
            (Role.VENDOR, "Vendor"),
        ),
        widget=forms.RadioSelect(attrs={"class": "form-check-input role-radio-input"}),
    )
    company_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs=control_attrs("Company name", "organization")),
    )
    contact_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs=control_attrs("vendor@example.com", "email")),
    )

    class Meta:
        model = CustomUser
        fields = ("username", "email", "role", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            control_attrs("Choose a username", "username", {"autofocus": "autofocus"})
        )
        self.fields["email"].widget.attrs.update(control_attrs("you@example.com", "email"))
        self.fields["password1"].widget.attrs.update(control_attrs("At least 10 characters", "new-password"))
        self.fields["password2"].widget.attrs.update(control_attrs("Repeat password", "new-password"))
        self.fields["password1"].help_text = ""

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("role") == Role.VENDOR:
            if not cleaned_data.get("company_name"):
                self.add_error("company_name", "Company name is required for vendors")
            if not cleaned_data.get("contact_email"):
                self.add_error("contact_email", "Contact email is required for vendors")
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]

        if commit:
            user.save()
            if user.role == Role.VENDOR:
                base_slug = slugify(self.cleaned_data["company_name"]) or user.username
                VendorProfile.objects.create(
                    user=user,
                    company_name=self.cleaned_data["company_name"],
                    slug=f"{base_slug[:120]}-{user.username}"[:160],
                    contact_email=self.cleaned_data["contact_email"],
                    approval_status=ApprovalStatus.PENDING,
                )

        return user
