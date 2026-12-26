import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { API_ORIGIN } from "../core/config.js";
import { clearChildren, el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

let currentUser = null;

function renderUploadForm() {
  const card = document.getElementById("kyc-upload-card");
  const typeSel = el("select", { class: "hh-select" }, [
    el("option", { value: "gst", text: "GST Certificate" }),
    el("option", { value: "cin", text: "CIN / MCA Extract" }),
    el("option", { value: "incorporation", text: "Certificate of Incorporation" }),
  ]);
  const numIn = el("input", { class: "hh-input", placeholder: "GSTIN / CIN number" });
  const fileIn = el("input", { class: "hh-input", type: "file", accept: ".pdf,.png,.jpg,.jpeg" });
  const compIdIn = el("input", { class: "hh-input", type: "number", placeholder: "Company ID (staff only)" });

  card.replaceChildren(
    el("h3", { class: "mb-3", text: "Submit KYC Document" }),
    el("div", { class: "flex gap-2 flex-wrap items-center" }, [
      currentUser.role !== "recruiter" ? compIdIn : null,
      typeSel,
      numIn,
      fileIn,
      el("button", {
        type: "button",
        class: "hh-btn hh-btn-primary",
        text: "Upload Privately",
        onClick: async () => {
          if (!fileIn.files?.[0]) { toast.warning("Select a PDF/image file."); return; }
          const fd = new FormData();
          fd.append("doc_type", typeSel.value);
          fd.append("document_number", numIn.value.trim());
          fd.append("file", fileIn.files[0]);
          if (currentUser.role !== "recruiter" && compIdIn.value) fd.append("company_id", compIdIn.value);
          try {
            await api.upload("/admin/kyc/", fd);
            toast.success("KYC document uploaded for review.");
            fileIn.value = "";
            numIn.value = "";
            load();
          } catch (err) { toast.error(err.message); }
        },
      }),
    ])
  );
}

async function load() {
  const { data } = await api.get("/admin/kyc/");
  const host = document.getElementById("kyc-list-host");
  clearChildren(host);
  if (!(data || []).length) {
    host.append(createEmptyState({ title: "No KYC submissions yet", message: "Upload a GST, CIN, or incorporation document above." }));
    return;
  }
  const isMod = ["moderator", "super_admin"].includes(currentUser.role);
  data.forEach((d) => {
    const dlUrl = d.download?.download_url
      ? (d.download.download_url.startsWith("http") ? d.download.download_url : `${API_ORIGIN}${d.download.download_url}`)
      : null;
    host.append(
      el("div", { class: "hh-card", style: "padding:18px;" }, [
        el("div", { class: "flex justify-between flex-wrap gap-2 items-start" }, [
          el("div", {}, [
            el("strong", { text: `${d.company_name} — ${d.doc_type_label}` }),
            el("div", { class: "text-xs text-muted mt-1", text: `Level: ${d.verification_level} · Doc#: ${d.document_number || d.domain_email || "—"} · Uploaded ${formatDate(d.created_at)}` }),
            d.expires_at ? el("div", { class: "text-xs text-muted", text: `Valid until: ${formatDate(d.expires_at)}` }) : null,
          ]),
          el("span", { class: `hh-chip ${d.status === "approved" ? "hh-chip-success" : d.status === "rejected" ? "hh-chip-danger" : "hh-chip-warning"}`, text: d.status }),
        ]),
        el("div", { class: "flex gap-2 flex-wrap mt-3" }, [
          dlUrl ? el("a", { class: "hh-btn hh-btn-sm hh-btn-outline", href: dlUrl, target: "_blank", rel: "noopener noreferrer", text: "Download Private Doc" }) : null,
          isMod && d.status === "pending"
            ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Approve (1 yr)", onClick: async () => { await api.post(`/admin/kyc/${d.id}/review/`, { status: "approved", valid_days: 365 }); toast.success("Company verified!"); load(); } })
            : null,
          isMod && d.status === "pending"
            ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Reject", onClick: async () => { await api.post(`/admin/kyc/${d.id}/review/`, { status: "rejected", note: "Document unreadable or mismatched." }); toast.info("KYC rejected."); load(); } })
            : null,
        ]),
      ])
    );
  });
}

(async () => {
  currentUser = await initAdminPage();
  if (!currentUser) return;
  renderUploadForm();
  load();
})();
