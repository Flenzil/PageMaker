import { sendForm, setDeck, showError } from "./api.js";
import { addImages, setDeckSides } from "./custom-images.js";
import { showFirstPage, updatePreview } from "./preview-page.js";

const input = document.getElementById("deck-input");

let latestDeck = 0;

async function chooseDeck(file) {
  const number = ++latestDeck;
  // Keep a copy, since browsers refuse to send a file that has changed since it was chosen
  setDeck(new Blob([await file.arrayBuffer()], { type: "text/xml" }));
  document.getElementById("deck-name").textContent = file.name;
  document.getElementById("deck-details").textContent = "";
  document.getElementById("deck-summary").hidden = true;
  document.getElementById("deck-drop").classList.add("chosen");

  // Before the preview, as images can be paired with cards that aren't in this deck. If it can't be read
  // then the preview shows why.
  const { sides } = await sendForm("/deck-sides").catch(() => ({ sides: [] }));
  if (number !== latestDeck) {
    return;
  }
  setDeckSides(sides);

  showFirstPage();
  await updatePreview();
}

// The deck and images can be dropped anywhere on the page, also at the same time
async function addFiles(files) {
  const decks = files.filter(({ name }) => name.toLowerCase().endsWith(".xml"));
  const images = files.filter(({ type }) => type.startsWith("image/"));

  if (decks.length > 0) {
    await chooseDeck(decks[0]);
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
    chooseDeck(input.files[0]);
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
