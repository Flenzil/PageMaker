import { request, sendForm, showError } from "./api.js";

const POLL_MILLISECONDS = 400;

const submitButton = document.getElementById("submit-button");
const progressBar = document.getElementById("progress-bar");
const progressFill = document.getElementById("progress-fill");
const progressText = document.getElementById("progress-text");
const downloadLink = document.getElementById("download-link");

const STAGES = {
  waiting: () => "Waiting to start",
  images: ({ done, total }) => `Getting images ${done}/${total}`,
  pages: ({ done, total }) => `Making pages ${done}/${total}`,
  zipping: () => "Zipping",
};

function showProgress(job) {
  const percentage = job.stage === "zipping" ? 100 : job.total ? (100 * job.done) / job.total : 0;
  progressFill.style.width = `${percentage}%`;
  progressBar.setAttribute("aria-valuenow", Math.round(percentage));
  progressText.textContent = STAGES[job.stage](job);
}

function sleep(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function setBusy(busy) {
  submitButton.hidden = busy;
  progressBar.hidden = !busy;
}

async function makePages() {
  showError(null);
  downloadLink.hidden = true;
  showProgress({ stage: "waiting" });
  setBusy(true);

  try {
    let job = await sendForm("/jobs");

    while (job.stage !== "done") {
      if (job.stage === "failed") {
        throw new Error(job.error);
      }
      showProgress(job);
      await sleep(POLL_MILLISECONDS);
      job = await request(`/jobs/${job.id}`);
    }

    downloadLink.href = `/jobs/${job.id}/pages`;
    downloadLink.hidden = false;
    downloadLink.click();
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
  }
}

document.getElementById("input-form").addEventListener("submit", (event) => {
  event.preventDefault();
  // Can also be submitted with the enter key
  if (progressBar.hidden && !submitButton.disabled) {
    makePages();
  }
});
