from django.contrib.auth.views import LoginView
from django.urls import reverse_lazy
from django.views.generic import CreateView

from app.forms import SignupForm, StyledAuthenticationForm
from app.services import merge_session_cart


class SignupView(CreateView):
    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("login")


class MarketplaceLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = StyledAuthenticationForm

    def form_valid(self, form):
        session_key = self.request.session.session_key
        response = super().form_valid(form)
        merge_session_cart(session_key, self.request.user)
        return response
