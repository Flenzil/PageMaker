import { showError } from "./api.js";
import {
  createImage,
  findCustomImage,
  findImageInSlot,
  getImages,
  getKeptSide,
  makeNewCard,
  putBehind,
  putOn,
  showImage,
  takeOff,
} from "./custom-images.js";
import {
  addCopies,
  countCards,
  edit,
  getCard,
  getName,
  getOneSidedSlots,
  getPictures,
  removeCopies,
  setPicture,
} from "./deck.js";

const GAP = 10; // px

const dialog = document.getElementById("card-editor");
const main = document.getElementById("card-editor-main");
const title = document.getElementById("card-editor-title");
const copies = document.getElementById("card-editor-copies");
const steps = dialog.querySelectorAll(".stepper button");
const scope = document.getElementById("card-editor-scope");
const scopeAll = document.getElementById("card-editor-all");
const replaceButton = document.getElementById("card-editor-replace");
const addBackButton = document.getElementById("card-editor-add-back");
const unpairButton = document.getElementById("card-editor-unpair");
const removeBackButton = document.getElementById("card-editor-remove-back");
const removeButton = document.getElementById("card-editor-remove");
const picker = document.getElementById("card-picker");
const pickerTitle = document.getElementById("card-picker-title");
const pickerUse = document.getElementById("card-picker-use");
const pickerMove = document.getElementById("card-picker-move");
const pickerSearch = document.getElementById("card-picker-search");
const pickerList = document.getElementById("card-picker-list");
const uploadTile = document.getElementById("card-picker-upload");
const imageInput = document.getElementById("card-editor-image");
const preview = document.getElementById("preview");

// The copy that was clicked on, and which side of it
let slot = null;
let clickedSide = "front";
let clickedArea = null;
// Changing the number of copies a few times is undone in one go
let key = null;
// Which side to choose a picture for
let pickingSide = "front";

// The card that was clicked on, and all copies that are the same on both sides:
// slots:  of those copies, with the one that was clicked on first
// front:  id of its picture in the deck, which can be hidden by image
// back:   the same, or null
// image:  the user's own image on one of its sides, if any
// custom: which side that is
function getClicked() {
  const card = getCard(slot);
  if (!card) {
    return null;
  }
  const image = findImageInSlot(slot);
  const same = image ? image.slots : card.slots.filter((other) => !findImageInSlot(other));
  return {
    ...card,
    slots: [slot, ...same.filter((other) => other !== slot)],
    image,
    custom: image ? (getKeptSide(image) === "front" ? "back" : "front") : null,
  };
}

// What to change, as chosen by the user
function getChosenSlots({ slots }) {
  return scopeAll.checked ? slots : [slot];
}

function markCards() {
  const clicked = dialog.open ? getClicked() : null;
  const slots = clicked ? getChosenSlots(clicked) : [];
  for (const card of preview.children) {
    card.classList.toggle("editing", slots.includes(card.dataset.slot));
  }
}

function describe(card, side) {
  if (card.custom === side) {
    return card.image.label;
  }
  return card[side] === null ? `Back of ${describe(card, "front")}` : getName(card[side]);
}

function draw() {
  const card = getClicked();
  if (!card) {
    dialog.close();
    return;
  }

  const count = card.slots.length;
  const hasBack = card.back !== null || card.custom === "back";
  title.textContent = describe(card, clickedSide);
  if (copies.valueAsNumber !== count) {
    copies.value = count;
  }
  for (const button of steps) {
    const next = count + Number(button.dataset.step);
    button.disabled = next < 1 || next > Number(copies.max);
  }

  scope.hidden = count === 1;
  document.getElementById("card-editor-all-text").textContent = `All ${count}`;

  replaceButton.textContent = hasBack || clickedSide === "back" ? "Replace this side" : "Replace image";
  addBackButton.hidden = hasBack || clickedSide === "back";
  unpairButton.hidden = !hasBack;
  // The user's own image would be left without a card
  removeBackButton.textContent = clickedSide === "back" ? "Remove this back" : "Remove its back";
  removeBackButton.hidden = !hasBack || card.custom === "front";
  removeButton.disabled = getChosenSlots(card).length === countCards();
  document.getElementById("card-editor-note").hidden = !removeButton.disabled;
}

// Next to the card, on the side with the most space
function place() {
  const target = clickedArea;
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

function showPicker(isPicking) {
  main.hidden = isPicking;
  picker.hidden = !isPicking;
}

preview.addEventListener("click", ({ target }) => {
  const clicked = target.closest("button.preview-card");
  if (!clicked) {
    return;
  }

  slot = clicked.dataset.slot;
  clickedSide = clicked.dataset.side;
  clickedArea = clicked.getBoundingClientRect();
  key = Symbol("copies");

  const image = findCustomImage(clicked.dataset.id);
  const card = getClicked();
  if (image) {
    // Everything about cards that aren't in the deck is in the list of images
    showImage(card?.image ?? image, !card);
  }
  if (card) {
    scopeAll.checked = true;
    showPicker(false);
    draw();
    dialog.showModal();
    place();
    markCards();
  }
});

// Change how many there are of a card that is now in slots. Changes with the same key are undone together.
function changeCopies({ slots, image }, count, changeKey) {
  if (count === slots.length) {
    return;
  }

  edit(() => {
    if (count > slots.length) {
      const added = addCopies(slots[0], count - slots.length);
      if (image) {
        putOn(image, [...slots, ...added], getKeptSide(image));
      }
    } else {
      const removed = slots.slice(count);
      removeCopies(removed);
      if (image) {
        takeOff(image, removed);
      }
    }
  }, changeKey);
}

function setCopies(count) {
  changeCopies(getClicked(), count, key);
  draw();
}

// In the list of images
document.addEventListener("paired-copies-changed", ({ detail: { image, copies: count } }) => {
  changeCopies({ slots: image.slots, image }, count, image);
});

for (const button of steps) {
  button.addEventListener("click", () => setCopies(getClicked().slots.length + Number(button.dataset.step)));
}
copies.addEventListener("input", () => {
  // Keep the last number that was valid while typing
  if (copies.value !== "" && copies.checkValidity()) {
    setCopies(copies.valueAsNumber);
  }
});
copies.addEventListener("change", () => {
  copies.value = getClicked().slots.length;
});
scope.addEventListener("change", () => {
  draw();
  markCards();
});

removeButton.addEventListener("click", () => {
  const card = getClicked();
  const slots = getChosenSlots(card);
  dialog.close();
  edit(() => {
    removeCopies(slots);
    if (card.image) {
      takeOff(card.image, slots);
    }
  });
});

// Make both sides of the chosen copies the front of their own card
unpairButton.addEventListener("click", async () => {
  const card = getClicked();
  const slots = getChosenSlots(card);
  const { image } = card;
  dialog.close();

  let ownCard = image;
  if (image && slots.length < image.slots.length) {
    // The other copies keep the image
    try {
      ownCard = await createImage(image.file, image.trim);
    } catch (error) {
      showError(error.message);
      return;
    }
    // The deck can be changed while the image is being sent
    if (!slots.every((other) => getCard(other) && findImageInSlot(other) === image)) {
      return;
    }
  }

  edit(() => {
    if (image) {
      if (ownCard !== image) {
        takeOff(image, slots);
      }
      makeNewCard(ownCard, slots.length);
      if (card.custom === "front") {
        setPicture(slots, "front", card.back);
      }
    } else {
      const added = addCopies(slot, slots.length);
      setPicture(added, "front", card.back);
      setPicture(added, "back", null);
    }
    setPicture(slots, "back", null);
  });
});

removeBackButton.addEventListener("click", () => {
  const card = getClicked();
  const slots = getChosenSlots(card);
  dialog.close();
  edit(() => {
    // Also what was hidden by an image
    setPicture(slots, "back", null);
    if (card.image) {
      takeOff(card.image, slots);
    }
  });
});

// Copies of a card in the deck that can be moved onto the chosen ones, as they have nothing on their back
function getMovableSlots(id, slots) {
  return getOneSidedSlots(id).filter((other) => !slots.includes(other) && !findImageInSlot(other));
}

// The same for the user's own images
function isMovable(image) {
  return image.pairedWith === null && !getImages().some(({ pairedWith }) => pairedWith === image.name);
}

// Put a picture on one side of the chosen copies: { id } of one in the deck, or { file, trim } of an image.
// With isMoved it is taken from the card that has it now, which is ownImage for an image.
async function putPicture(side, { id, file, trim, ownImage, isMoved = false }) {
  const card = getClicked();
  const slots = getChosenSlots(card);
  const { image } = card;
  dialog.close();

  const isOnOtherSide = image !== undefined && card.custom !== side;
  let newImage = null;
  // Each image is on one kind of card, so it has to be split if only some of its copies change
  let otherImage = isOnOtherSide ? image : null;
  try {
    // What is left of an image with more copies stays a card
    const isWholeImage = isMoved && ownImage?.copies <= slots.length;
    if (file) {
      newImage = isWholeImage ? ownImage : await createImage(file, trim);
    }
    if (isOnOtherSide && slots.length < image.slots.length) {
      otherImage = await createImage(image.file, image.trim);
    }
  } catch (error) {
    showError(error.message);
    return;
  }

  // The deck can be changed while the image is being sent
  if (!slots.every((other) => getCard(other) && findImageInSlot(other) === image)) {
    return;
  }

  if (isMoved && ownImage && !(getImages().includes(ownImage) && isMovable(ownImage))) {
    return;
  }

  const keeps = side === "front" ? "back" : "front";
  const leavesDeck = newImage !== null && (otherImage !== null || (side === "front" && card.back === null));
  if (leavesDeck && slots.length === countCards()) {
    showError("At least one card of the deck has to stay. Add your image as a new card instead.");
    return;
  }

  edit(() => {
    if (image && otherImage !== image) {
      takeOff(image, slots);
    }
    if (otherImage && otherImage !== image) {
      putOn(otherImage, slots, side);
    }

    if (isMoved && ownImage && newImage !== ownImage) {
      ownImage.copies -= slots.length;
    }

    if (newImage === null) {
      const moved = isMoved ? getMovableSlots(id, slots).slice(0, slots.length) : [];
      setPicture(slots, side, id);
      removeCopies(moved);
    } else if (!leavesDeck) {
      putOn(newImage, slots, keeps);
    } else {
      // Nothing of the card in the deck is left
      removeCopies(slots);
      const [front, back] = side === "front" ? [newImage, otherImage] : [otherImage, newImage];
      makeNewCard(front, slots.length);
      if (back) {
        putBehind(back, front);
      }
    }
  });
}

function createTile(name, url, picture) {
  const tile = document.createElement("button");
  tile.type = "button";
  tile.className = "card-picker-tile";
  tile.dataset.tooltip = name;
  tile.setAttribute("aria-label", name);

  const label = document.createElement("span");
  label.textContent = name;
  const img = document.createElement("img");
  img.alt = "";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  img.src = url;
  img.addEventListener("error", () => img.remove());

  tile.append(label, img);
  tile.addEventListener("click", () => putPicture(pickingSide, picture));
  return tile;
}

function drawTiles() {
  const isMoved = pickerMove.checked;
  const slots = getChosenSlots(getClicked());
  let ownImages = getImages();
  let pictures = getPictures();
  if (isMoved) {
    ownImages = ownImages.filter(isMovable);
    pictures = pictures.filter((id) => getMovableSlots(id, slots).length > 0);
  } else {
    // Images that share a file are the same picture
    ownImages = [...new Map(ownImages.map((image) => [image.file, image])).values()];
  }

  pickerList.replaceChildren(
    uploadTile,
    ...ownImages.map((image) => {
      const { label, url, file, trim } = image;
      return createTile(label, url, { file, trim, ownImage: image, isMoved });
    }),
    ...pictures.map((id) =>
      createTile(getName(id), `https://lh3.googleusercontent.com/d/${encodeURIComponent(id)}=w200`, { id, isMoved }),
    ),
  );
  search();
}

function pick(side) {
  pickingSide = side;
  pickerTitle.textContent = side === "back" ? "Choose a back" : "Choose a front";
  pickerSearch.value = "";
  drawTiles();
  showPicker(true);
  place();
  pickerSearch.focus();
}

replaceButton.addEventListener("click", () => pick(clickedSide));
addBackButton.addEventListener("click", () => pick("back"));
document.getElementById("card-picker-cancel").addEventListener("click", () => {
  showPicker(false);
  place();
});

function search() {
  const text = pickerSearch.value.trim().toLowerCase();
  for (const tile of pickerList.querySelectorAll("[data-tooltip]")) {
    tile.hidden = !tile.dataset.tooltip.toLowerCase().includes(text);
  }
}

pickerSearch.addEventListener("input", search);
pickerUse.addEventListener("change", drawTiles);
pickerSearch.addEventListener("keydown", (event) => {
  // Would close the dialog
  if (event.key === "Enter") {
    event.preventDefault();
  }
});

uploadTile.addEventListener("click", () => imageInput.click());
imageInput.addEventListener("change", () => {
  const [file] = imageInput.files;
  if (file) {
    putPicture(pickingSide, { file });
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
