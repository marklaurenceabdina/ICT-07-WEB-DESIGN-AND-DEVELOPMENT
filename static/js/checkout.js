const checkoutForm = document.querySelector("[data-checkout-form]");

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const DEFAULT_PHONE_PATTERN = /^[0-9+()\s-]{7,30}$/;
const DEFAULT_POSTAL_PATTERN = /^[A-Za-z0-9][A-Za-z0-9\s-]{0,28}[A-Za-z0-9]$/;

function compiledPattern(value, fallback) {
  try {
    return value ? new RegExp(value) : fallback;
  } catch {
    return fallback;
  }
}

function feedbackScope(field) {
  if (field.type === "radio") {
    return field.closest("fieldset") || checkoutForm;
  }
  return field.closest(".mb-3") || field.parentElement || checkoutForm;
}

function setFieldError(field, message) {
  const scope = feedbackScope(field);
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

function clearFieldError(field) {
  field.classList.remove("is-invalid");
  field.removeAttribute("aria-invalid");
  const scope = feedbackScope(field);
  const feedback = scope ? scope.querySelector(".invalid-feedback") : null;
  if (feedback) {
    feedback.textContent = "";
    feedback.classList.remove("d-block");
  }
}

function validateField(field, patterns) {
  if (field.type === "radio") {
    const group = Array.from(checkoutForm.querySelectorAll(`input[name="${field.name}"]`));
    const checked = group.some((radio) => radio.checked);
    if (!checked) {
      setFieldError(group[0] || field, "Select a payment method.");
      return false;
    }
    group.forEach(clearFieldError);
    return true;
  }

  const value = String(field.value || "").trim();
  if (field.required && !value) {
    setFieldError(field, "This field is required.");
    return false;
  }
  if (value && field.name === "email" && !EMAIL_PATTERN.test(value)) {
    setFieldError(field, "Enter a valid email address.");
    return false;
  }
  if (value && field.name === "phone" && !patterns.phone.test(value)) {
    setFieldError(field, "Use 7 to 30 digits or phone characters.");
    return false;
  }
  if (value && field.name === "postal_code" && !patterns.postal.test(value)) {
    setFieldError(field, "Enter a valid postal code.");
    return false;
  }
  clearFieldError(field);
  return true;
}

if (checkoutForm) {
  const patterns = {
    phone: compiledPattern(checkoutForm.dataset.phonePattern, DEFAULT_PHONE_PATTERN),
    postal: compiledPattern(checkoutForm.dataset.postalPattern, DEFAULT_POSTAL_PATTERN),
  };

  function validateCheckoutForm() {
    let valid = true;
    let firstInvalid = null;
    const handled = new Set();

    Array.from(checkoutForm.elements).forEach((field) => {
      if (field.disabled || ["hidden", "submit", "button", "reset"].includes(field.type)) {
        return;
      }
      if (!field.name || handled.has(field.name)) {
        return;
      }
      if (field.type === "radio") {
        handled.add(field.name);
      }
      if (!validateField(field, patterns)) {
        valid = false;
        if (!firstInvalid) {
          firstInvalid = field;
        }
      }
    });

    return { valid, firstInvalid };
  }

  checkoutForm.addEventListener("submit", (event) => {
    if (checkoutForm.dataset.submitting === "true") {
      event.preventDefault();
      return;
    }

    const validation = validateCheckoutForm();
    if (!validation.valid) {
      event.preventDefault();
      if (validation.firstInvalid) {
        validation.firstInvalid.focus();
      }
      return;
    }

    const button = checkoutForm.querySelector("[data-checkout-submit]");
    if (!button || button.disabled) {
      return;
    }

    checkoutForm.dataset.submitting = "true";
    button.disabled = true;
    button.setAttribute("aria-busy", "true");

    const spinner = checkoutForm.querySelector("[data-checkout-spinner]");
    const label = checkoutForm.querySelector("[data-checkout-label]");
    if (spinner) {
      spinner.classList.remove("d-none");
    }
    if (label) {
      label.textContent = "Placing order…";
    }
  });

  checkoutForm.addEventListener("input", (event) => {
    if (event.target.classList.contains("is-invalid")) {
      validateField(event.target, patterns);
    }
  });
  checkoutForm.addEventListener("change", (event) => {
    if (event.target.type === "radio" || event.target.classList.contains("is-invalid")) {
      validateField(event.target, patterns);
    }
  });
}

const errorSummary = document.querySelector("[data-checkout-error-summary]");
if (errorSummary) {
  errorSummary.focus();
}

const summaryToggle = document.querySelector('[data-bs-target="#checkoutSummary"]');
const summaryPanel = document.getElementById("checkoutSummary");
if (summaryToggle && summaryPanel) {
  summaryPanel.addEventListener("shown.bs.collapse", () => {
    summaryToggle.setAttribute("aria-expanded", "true");
  });
  summaryPanel.addEventListener("hidden.bs.collapse", () => {
    summaryToggle.setAttribute("aria-expanded", "false");
  });
}
