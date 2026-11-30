export function updateCartCount(count) {
  const badge = document.getElementById("cartCount");
  if (!badge) {
    return;
  }

  const next = String(count);
  if (badge.textContent.trim() === next) {
    return;
  }

  badge.textContent = next;
  badge.setAttribute("aria-label", `Cart item count: ${next}`);
  badge.classList.toggle("cart-count-zero", Number(count) === 0);
  badge.classList.remove("cart-count-bump");
  void badge.offsetWidth;
  badge.classList.add("cart-count-bump");
  window.setTimeout(() => badge.classList.remove("cart-count-bump"), 500);
}

window.updateCartCount = updateCartCount;
