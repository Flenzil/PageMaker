import { copiesLeftOf, findCustomImage, getCardSides, pairNewImage, replaceWithNewImage, showImage } from "./custom-images.js";
import { getCardSlots, isOnlyCard, rememberImage, setCardCopies } from "./deck.js";

const GAP = 10; // px

const dialog = document.getElementById("card-editor");
const title = document.getElementById("card-editor-title");
const copies = document.getElementById("card-editor-copies");
const steps = dialog.querySelectorAll(".stepper button");
const replaceButton = document.getElementById("card-editor-replace");
const addBackButton = document.getElementById("card-editor-add-back");
const removeButton = document.getElementById("card-editor-remove");
const note = document.getElementById("card-editor-note");
const imageInput = document.getElementById("card-editor-image");
const preview = document.getElementById("preview");

// The card that was clicked on
let slot = null;
let isBack = false;
// Changing the number of copies a few times is undone in one go
let key = null;
let useImage = null;

function getSides() {
  const sides = getCardSides(slot);
  return { front: sides.find(({ side }) => side === "front"), back: sides.find(({ side }) => side === "back") };
}

function markCards() {
  const slots = dialog.open ? (getCardSlots(slot) ?? []) : [];
  for (const card of preview.children) {
    card.classList.toggle("editing", slots.includes(card.dataset.slot));
  }
}

function draw() {
  const { front, back } = getSides();
  const count = getCardSlots(slot).length;
  const left = copiesLeftOf(front);
  const isOnly = isOnlyCard(slot);

  title.textContent = isBack ? (back?.name ?? `Back of ${front.name}`) : front.name;
  if (copies.valueAsNumber !== count) {
    copies.value = count;
  }
  for (const button of steps) {
    const next = count + Number(button.dataset.step);
    button.disabled = next < 1 || next > Number(copies.max);
  }

  const replacesCard = !isBack && !back;
  replaceButton.textContent = back || isBack ? "Replace this side" : "Replace image";
  replaceButton.disabled = left === 0 || (replacesCard && isOnly && left === count);
  addBackButton.hidden = !replacesCard;
  addBackButton.disabled = left === 0;
  removeButton.disabled = isOnly;

  const notes = [];
  if (left === 0) {
    notes.push("Paired with your own image. Change that in the list of images.");
  } else if (left < count) {
    notes.push(`${count - left} of ${count} are paired with your own images, and won't be replaced.`);
  }
  if (isOnly) {
    notes.push("The only card in the deck can't be removed.");
  }
  note.textContent = notes.join(" ");
  note.hidden = notes.length === 0;
}

// Next to the card, on the side with the most space
function placeNextTo(card) {
  const target = card.getBoundingClientRect();
  const { width, height } = dialog.getBoundingClientRect();
  const { clientWidth, clientHeight } = document.documentElement;
  let left = target.left > clientWidth - target.right ? target.left - width - GAP : target.right + GAP;
  let { top } = target;

  if (left < GAP || left + width > clientWidth - GAP) {
    // Too narrow, so below or above it
    left = target.left;
    top = target.bottom + GAP + height > clientHeight ? target.top - height - GAP : target.bottom + GAP;
  }
  dialog.style.left = `${Math.max(GAP, Math.min(left, clientWidth - width - GAP))}px`;
  dialog.style.top = `${Math.max(GAP, Math.min(top, clientHeight - height - GAP))}px`;
}

preview.addEventListener("click", ({ target }) => {
  const card = target.closest("button.preview-card");
  if (!card) {
    return;
  }

  const image = findCustomImage(card.dataset.id);
  if (image) {
    showImage(image);
    return;
  }

  slot = card.dataset.slot;
  isBack = card.dataset.side === "back";
  key = Symbol("copies");
  // Not there if the deck has been changed since, and can't be read
  if (getCardSlots(slot) && getCardSides(slot).length > 0) {
    draw();
    dialog.showModal();
    placeNextTo(card);
    markCards();
  }
});

function setCopies(count) {
  setCardCopies(slot, count, { key });
  draw();
}

for (const button of steps) {
  button.addEventListener("click", () => setCopies(getCardSlots(slot).length + Number(button.dataset.step)));
}
copies.addEventListener("input", () => {
  // Keep the last number that was valid while typing
  if (copies.value !== "" && copies.checkValidity()) {
    setCopies(copies.valueAsNumber);
  }
});
copies.addEventListener("change", () => {
  copies.value = getCardSlots(slot).length;
});

removeButton.addEventListener("click", () => {
  dialog.close();
  setCardCopies(slot, 0);
});

function chooseImage(use) {
  useImage = use;
  imageInput.click();
}

replaceButton.addEventListener("click", () => {
  const { front, back } = getSides();
  // The image is on the other side of what is kept
  const kept = isBack ? front : back;
  if (kept) {
    chooseImage((file) => pairNewImage(file, kept.key, rememberImage));
    return;
  }

  const replaced = slot;
  chooseImage((file) =>
    replaceWithNewImage(file, copiesLeftOf(front), (image) => {
      setCardCopies(replaced, getCardSlots(replaced).length - image.copies, { image });
    }),
  );
});

addBackButton.addEventListener("click", () => {
  const { front } = getSides();
  chooseImage((file) => pairNewImage(file, front.key, rememberImage));
});

imageInput.addEventListener("change", () => {
  const [file] = imageInput.files;
  dialog.close();
  if (file) {
    useImage(file);
  }
  // So that the same image can be chosen again
  imageInput.value = "";
});

// Clicking next to it, which counts as clicking on the dialog itself
dialog.addEventListener("pointerdown", (event) => {
  const { left, right, top, bottom } = dialog.getBoundingClientRect();
  const isInside = event.clientX >= left && event.clientX <= right && event.clientY >= top && event.clientY <= bottom;
  if (event.target === dialog && !isInside) {
    dialog.close();
  }
});
dialog.addEventListener("close", markCards);
document.addEventListener("preview-updated", () => {
  markCards();
  if (dialog.open) {
    draw();
  }
});
