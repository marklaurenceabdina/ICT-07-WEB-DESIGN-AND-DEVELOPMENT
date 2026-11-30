# Manual UI checklist

## Catalog product cards

1. Open `/`, wait for products, and confirm each card has the same top edge and its footer is aligned with the other cards in the same row.
2. Confirm product images use a 16/10 area no taller than 180px, names/descriptions clamp at two lines, and prices show as `$1,234.00` on catalog/cart/orders/checkout pages.
3. At 1200px expect 3 columns, at 768px expect 2 columns, and at 375px expect 1 column with no horizontal overflow or clipped buttons.
4. Click `+` and `−`: quantity updates, `−` is disabled at 1, `+` is disabled at the product stock value, and both buttons are at least 36×36.
5. Type `0`, `-5`, a non-number, and a value above stock, then blur: quantity clamps to 1 or stock.
6. Change quantity to 2, click `Add`, and confirm the cart POST body sends that card's quantity and the cart badge updates.
7. Apply a filter or click `Load more`, then repeat the stepper check on a newly rendered card.
8. For a product with no reviews, confirm only `No reviews yet` appears with no empty stars; for stock 0, confirm `Out of stock`, disabled controls, and disabled `Add`.
9. Confirm the browser console has no errors during these checks.

## Escaped product content

1. Create a product named `<img src=x onerror=alert(1)>` and open `/`.
2. Confirm the catalog card shows the name as visible text, the rendered HTML contains `&lt;img`, and the raw tag `<img src=x onerror=alert(1)>` never appears.
3. Confirm no image request, script execution, or alert occurs while browsing the catalog or cart.
