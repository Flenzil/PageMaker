import { request, sendForm, showError } from "./api.js";

const POLL_MILLISECONDS = 400;
const DONE_MILLISECONDS = 1500;

const submitButton = document.getElementById("submit-button");
const progressBar = document.getElementById("progress-bar");
const progressText = document.getElementById("progress-text");

const STAGES = {
  waiting: () => "Waiting to start",
  images: ({ done, total }) => `Getting images ${done}/${total}`,
  pages: ({ done, total }) => `Making pages ${done}/${total}`,
  zipping: () => "Zipping",
  done: () => "Done, check your downloads",
};

function showProgress(job) {
  const percentage = ["zipping", "done"].includes(job.stage) ? 100 : job.total ? (100 * job.done) / job.total : 0;
  progressBar.style.setProperty("--progress", `${percentage}%`);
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

    const link = document.createElement("a");
    link.href = `/jobs/${job.id}/pages`;
    link.click();

    showProgress(job);
    await sleep(DONE_MILLISECONDS);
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
