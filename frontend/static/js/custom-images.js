import { adjustTrim } from "./adjust.js";
import { request, setCustomImages, showError } from "./api.js";
import { save } from "./storage.js";

const list = document.getElementById("custom-image-list");
const template = document.getElementById("custom-image-template");
const dropTitle = document.getElementById("image-drop-title");
const dropDetails = document.getElementById("image-drop-details");
const MAX_COPIES = Number(template.content.querySelector(".custom-image-copies input").max);

// file:       the image itself
// name:       what the server calls it
// label:      its original file name
// url:        to show it with
// pairedWith: key of the side that is on its other side, see getSides, or null if it is a new card
// copies:     as a new card
// pairCopies: how many copies of the card that it is paired with, or null for all of them
// trim:       how much to cut off around the card, in mm
// bitmap:     smaller version to draw the preview with
// row:        shows it in the list
let images = [];
let deckSides = [];
let adding = 0;
// Nothing is saved until what was saved before is back
let isRestoring = true;

// The custom image that belongs to the id of a card in the preview, if any
export function findCustomImage(id) {
  return images.find(({ name }) => id === `custom:${name}`);
}

// Everything that image could be paired with, of which it replaces the other side.
// key:      stays the same if the deck is changed
// card:     what both sides of a card have in common, as each copy can only be used for one of them
// replaces: name of the other side, or null if there is none
function getSides(image) {
  const customSides = images
    .filter((other) => other !== image && other.pairedWith === null)
    .map(({ name, label, copies }) => ({
      key: name,
      card: name,
      side: "front",
      id: name,
      name: label,
      copies,
      slots: null,
      replaces: null,
    }));
  return [...deckSides, ...customSides];
}

function getPairedSide(image) {
  return getSides(image).find(({ key }) => key === image.pairedWith);
}

// Other images that use copies of the same card
function getSharing(image, { card }) {
  return images.filter((other) => other !== image && getPairedSide(other)?.card === card);
}

function countCopies(sharing, { copies }) {
  return sharing.reduce((sum, { pairCopies }) => sum + (pairCopies ?? copies), 0);
}

// How many copies aren't paired with other images
function copiesLeft(image, side) {
  return side.copies - countCopies(getSharing(image, side), side);
}

function possibleSides(image) {
  return getSides(image).filter((side) => copiesLeft(image, side) > 0);
}

// The number of copies of image, and the most that it could have
function getCopies(image) {
  if (image.pairedWith === null) {
    return { copies: image.copies, max: MAX_COPIES };
  }
  const max = copiesLeft(image, getPairedSide(image));
  return { copies: image.pairCopies ?? max, max };
}

function setCopies(image, copies) {
  if (image.pairedWith === null) {
    image.copies = copies;
  } else {
    // All stays all when the card gets more copies, unless other images have some of them
    const isShared = getSharing(image, getPairedSide(image)).length > 0;
    image.pairCopies = copies === getCopies(image).max && !isShared ? null : copies;
  }
}

function pairWith(image, key) {
  image.pairedWith = key;
  image.pairCopies = null;
  if (key !== null) {
    setCopies(image, getCopies(image).max);
  }
}

// Returns whether anything had to change
function removeInvalidChoices() {
  let changed = false;
  // Such as when a different deck is chosen, or the other card is removed, paired itself or has less copies
  for (const image of images.filter(({ pairedWith }) => pairedWith !== null)) {
    const side = getPairedSide(image);
    let left = 0;
    if (side) {
      // Those before it have already been checked, and go first
      const isBefore = (other) => images.indexOf(other) < images.indexOf(image);
      left = side.copies - countCopies(getSharing(image, side).filter(isBefore), side);
    }

    if (left <= 0) {
      pairWith(image, null);
      changed = true;
    } else if (image.pairCopies > left) {
      image.pairCopies = left;
      changed = true;
    }
  }
  return changed;
}

function showTrim(edges, trim) {
  edges.querySelector(".adjusted")?.remove();

  if (![...edges.options].some(({ value }) => value === String(trim))) {
    const option = new Option(`Cut off ${trim} mm`, trim);
    option.className = "adjusted";
    edges.add(option, edges.querySelector("[value=adjust]"));
  }
  edges.value = trim;
}

async function chooseTrim(edges, image) {
  let trim = Number(edges.value);

  if (edges.value === "adjust") {
    try {
      trim = (await adjustTrim(image.url, image.trim)) ?? image.trim;
    } catch {
      showError(`Unable to show ${image.label}.`);
      trim = image.trim;
    }
  }

  const changed = trim !== image.trim;
  image.trim = trim;
  showTrim(edges, trim);
  if (changed) {
    notify();
  }
}

function createRow(image) {
  const row = template.content.cloneNode(true).firstElementChild;
  row.querySelector("img").src = image.url;

  const name = row.querySelector(".custom-image-name");
  name.textContent = image.label;
  name.dataset.tooltip = image.label;

  const copies = row.querySelector(".custom-image-copies input");
  for (const button of row.querySelectorAll(".stepper button")) {
    button.addEventListener("click", () => {
      setCopies(image, getCopies(image).copies + Number(button.dataset.step));
      update();
    });
  }
  copies.addEventListener("input", () => {
    // Keep the last number that was valid while typing
    if (copies.value !== "" && copies.checkValidity()) {
      setCopies(image, copies.valueAsNumber);
      update();
    }
  });
  copies.addEventListener("change", () => {
    copies.value = getCopies(image).copies;
  });

  const edges = row.querySelector(".custom-image-edges select");
  edges.setAttribute("aria-label", `Edges of ${image.label}`);
  showTrim(edges, image.trim);
  edges.addEventListener("change", () => chooseTrim(edges, image));

  const use = row.querySelector(".custom-image-use");
  use.setAttribute("aria-label", `Use ${image.label} as`);
  for (const radio of use.querySelectorAll("input")) {
    radio.name = `use-${image.name}`;
    radio.addEventListener("change", () => {
      const sides = possibleSides(image);
      const suggestion = sides.find(({ replaces }) => replaces === null) ?? sides[0];
      pairWith(image, radio.value === "pair" ? suggestion.key : null);
      update();
    });
  }

  const card = row.querySelector(".custom-image-card");
  card.setAttribute("aria-label", `Card to pair ${image.label} with`);
  card.addEventListener("change", () => {
    pairWith(image, card.value);
    update();
  });

  const removeButton = row.querySelector(".custom-image-remove");
  removeButton.setAttribute("aria-label", `Remove ${image.label}`);
  removeButton.addEventListener("click", () => {
    removeImage(image);
    update();
  });

  return row;
}

function describeSide({ side, id, name, copies, replaces }) {
  let description = copies > 1 ? `${name} ×${copies}` : name;
  if (replaces !== null) {
    description += ` (replaces its ${side === "front" ? "back" : "front"}`;
    // Such as a token that has different tokens on its back
    const isAmbiguous = deckSides.filter((other) => other.side === side && other.id === id).length > 1;
    description += isAmbiguous ? `, ${replaces})` : ")";
  }
  return description;
}

// Show everything that can be changed by other images as well
function updateRow(image) {
  const { row } = image;
  const isPaired = image.pairedWith !== null;
  const sides = possibleSides(image);

  const pairButton = row.querySelector("[value=pair]");
  pairButton.checked = isPaired;
  pairButton.disabled = sides.length === 0;
  row.querySelector("[value=new]").checked = !isPaired;

  const card = row.querySelector(".custom-image-card");
  card.replaceChildren(...sides.map((side) => new Option(describeSide(side), side.key)));
  card.value = image.pairedWith ?? "";
  card.hidden = !isPaired;
  // There isn't always enough space for all of it
  card.dataset.tooltip = card.selectedOptions[0]?.text ?? "";

  const { copies, max } = getCopies(image);
  const number = row.querySelector(".custom-image-copies input");
  number.max = max;
  if (number.valueAsNumber !== copies) {
    number.value = copies;
  }
  row.querySelector(".stepper .down").disabled = copies <= 1;
  row.querySelector(".stepper .up").disabled = copies >= max;
}

function draw() {
  const rows = images.map(({ row }) => row);
  // Only if needed, as it takes the focus away
  if (rows.length !== list.children.length || rows.some((row, i) => row !== list.children[i])) {
    list.replaceChildren(...rows);
  }
  images.forEach(updateRow);
  list.hidden = images.length === 0;
  document.getElementById("controls").classList.toggle("has-images", images.length > 0);

  if (adding > 0) {
    dropTitle.textContent = `Adding ${adding} image${adding === 1 ? "" : "s"}...`;
  } else {
    dropTitle.textContent = images.length > 0 ? "Add more images" : "Drop your own images here";
  }
  dropDetails.hidden = images.length > 0 || adding > 0;
}

// Send the images as they are now from the next request on
function saveImages() {
  setCustomImages(
    images.map((image) => {
      const { name, copies, pairCopies, trim } = image;
      const paired = getPairedSide(image);
      if (!paired) {
        return { file_name: name, copies, trim };
      }
      const { side, id, slots } = paired;
      return {
        file_name: name,
        [side === "front" ? "back_of" : "front_of"]: id,
        slots,
        copies: pairCopies,
        trim,
      };
    }),
  );

  if (!isRestoring) {
    save(
      "images",
      images.map(({ file, name, trim, copies, pairedWith, pairCopies }) => ({
        file,
        name,
        trim,
        copies,
        pairedWith,
        pairCopies,
      })),
    );
  }
}

function notify() {
  saveImages();
  document.dispatchEvent(new Event("custom-images-changed"));
}

function update() {
  removeInvalidChoices();
  draw();
  notify();
}

// Doesn't update the preview
export function setDeckSides(sides) {
  deckSides = sides.map((side) => ({
    ...side,
    key: JSON.stringify([side.side, side.id, side.replaces]),
    card: JSON.stringify(side.slots),
    copies: side.slots.length,
  }));
  removeInvalidChoices();
  draw();
  saveImages();
}

// Doesn't update anything, as the deck is changed as well
export function removeImage(image) {
  if (images.includes(image)) {
    images = images.filter((other) => other !== image);
    URL.revokeObjectURL(image.url);
  }
}

// How images are paired now, which changes to the deck can affect
export function getPairs() {
  return images.map((image) => ({ image, pairedWith: image.pairedWith, pairCopies: image.pairCopies }));
}

export function restorePairs(pairs) {
  for (const { image, pairedWith, pairCopies } of pairs) {
    Object.assign(image, { pairedWith, pairCopies });
  }
}

// The sides of the card in the deck that is in a slot
export function getCardSides(slot) {
  return deckSides.filter(({ slots }) => slots.includes(slot));
}

// How many copies of a card in the deck aren't paired with an image
export function copiesLeftOf(side) {
  return copiesLeft(null, side);
}

// Show where to change it
export function showImage({ row }) {
  row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  row.querySelector(".custom-image-copies input").focus({ preventScroll: true });
  row.classList.remove("found");
  // Restarts the animation
  void row.offsetWidth;
  row.classList.add("found");
}

// beforePairing is called with the image once it can be used
export function pairNewImage(file, key, beforePairing) {
  return addImages([file], (image) => {
    // Not there if the deck has been changed since
    if (possibleSides(image).some((side) => side.key === key)) {
      beforePairing(image);
      pairWith(image, key);
    }
  });
}

// removeReplaced is called with the image once it can be used
export function replaceWithNewImage(file, copies, removeReplaced) {
  return addImages([file], (image) => {
    image.copies = copies;
    removeReplaced(image);
  });
}

// prepare is called with each image, before it is shown, and finish once all of them have been added
export async function addImages(files, prepare = () => {}, finish = () => {}) {
  const errors = [];
  adding += files.length;
  draw();

  for (const file of files) {
    try {
      const data = new FormData();
      data.append("image", file);
      const { name, trim } = await request("/custom-images", { method: "POST", body: data });
      const bitmap = await createImageBitmap(file, { resizeHeight: 1000, resizeQuality: "high" });
      const url = URL.createObjectURL(file);
      const image = { file, name, label: file.name, url, bitmap, trim, pairedWith: null, copies: 1, pairCopies: null };
      image.row = createRow(image);
      images.push(image);
      prepare(image);
    } catch (error) {
      errors.push(error.message);
    }
    adding -= 1;
    draw();
  }

  finish();
  update();
  if (errors.length > 0) {
    // After the preview, which hides the previous error once it has updated
    document.addEventListener("preview-updated", () => showError(errors.join("\n")), { once: true });
  }
}

// Add the images that were saved before the page was refreshed
export async function restoreImages(saved = []) {
  const newNames = new Map();
  const restored = [];

  if (saved.length > 0) {
    await addImages(
      saved.map(({ file }) => file),
      (image) => {
        const before = saved.find(({ file }) => file === image.file);
        newNames.set(before.name, image.name);
        restored.push({ image, before });
        showTrim(image.row.querySelector(".custom-image-edges select"), before.trim);
        Object.assign(image, { trim: before.trim, copies: before.copies });
      },
      () => {
        for (const { image, before } of restored) {
          // The key of another image is its name, which the server chooses again
          const pairedWith = newNames.get(before.pairedWith) ?? before.pairedWith;
          Object.assign(image, { pairedWith, pairCopies: before.pairCopies });
        }
      },
    );
  }

  isRestoring = false;
}

document.getElementById("image-input").addEventListener("change", ({ target }) => {
  addImages([...target.files]);
  // So that the same image can be added again
  target.value = "";
});

draw();
