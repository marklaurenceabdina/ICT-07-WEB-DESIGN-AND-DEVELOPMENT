from app.services import get_cart_for_request, serialize_cart


def cart_context(request):
    if request.user.is_authenticated or request.session.session_key:
        return {"cart_summary": serialize_cart(get_cart_for_request(request))}
    return {"cart_summary": {"count": 0, "total": "0.00", "items": []}}
