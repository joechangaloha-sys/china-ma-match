const upload = document.querySelector("[data-studio-upload]");
const fileInput = upload.querySelector('input[type="file"]');
const drop = upload.querySelector("[data-drop]");
const selected = upload.querySelector("[data-selected-files]");
const error = upload.querySelector("[data-upload-error]");

if (location.hash === "#teaser-profile") document.querySelector("#teaser-profile").open = true;

upload.dataset.enhanced = "";
function showFiles() {
  const files = Array.from(fileInput.files);
  const tooLarge = files.length > 50 || files.reduce((total, file) => total + file.size, 0) > 20 * 1024 * 1024;
  fileInput.setCustomValidity(tooLarge ? upload.dataset.invalid : "");
  error.textContent = tooLarge ? upload.dataset.invalid : "";
  error.hidden = !tooLarge;
  const names = files.map(file => {
    const item = document.createElement("li");
    item.textContent = file.name;
    return item;
  });
  selected.replaceChildren(...names);
  selected.hidden = !files.length;
}

fileInput.addEventListener("change", showFiles);
drop.addEventListener("dragover", event => {
  if (!event.dataTransfer.types.includes("Files")) return;
  event.preventDefault();
  drop.dataset.dragging = "";
});
drop.addEventListener("dragleave", event => {
  if (!drop.contains(event.relatedTarget)) delete drop.dataset.dragging;
});
drop.addEventListener("drop", event => {
  if (!event.dataTransfer.files.length) return;
  event.preventDefault();
  delete drop.dataset.dragging;
  const transfer = new DataTransfer();
  for (const file of event.dataTransfer.files) transfer.items.add(file);
  fileInput.files = transfer.files;
  showFiles();
});

const studio = document.querySelector("#studio-processing");
if (studio) {
  const run = studio.querySelector("[data-process-all]");
  const forms = Array.from(studio.querySelectorAll("[data-process-document]"));
  const progress = studio.querySelector("[data-process-progress]");
  const review = studio.querySelector("[data-review-results]");
  const workingDraft = studio.querySelector("[data-working-draft]");
  const pending = () => forms.filter(form => form.hasAttribute("data-pending"));

  async function processQueue(queue) {
    if (!queue.length) return true;
    run.disabled = true;
    review.hidden = true;
    const buttons = [...studio.querySelectorAll("form button")];
    for (const button of buttons) button.disabled = true;
    try {
      for (const [index, form] of queue.entries()) {
        progress.textContent = studio.dataset.progress.replace("{done}", index + 1).replace("{total}", queue.length);
        const response = await fetch(form.action, {
          method: "POST",
          headers: { Accept: "application/json" },
          body: new FormData(form),
          redirect: "error",
        });
        if (!response.ok) throw new Error("Request failed");
        const result = await response.json();
        const row = form.closest("[data-document-row]");
        row.querySelector("[data-document-result]").textContent = result.message;
        row.querySelector("[data-document-kind]").textContent = result.kind;
        const classification = row.querySelector("[data-classification]");
        if (classification) classification.hidden = result.status !== "unclassified";
        if (!["error", "quarantined"].includes(result.status)) delete form.dataset.pending;
      }
      progress.textContent = "";
      return true;
    } catch {
      progress.textContent = studio.dataset.failure;
      return false;
    } finally {
      const destination = new URL(review.href);
      destination.searchParams.set("processed", Date.now());
      review.href = destination.href;
      review.hidden = false;
      run.hidden = !pending().length;
      run.disabled = false;
      for (const button of buttons) button.disabled = false;
    }
  }

  run.hidden = !pending().length;
  run.addEventListener("click", () => processQueue(pending()));
  const current = new URL(location.href);
  if (current.searchParams.has("batch")) {
    const ids = new Set(current.searchParams.get("batch").split(","));
    const openDraft = current.searchParams.get("draft_after_batch") === "true";
    current.searchParams.delete("batch");
    current.searchParams.delete("draft_after_batch");
    history.replaceState(null, "", current);
    processQueue(pending().filter(form => ids.has(form.dataset.processDocument))).then(complete => {
      if (complete && openDraft) location.assign(workingDraft.href);
    });
  }
}
