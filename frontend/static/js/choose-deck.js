import { setDeck } from "./api.js";
import { showFirstPage, updatePreview } from "./preview-page.js";

const drop = document.getElementById("deck-drop");
const input = document.getElementById("deck-input");

async function chooseDeck(file) {
  if (!file) {
    return;
  }

  // Keep a copy, since browsers refuse to send a file that has changed since it was chosen
  setDeck(new Blob([await file.arrayBuffer()], { type: "text/xml" }));
  document.getElementById("deck-name").textContent = file.name;
  document.getElementById("deck-details").textContent = "";

  showFirstPage();
  updatePreview();
}

input.addEventListener("change", () => {
  chooseDeck(input.files[0]);
  // So that choosing the same file again, e.g. after changing it, is noticed
  input.value = "";
});

// Dropping a file anywhere else would make the browser leave the page to open it
for (const type of ["dragover", "drop"]) {
  window.addEventListener(type, (event) => event.preventDefault());
}

drop.addEventListener("dragover", () => drop.classList.add("dragging"));
drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
drop.addEventListener("drop", (event) => {
  drop.classList.remove("dragging");
  chooseDeck(event.dataTransfer.files[0]);
});
