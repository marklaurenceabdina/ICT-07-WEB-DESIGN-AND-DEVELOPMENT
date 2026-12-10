const PASSWORD_MIN_LENGTH = 10;
const UPPERCASE_PATTERN = /[A-Z]/;
const DIGIT_PATTERN = /\d/;

document.querySelectorAll("[data-password-toggle]").forEach((button) => {
  const input = document.getElementById(button.dataset.passwordToggle);
  if (!input) {
    return;
  }
  button.addEventListener("click", () => {
    const showing = input.type === "password";
    input.type = showing ? "text" : "password";
    const label = showing ? "Hide password" : "Show password";
    const eye = button.querySelector("[data-eye-icon]");
    const eyeOff = button.querySelector("[data-eye-off-icon]");
    const srLabel = button.querySelector("[data-password-toggle-label]");
    if (eye) {
      eye.classList.toggle("d-none", showing);
    }
    if (eyeOff) {
      eyeOff.classList.toggle("d-none", !showing);
    }
    if (srLabel) {
      srLabel.textContent = label;
    }
    button.setAttribute("aria-pressed", String(showing));
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
    input.focus();
  });
});

const roleRadios = Array.from(document.querySelectorAll('input[name="role"]'));
const vendorFields = document.querySelector("[data-vendor-fields]");
const companyName = document.querySelector('[name="company_name"]');
const contactEmail = document.querySelector('[name="contact_email"]');

function applyRoleVisibility() {
  const selected = roleRadios.find((radio) => radio.checked);
  const isVendor = Boolean(selected && selected.value === "VENDOR");
  if (vendorFields) {
    vendorFields.hidden = !isVendor;
  }
  if (companyName) {
    companyName.required = isVendor;
  }
  if (contactEmail) {
    contactEmail.required = isVendor;
  }
}

if (roleRadios.length) {
  roleRadios.forEach((radio) => radio.addEventListener("change", applyRoleVisibility));
  applyRoleVisibility();
}

function authFeedbackScope(field) {
  if (field.type === "radio") {
    return field.closest("fieldset") || field.parentElement;
  }
  return field.closest(".mb-3") || field.parentElement;
}

function setAuthError(field, message) {
  const scope = authFeedbackScope(field);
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

function clearAuthError(field) {
  field.classList.remove("is-invalid");
  field.removeAttribute("aria-invalid");
  const scope = authFeedbackScope(field);
  const feedback = scope ? scope.querySelector(".invalid-feedback") : null;
  if (feedback) {
    feedback.textContent = "";
    feedback.classList.remove("d-block");
  }
}

function validatePasswordField(field) {
  const value = String(field.value || "");
  const messages = [];
  if (!value) {
    messages.push("Password is required.");
  } else {
    if (value.length < PASSWORD_MIN_LENGTH) {
      messages.push(`Use at least ${PASSWORD_MIN_LENGTH} characters.`);
    }
    if (!UPPERCASE_PATTERN.test(value)) {
      messages.push("Include an uppercase letter.");
    }
    if (!DIGIT_PATTERN.test(value)) {
      messages.push("Include a digit.");
    }
  }
  if (messages.length) {
    setAuthError(field, messages.join(" "));
    return false;
  }
  clearAuthError(field);
  return true;
}

function validateConfirmField(field) {
  const password = field.form ? field.form.elements.password1 : null;
  const value = String(field.value || "");
  if (!value) {
    setAuthError(field, "Confirm your password.");
    return false;
  }
  if (password && value !== password.value) {
    setAuthError(field, "Passwords do not match.");
    return false;
  }
  clearAuthError(field);
  return true;
}

function validateAuthForm(form) {
  let valid = true;
  let firstInvalid = null;
  const radioNames = new Set();

  function fail(field, message) {
    if (message) {
      setAuthError(field, message);
    }
    valid = false;
    if (!firstInvalid) {
      firstInvalid = field;
    }
  }

  Array.from(form.elements).forEach((field) => {
    if (["hidden", "submit", "button", "reset"].includes(field.type)) {
      return;
    }
    if (field.type === "radio") {
      if (radioNames.has(field.name)) {
        return;
      }
      radioNames.add(field.name);
      const group = Array.from(form.querySelectorAll(`input[name="${field.name}"]`));
      if (!group.some((radio) => radio.checked)) {
        fail(group[0] || field, "Select an option.");
      } else {
        group.forEach(clearAuthError);
      }
      return;
    }
    if (field.name === "password1") {
      if (!validatePasswordField(field)) {
        fail(field, "");
      }
      return;
    }
    if (field.name === "password2") {
      if (!validateConfirmField(field)) {
        fail(field, "");
      }
      return;
    }
    if (field.required && !String(field.value || "").trim()) {
      fail(field, "This field is required.");
      return;
    }
    clearAuthError(field);
  });

  return { valid, firstInvalid };
}

function revalidateAuthField(form, field) {
  if (field.name === "password1") {
    validatePasswordField(field);
    const confirm = form.elements.password2;
    if (confirm && confirm.classList.contains("is-invalid")) {
      validateConfirmField(confirm);
    }
    return;
  }
  if (field.name === "password2") {
    validateConfirmField(field);
    return;
  }
  if (field.type === "radio" || field.classList.contains("is-invalid")) {
    validateAuthForm(form);
  }
}

document.querySelectorAll("[data-loading-form]").forEach((form) => {
  form.noValidate = true;

  form.addEventListener("submit", (event) => {
    const validation = validateAuthForm(form);
    if (!validation.valid) {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (validation.firstInvalid) {
        validation.firstInvalid.focus();
      }
      return;
    }

    const button = form.querySelector("[data-submit-button]");
    const spinner = form.querySelector("[data-submit-spinner]");
    const label = form.querySelector("[data-submit-label]");
    if (button) {
      button.disabled = true;
    }
    if (spinner) {
      spinner.classList.remove("d-none");
    }
    if (label) {
      label.textContent = form.dataset.loadingLabel || "Please wait";
    }
  });

  form.addEventListener("input", (event) => {
    revalidateAuthField(form, event.target);
  });
  form.addEventListener("change", (event) => {
    revalidateAuthField(form, event.target);
  });
});
