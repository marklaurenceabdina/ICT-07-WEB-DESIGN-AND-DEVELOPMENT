from django import forms

from app.models import Product


class ProductForm(forms.ModelForm):
    initial_stock = forms.IntegerField(min_value=0, initial=0)
    reorder_level = forms.IntegerField(min_value=0, initial=5)

    class Meta:
        model = Product
        fields = (
            "category",
            "name",
            "slug",
            "description",
            "price",
            "is_active",
        )
