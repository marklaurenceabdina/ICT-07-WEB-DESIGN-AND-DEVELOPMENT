from django import forms

from app.models import PaymentMethod


class CheckoutForm(forms.Form):
    full_name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "e.g. Jordan Lee",
                "autocomplete": "name",
            }
        ),
        help_text="Use the name that should appear on the order.",
    )
    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "you@example.com",
                "autocomplete": "email",
            }
        ),
        help_text="Order updates will be sent here.",
    )
    shipping_address = forms.CharField(
        label="Address",
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Street address, suite, unit, etc.",
                "autocomplete": "street-address",
            }
        ),
    )
    city = forms.CharField(
        label="City",
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "City",
                "autocomplete": "address-level2",
            }
        ),
    )
    region = forms.CharField(
        label="Region",
        max_length=100,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "State / province / region",
                "autocomplete": "address-level1",
            }
        ),
        help_text="Optional.",
    )
    postal_code = forms.CharField(
        label="Postal code",
        max_length=30,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Postal code",
                "autocomplete": "postal-code",
            }
        ),
    )
    country = forms.CharField(
        label="Country",
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Country",
                "autocomplete": "country-name",
            }
        ),
    )
    payment_method = forms.ChoiceField(
        label="Payment method",
        choices=PaymentMethod.choices,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
        help_text="Choose how you would like to pay for this order.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            described_by = [f"{name}-help"] if field.help_text else []
            described_by.append(f"{name}-error")
            attrs = field.widget.attrs
            attrs["aria-describedby"] = " ".join(described_by)

    def mark_invalid_fields(self):
        for name, errors in self.errors.items():
            field = self.fields.get(name)
            if not field or not errors:
                continue
            classes = field.widget.attrs.get("class", "").split()
            if "is-invalid" not in classes:
                classes.append("is-invalid")
            field.widget.attrs["class"] = " ".join(classes)
