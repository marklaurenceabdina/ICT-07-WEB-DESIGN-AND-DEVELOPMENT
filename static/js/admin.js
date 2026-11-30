import { apiFetch } from "./api.js";

function bindApproval(button, action) {
  button.addEventListener("click", async () => {
    const vendorId = Number(button.dataset[action]);
    button.disabled = true;

    try {
      const payload = await apiFetch(`/api/admin/vendors/${vendorId}/approval/`, {
        method: "POST",
        body: JSON.stringify({ action: action === "approveVendor" ? "approve" : "suspend" }),
      });
      const status = document.querySelector(`[data-vendor-status="${vendorId}"]`);
      status.textContent = payload.approval_status;
      window.showToast(`${payload.company_name} updated`);
    } catch (error) {
      window.showToast(error.message || "Unable to update vendor");
    } finally {
      button.disabled = false;
    }
  });
}

document.querySelectorAll("[data-approve-vendor]").forEach((button) => bindApproval(button, "approveVendor"));
document.querySelectorAll("[data-suspend-vendor]").forEach((button) => bindApproval(button, "suspendVendor"));
