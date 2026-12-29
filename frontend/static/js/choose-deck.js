import { showError } from "./api.js";
import { addImages } from "./custom-images.js";
import { openDeck } from "./deck.js";

const input = document.getElementById("deck-input");

// The deck and images can be dropped anywhere on the page, also at the same time
async function addFiles(files) {
  const decks = files.filter(({ name }) => name.toLowerCase().endsWith(".xml"));
  const images = files.filter(({ type }) => type.startsWith("image/"));

  if (decks.length > 0) {
    await openDeck(decks[0]);
  }
  if (images.length > 0) {
    await addImages(images);
  }
  if (decks.length + images.length === 0) {
    showError("Only an MPCFill xml or images can be added.");
  }
}

input.addEventListener("change", () => {
  if (input.files.length > 0) {
    openDeck(input.files[0]);
  }
  // So that choosing the same file again, e.g. after changing it, is noticed
  input.value = "";
});

function setDragging(dragging) {
  document.body.classList.toggle("dragging", dragging);
}

window.addEventListener("dragover", (event) => {
  event.preventDefault();
  setDragging(event.dataTransfer.types.includes("Files"));
});
window.addEventListener("dragleave", (event) => {
  // Also happens when moving between elements on the page
  if (event.relatedTarget === null) {
    setDragging(false);
  }
});
window.addEventListener("drop", (event) => {
  event.preventDefault();
  setDragging(false);
  if (event.dataTransfer.files.length > 0) {
    addFiles([...event.dataTransfer.files]);
  }
});
