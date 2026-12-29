import { adjustTrim } from "./adjust.js";
import { request, setCustomImages, showError } from "./api.js";

const list = document.getElementById("custom-image-list");
const template = document.getElementById("custom-image-template");
const dropTitle = document.getElementById("image-drop-title");
const dropDetails = document.getElementById("image-drop-details");
const MAX_COPIES = Number(template.content.querySelector(".custom-image-copies input").max);

// name:       what the server calls it
// label:      its original file name
// url:        to show it with
// backOf:     id of a card in the deck or name of another custom image to pair it with, or null if it is a new card
// copies:     as a new card
// pairCopies: how many copies of the card that it is paired with, or null for all of them
// trim:       how much to cut off around the card, in mm
// bitmap:     smaller version to draw the preview with
// row:        shows it in the list
let images = [];
let deckCards = [];
let adding = 0;

// The custom image that belongs to the id of a card in the preview, if any
export function findCustomImage(id) {
  return images.find(({ name }) => id === `custom:${name}`);
}

// Everything that image could be paired with
function getCards(image) {
  const customCards = images
    .filter((other) => other !== image && other.backOf === null)
    .map(({ name, label, copies }) => ({ id: name, name: label, copies, has_back: false }));
  return [...deckCards, ...customCards];
}

// How many copies of card aren't paired with other images
function copiesLeft(image, card) {
  return images
    .filter((other) => other !== image && other.backOf === card.id)
    .reduce((left, other) => left - (other.pairCopies ?? card.copies), card.copies);
}

function possibleCards(image) {
  return getCards(image).filter((card) => copiesLeft(image, card) > 0);
}

// The number of copies of image, and the most that it could have
function getCopies(image) {
  if (image.backOf === null) {
    return { copies: image.copies, max: MAX_COPIES };
  }
  const card = getCards(image).find(({ id }) => id === image.backOf);
  const max = copiesLeft(image, card);
  return { copies: image.pairCopies ?? max, max };
}

function setCopies(image, copies) {
  if (image.backOf === null) {
    image.copies = copies;
  } else {
    // All stays all when the card gets more copies, unless other images have some of them
    const isShared = images.some((other) => other !== image && other.backOf === image.backOf);
    image.pairCopies = copies === getCopies(image).max && !isShared ? null : copies;
  }
}

function pairWith(image, id) {
  image.backOf = id;
  image.pairCopies = null;
  if (id !== null) {
    setCopies(image, getCopies(image).max);
  }
}

// Returns whether anything had to change
function removeInvalidChoices() {
  let changed = false;
  // Such as when a different deck is chosen, or the other card is removed, paired itself or has less copies
  for (const image of images.filter(({ backOf }) => backOf !== null)) {
    const card = getCards(image).find(({ id }) => id === image.backOf);
    // Those before it have already been checked, and go first
    const before = images
      .slice(0, images.indexOf(image))
      .filter(({ backOf }) => backOf === image.backOf)
      .reduce((sum, other) => sum + (other.pairCopies ?? card?.copies), 0);
    const left = card ? card.copies - before : 0;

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
      const cards = possibleCards(image);
      const suggestion = cards.find(({ has_back: hasBack }) => !hasBack) ?? cards[0];
      pairWith(image, radio.value === "pair" ? suggestion.id : null);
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
    images = images.filter((other) => other !== image);
    URL.revokeObjectURL(image.url);
    update();
  });

  return row;
}

function describeCard({ name, copies, has_back: hasBack }) {
  return `${name}${copies > 1 ? ` ×${copies}` : ""}${hasBack ? " (replaces its back)" : ""}`;
}

// Show everything that can be changed by other images as well
function updateRow(image) {
  const { row } = image;
  const isPaired = image.backOf !== null;
  const cards = possibleCards(image);

  const pairButton = row.querySelector("[value=pair]");
  pairButton.checked = isPaired;
  pairButton.disabled = cards.length === 0;
  row.querySelector("[value=new]").checked = !isPaired;

  const card = row.querySelector(".custom-image-card");
  card.replaceChildren(...cards.map((option) => new Option(describeCard(option), option.id)));
  card.value = image.backOf ?? "";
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

// Use the changes
function notify() {
  setCustomImages(
    images.map(({ name, backOf, copies, pairCopies, trim }) => ({
      file_name: name,
      back_of: backOf,
      copies: backOf === null ? copies : pairCopies,
      trim,
    })),
  );
  document.dispatchEvent(new Event("custom-images-changed"));
}

function update() {
  removeInvalidChoices();
  draw();
  notify();
}

export function setDeckCards(cards) {
  if (JSON.stringify(cards) === JSON.stringify(deckCards)) {
    return;
  }

  deckCards = cards;
  const changed = removeInvalidChoices();
  draw();
  if (changed) {
    notify();
  }
}

export async function addImages(files) {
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
      const image = { name, label: file.name, url, bitmap, backOf: null, copies: 1, pairCopies: null, trim };
      image.row = createRow(image);
      images.push(image);
    } catch (error) {
      errors.push(error.message);
    }
    adding -= 1;
    draw();
  }

  update();
  if (errors.length > 0) {
    // After the preview, which hides the previous error once it has updated
    document.addEventListener("preview-updated", () => showError(errors.join("\n")), { once: true });
  }
}

document.getElementById("image-input").addEventListener("change", ({ target }) => {
  addImages([...target.files]);
  // So that the same image can be added again
  target.value = "";
});

draw();
