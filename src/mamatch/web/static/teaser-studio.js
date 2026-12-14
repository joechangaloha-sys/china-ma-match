const studio = document.querySelector("#studio-processing");
const run = studio.querySelector("[data-process-all]");
const forms = Array.from(studio.querySelectorAll("[data-process-document]"));
const progress = studio.querySelector("[data-process-progress]");
const review = studio.querySelector("[data-review-results]");

if (forms.length) run.hidden = false;
run.addEventListener("click", async () => {
  run.disabled = true;
  review.hidden = true;
  for (const form of forms) form.querySelector("button").disabled = true;
  let index = 0;
  try {
    for (const form of forms) {
      progress.textContent = `${index + 1} / ${forms.length}`;
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: new FormData(form),
        redirect: "error",
      });
      if (!response.ok) throw new Error("Request failed");
      const result = await response.json();
      form.closest("li").querySelector("[data-document-result]").textContent = result.message;
      index++;
      progress.textContent = `${index} / ${forms.length}`;
    }
  } catch {
    progress.textContent = studio.dataset.failure;
  } finally {
    const destination = new URL(review.href);
    destination.searchParams.set("processed", Date.now());
    review.href = destination.href;
    review.hidden = false;
    run.disabled = false;
    for (const form of forms) form.querySelector("button").disabled = false;
  }
});
