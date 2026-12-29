import { showError } from "./api.js";
import {
  createImage,
  findBehind,
  findCustomImage,
  findImageInSlot,
  getImages,
  getKeptSide,
  getPictureKey,
  makeNewCard,
  makeOneSidedCard,
  putBehind,
  putOn,
  removeImage,
  showImage,
  takeOff,
} from "./custom-images.js";
import {
  addCards,
  addCopies,
  countCards,
  edit,
  getCard,
  getName,
  getOneSidedSlots,
  getPictures,
  getQuery,
  knowPicture,
  removeCopies,
  setPicture,
} from "./deck.js";
import { createTile, getThumbnail, MPCFillSearch } from "./picture-tiles.js";
import { addSuggestions } from "./suggestions.js";

const GAP = 10; // px

const dialog = document.getElementById("card-editor");
const main = document.getElementById("card-editor-main");
const title = document.getElementById("card-editor-title");
const pairedText = document.getElementById("card-editor-paired");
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
const pickerMpcfill = document.getElementById("card-picker-mpcfill");
const pickerSubmit = document.getElementById("card-picker-submit");
const pickerStatus = document.getElementById("card-picker-status");
const pickerSearch = document.getElementById("card-picker-search");
const pickerList = document.getElementById("card-picker-list");
const uploadTile = document.getElementById("card-picker-upload");
const imageInput = document.getElementById("card-editor-image");
const preview = document.getElementById("preview");

// The copy that was clicked on, and which side of it
let slot = null;
// The image on its front, if the card isn't in the deck but only has the user's own images
let ownFront = null;
let clickedSide = "front";
let clickedArea = null;
// Changing the number of copies a few times is undone in one go
let key = null;
// Which side to choose a picture for
let pickingSide = "front";

// The card that was clicked on, and all copies that are the same on both sides:
// count:    how many there are
// front:    name of its picture
// back:     the same, or null
// deckCard: if it is in the deck, see getDeckCard
// ownBack:  if it isn't, the image on its back, if any
function getClicked() {
  if (ownFront) {
    if (!getImages().includes(ownFront)) {
      return null;
    }
    const ownBack = findBehind(ownFront);
    return { count: ownFront.copies, front: ownFront.label, back: ownBack?.label ?? null, ownBack };
  }

  const deckCard = getDeckCard();
  if (!deckCard) {
    return null;
  }
  const { slots, image, custom } = deckCard;
  const describe = (side) => {
    if (custom === side) {
      return image.label;
    }
    return deckCard[side] === null ? null : getName(deckCard[side]);
  };
  return { count: slots.length, front: describe("front"), back: describe("back"), deckCard };
}

// slots:  of all copies, with the one that was clicked on first
// front:  id of its picture in the deck, which can be hidden by image
// back:   the same, or null
// image:  the user's own image on one of its sides, if any
// custom: which side that is
function getDeckCard() {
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

function getChosenCount({ count }) {
  return scopeAll.checked ? count : 1;
}

function markCards() {
  const clicked = dialog.open ? getClicked() : null;
  const isMarked = (other) => {
    if (!clicked || !scopeAll.checked) {
      return clicked !== null && other === slot;
    }
    // These have the slots custom:number:copy
    return ownFront
      ? other.startsWith(`custom:${getImages().indexOf(ownFront)}:`)
      : clicked.deckCard.slots.includes(other);
  };
  for (const card of preview.children) {
    card.classList.toggle("editing", card.dataset.slot !== undefined && isMarked(card.dataset.slot));
  }
}

function draw() {
  const card = getClicked();
  if (!card) {
    dialog.close();
    return;
  }

  const { count, deckCard } = card;
  const hasBack = card.back !== null;
  title.textContent = card[clickedSide] ?? `Back of ${card.front}`;
  pairedText.hidden = !hasBack;
  pairedText.textContent = `Paired with ${clickedSide === "front" ? card.back : card.front}`;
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
  removeBackButton.hidden = !hasBack || deckCard?.custom === "front";
  removeButton.disabled = Boolean(deckCard) && getChosenCount(card) === countCards();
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

  const [kind, number] = slot.split(":");
  ownFront = kind === "custom" ? getImages()[Number(number)] : null;

  // The edges can be changed there
  const image = findCustomImage(clicked.dataset.id);
  if (image) {
    showImage(image);
  }
  if (getClicked()) {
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
  if (ownFront) {
    edit(() => {
      ownFront.copies = count;
    }, key);
  } else {
    changeCopies(getDeckCard(), count, key);
  }
  draw();
}

// In the list of images
document.addEventListener("paired-copies-changed", ({ detail: { image, copies: count } }) => {
  changeCopies({ slots: image.slots, image }, count, image);
});

for (const button of steps) {
  button.addEventListener("click", () => setCopies(getClicked().count + Number(button.dataset.step)));
}
copies.addEventListener("input", () => {
  // Keep the last number that was valid while typing
  if (copies.value !== "" && copies.checkValidity()) {
    setCopies(copies.valueAsNumber);
  }
});
copies.addEventListener("change", () => {
  copies.value = getClicked().count;
});
scope.addEventListener("change", () => {
  draw();
  markCards();
});

// When an image is taken off of a card that only has a picture on its back, that becomes the front
document.addEventListener("fronts-uncovered", ({ detail: { slots } }) => {
  const changed = slots.filter((other) => {
    const card = getCard(other);
    return card && card.front === card.back && !findImageInSlot(other);
  });
  if (changed.length > 0) {
    edit(() => setPicture(changed, "back", null));
  }
});

// Images to use for only some of the copies that have image now. The others keep it.
async function separate(image, isPartial) {
  return image && isPartial ? createImage(image.file, image.trim) : (image ?? null);
}

// Change the chosen copies of a card that only has the user's own images. change is called with both of
// them, which are only on those copies, and their number. Those that aren't used after it are removed.
async function changeOwnCard(change, prepare = () => null) {
  const card = getClicked();
  const [front, back, count] = [ownFront, card.ownBack, getChosenCount(card)];
  const isPartial = count < card.count;
  dialog.close();

  try {
    const [newFront, newBack] = [await separate(front, isPartial), await separate(back, isPartial)];
    const prepared = await prepare(count);
    // The images can be changed while they are being sent
    if (!getImages().includes(front) || front.copies !== card.count || findBehind(front) !== back) {
      return;
    }
    edit(() => {
      if (isPartial) {
        front.copies -= count;
      } else {
        removeImage(front);
        removeImage(back);
      }
      change({ front: newFront, back: newBack, count, prepared });
    });
  } catch (error) {
    showError(error.message);
  }
}

removeButton.addEventListener("click", () => {
  if (ownFront) {
    changeOwnCard(() => {});
    return;
  }
  const card = getDeckCard();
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
  if (ownFront) {
    changeOwnCard(({ front, back, count }) => {
      makeOneSidedCard(front, count);
      makeOneSidedCard(back, count);
    });
    return;
  }

  const card = getDeckCard();
  const slots = getChosenSlots(card);
  const { image } = card;
  dialog.close();

  let ownCard = null;
  try {
    ownCard = await separate(image, slots.length < image?.slots.length);
  } catch (error) {
    showError(error.message);
    return;
  }
  // The deck can be changed while the image is being sent
  if (!slots.every((other) => getCard(other) && findImageInSlot(other) === image)) {
    return;
  }

  edit(() => {
    if (image) {
      takeOff(image, slots);
      makeOneSidedCard(ownCard, slots.length);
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
  if (ownFront) {
    changeOwnCard(({ front, count }) => makeOneSidedCard(front, count));
    return;
  }
  const card = getDeckCard();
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
  return image.pairedWith === null && !findBehind(image);
}

// The image to use for a picture, or null if it is in the deck. What is left of an image that is moved and
// has more copies stays a card.
async function getNewImage({ file, trim, ownImage, isMoved }, count) {
  if (!file) {
    return null;
  }
  return isMoved && ownImage.copies <= count ? ownImage : createImage(file, trim);
}

// The same as putPicture, for a card that only has the user's own images
function putPictureOnOwnCard(side, picture) {
  const { id, ownImage, isMoved } = picture;

  return changeOwnCard(
    ({ front, back, count, prepared: newImage }) => {
      if (isMoved && ownImage && newImage !== ownImage) {
        ownImage.copies -= count;
      }

      if (newImage) {
        const [newFront, newBack] = side === "front" ? [newImage, back] : [front, newImage];
        makeNewCard(newFront, count);
        if (newBack) {
          putBehind(newBack, newFront);
        }
        return;
      }

      // Cards with a picture of the deck are in the deck
      const moved = isMoved ? getMovableSlots(id, []).slice(0, count) : [];
      const slots = addCards(id, count);
      if (side === "back") {
        // Every card in the deck needs a front, which is hidden by the image
        setPicture(slots, "back", id);
        putOn(front, slots, "back");
      } else if (back) {
        putOn(back, slots, "front");
      }
      removeCopies(moved);
    },
    (count) => getNewImage(picture, count),
  );
}

// Put a picture on one side of the chosen copies: { id } of one in the deck, or { file, trim } of an image.
// With isMoved it is taken from the card that has it now, which is ownImage for an image.
async function putPicture(side, picture) {
  if (ownFront) {
    await putPictureOnOwnCard(side, picture);
    return;
  }

  const { id, ownImage, isMoved } = picture;
  const card = getDeckCard();
  const slots = getChosenSlots(card);
  const { image } = card;
  dialog.close();

  const isOnOtherSide = image !== undefined && card.custom !== side;
  let newImage = null;
  // Each image is on one kind of card, so it has to be split if only some of its copies change
  let otherImage = isOnOtherSide ? image : null;
  try {
    newImage = await getNewImage(picture, slots.length);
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

const mpcfill = new MPCFillSearch(
  pickerList,
  pickerStatus,
  (card) => {
    knowPicture(card);
    putPicture(pickingSide, { id: card.id });
  },
  { first: [uploadTile] },
);

addSuggestions(pickerSearch, () => drawPicker(), () => pickerMpcfill.checked);

// Show what can be chosen from, which depends on where to get it from
function drawPicker() {
  mpcfill.cancel();
  const isMpcfill = pickerMpcfill.checked;
  pickerSubmit.hidden = !isMpcfill;
  pickerStatus.hidden = !isMpcfill;
  if (isMpcfill) {
    mpcfill.search(pickerSearch.value);
  } else {
    drawTiles();
  }
}

// The name to search for on MPCFill, if the side already has a picture from there
function getPickedQuery() {
  const card = ownFront ? null : getDeckCard();
  if (!card || card.custom === pickingSide || card[pickingSide] === null) {
    return "";
  }
  return getQuery(card[pickingSide]);
}

function drawTiles() {
  const isMoved = pickerMove.checked;
  const slots = ownFront ? [] : getChosenSlots(getDeckCard());
  let ownImages = getImages();
  let pictures = getPictures();
  if (isMoved) {
    ownImages = ownImages.filter((image) => image !== ownFront && isMovable(image));
    pictures = pictures.filter((id) => getMovableSlots(id, slots).length > 0);
  } else {
    ownImages = [...new Map(ownImages.map((image) => [getPictureKey(image), image])).values()];
  }

  pickerList.replaceChildren(
    uploadTile,
    ...ownImages.map((image) => {
      const { label, url, file, trim } = image;
      return createTile(label, url, () => putPicture(pickingSide, { file, trim, ownImage: image, isMoved }));
    }),
    ...pictures.map((id) =>
      createTile(getName(id), getThumbnail(id, 200), () => putPicture(pickingSide, { id, isMoved })),
    ),
  );
  filterTiles();
}

function pick(side) {
  pickingSide = side;
  pickerTitle.textContent = side === "back" ? "Choose a back" : "Choose a front";
  // Usually to replace it with another image of the same card
  const query = getPickedQuery();
  pickerSearch.value = query;
  if (query !== "") {
    pickerMpcfill.checked = true;
  } else if (pickerMpcfill.checked) {
    pickerMove.checked = true;
  }
  drawPicker();
  showPicker(true);
  place();
  pickerSearch.select();
}

replaceButton.addEventListener("click", () => pick(clickedSide));
addBackButton.addEventListener("click", () => pick("back"));
document.getElementById("card-picker-cancel").addEventListener("click", () => {
  showPicker(false);
  place();
});

function filterTiles() {
  const text = pickerSearch.value.trim().toLowerCase();
  for (const tile of pickerList.querySelectorAll("[data-tooltip]")) {
    tile.hidden = !tile.dataset.tooltip.toLowerCase().includes(text);
  }
}

pickerSearch.addEventListener("input", () => {
  // Only once it is submitted for MPCFill, to not send a request for every letter
  if (!pickerMpcfill.checked) {
    filterTiles();
  }
});
pickerSubmit.addEventListener("click", drawPicker);
pickerUse.addEventListener("change", () => {
  // Those in the deck aren't searched by the same name
  pickerSearch.value = pickerMpcfill.checked ? getPickedQuery() : "";
  drawPicker();
});
pickerSearch.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    if (pickerMpcfill.checked) {
      drawPicker();
    }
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
dialog.addEventListener("close", () => {
  mpcfill.cancel();
  markCards();
});
document.addEventListener("preview-updated", () => {
  markCards();
  if (dialog.open) {
    draw();
  }
});
