import { request, sendForm, showError } from "./api.js";

const POLL_MILLISECONDS = 400;

const submitButton = document.getElementById("submit-button");
const progress = document.getElementById("progress");
const progressBar = document.getElementById("progress-bar");
const progressFill = document.getElementById("progress-fill");
const progressText = document.getElementById("progress-text");
const downloadLink = document.getElementById("download-link");

const STAGES = {
  waiting: () => "Waiting for other pages to finish",
  images: ({ done, total }) => `Getting images ${done}/${total}`,
  pages: ({ done, total }) => `Making pages ${done}/${total}`,
  zipping: () => "Zipping",
  done: () => "Done!",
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

async function makePages() {
  showError(null);
  downloadLink.hidden = true;
  submitButton.classList.add("busy");
  submitButton.textContent = "Making pages...";

  try {
    let job = await sendForm("/jobs");
    progress.hidden = false;

    while (job.stage !== "done") {
      if (job.stage === "failed") {
        throw new Error(job.error);
      }
      showProgress(job);
      await sleep(POLL_MILLISECONDS);
      job = await request(`/jobs/${job.id}`);
    }

    showProgress(job);
    downloadLink.href = `/jobs/${job.id}/pages`;
    downloadLink.hidden = false;
    downloadLink.click();
  } catch (error) {
    progress.hidden = true;
    showError(error.message);
  } finally {
    submitButton.classList.remove("busy");
    submitButton.textContent = "Make pages";
  }
}

document.getElementById("input-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!submitButton.classList.contains("busy")) {
    makePages();
  }
});
