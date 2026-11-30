const productForm = document.querySelector("[data-product-form]");

const NUMERIC_FIELDS = ["price", "initial_stock", "reorder_level"];

function productFeedbackScope(field) {
  return field.closest(".mb-3") || field.parentElement || productForm;
}

function setProductError(field, message) {
  const scope = productFeedbackScope(field);
  if (!scope) {
    return;
  }
  let feedback = scope.querySelector(".invalid-feedback");
  if (!feedback) {
    feedback = document.createElement("div");
    feedback.className = "invalid-feedback";
    scope.append(feedback);
  }
  feedback.textContent = message;
  feedback.classList.add("d-block");
  field.classList.add("is-invalid");
  field.setAttribute("aria-invalid", "true");
}

function clearProductError(field) {
  field.classList.remove("is-invalid");
  field.removeAttribute("aria-invalid");
  const scope = productFeedbackScope(field);
  const feedback = scope ? scope.querySelector(".invalid-feedback") : null;
  if (feedback) {
    feedback.textContent = "";
    feedback.classList.remove("d-block");
  }
}

function validateProductField(field) {
  const value = String(field.value || "").trim();
  if (field.required && !value) {
    setProductError(field, "This field is required.");
    return false;
  }
  if (value && NUMERIC_FIELDS.includes(field.name)) {
    const number = Number(value);
    if (!Number.isFinite(number) || number < 0) {
      setProductError(field, "Enter a non-negative number.");
      return false;
    }
  }
  clearProductError(field);
  return true;
}

if (productForm) {
  productForm.noValidate = true;

  productForm.addEventListener("submit", (event) => {
    let valid = true;
    let firstInvalid = null;

    Array.from(productForm.elements).forEach((field) => {
      if (["hidden", "submit", "button", "reset"].includes(field.type)) {
        return;
      }
      if (!validateProductField(field)) {
        valid = false;
        if (!firstInvalid) {
          firstInvalid = field;
        }
      }
    });

    if (!valid) {
      event.preventDefault();
      if (firstInvalid) {
        firstInvalid.focus();
      }
    }
  });

  productForm.addEventListener("input", (event) => {
    if (event.target.classList.contains("is-invalid")) {
      validateProductField(event.target);
    }
  });
  productForm.addEventListener("change", (event) => {
    if (event.target.classList.contains("is-invalid")) {
      validateProductField(event.target);
    }
  });
}
