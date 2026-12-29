import { hasDeck, sendForm, showError } from "./api.js";
import { findCustomImage } from "./custom-images.js";

const preview = document.getElementById("preview");
const pageName = document.getElementById("preview-page-name");
const previousButton = document.getElementById("previous-page");
const nextButton = document.getElementById("next-page");
const submitButton = document.getElementById("submit-button");
const deckDetails = document.getElementById("deck-details");
const deckSummary = document.getElementById("deck-summary");

let pages = [];
let currentPage = 0;
let latestUpdate = 0;
let timer;

function setPosition(element, position) {
  for (const [property, percentage] of Object.entries(position)) {
    element.style[property] = `${percentage}%`;
  }
}

// Draws a custom image, extending its edges if it doesn't cover the whole card and its bleed. The same
// is done to the real pages by transform_custom_image in src/card_images.py.
function drawCustomImage(bitmap, position, aspectRatio) {
  const canvas = document.createElement("canvas");
  canvas.width = 500;
  canvas.height = Math.round(500 / aspectRatio);

  const context = canvas.getContext("2d");
  context.imageSmoothingQuality = "high";

  const { width, height } = canvas;
  const left = (position.left / 100) * width;
  const top = (position.top / 100) * height;
  const imageWidth = (position.width / 100) * width;
  const imageHeight = (position.height / 100) * height;
  context.drawImage(bitmap, left, top, imageWidth, imageHeight);

  // Whole pixels that are covered by the image
  const x0 = Math.max(0, Math.ceil(left));
  const y0 = Math.max(0, Math.ceil(top));
  const x1 = Math.min(width, Math.floor(left + imageWidth));
  const y1 = Math.min(height, Math.floor(top + imageHeight));

  const extend = (x, y, w, h, toX, toY, toWidth, toHeight) => {
    if (toWidth > 0 && toHeight > 0) {
      context.drawImage(canvas, x, y, w, h, toX, toY, toWidth, toHeight);
    }
  };
  context.imageSmoothingEnabled = false;
  extend(x0, y0, 1, y1 - y0, 0, y0, x0, y1 - y0);
  extend(x1 - 1, y0, 1, y1 - y0, x1, y0, width - x1, y1 - y0);
  extend(0, y0, width, 1, 0, 0, width, y0);
  extend(0, y1 - 1, width, 1, 0, y1, width, height - y1);

  return canvas;
}

function createCard({ id, name, slot, left, top, width, height, image, crop_marks: cropMarks }) {
  // Clicking on it is handled in card-editor.js
  const isExample = id === "example";
  const card = document.createElement(isExample ? "div" : "button");
  card.className = "preview-card";
  const customImage = findCustomImage(id);
  const label = customImage?.label ?? name;
  card.dataset.tooltip = isExample ? label : `${label} (click to change)`;
  if (!isExample) {
    card.type = "button";
    card.setAttribute("aria-label", `Change ${label}`);
    Object.assign(card.dataset, { id, slot, side: pages[currentPage].name.endsWith("back") ? "back" : "front" });
  }
  setPosition(card, { left, top, width, height });

  const bleed = document.createElement("div");
  bleed.className = "preview-bleed";

  if (customImage) {
    const aspectRatio = (width * preview.clientWidth) / (height * preview.clientHeight);
    bleed.append(drawCustomImage(customImage.bitmap, image, aspectRatio));
  } else {
    // Shown until the image has loaded, or if it can't be
    const placeholder = document.createElement("span");
    placeholder.className = "preview-card-name";
    placeholder.textContent = name;

    const img = document.createElement("img");
    img.alt = "";
    img.referrerPolicy = "no-referrer";
    // Small versions of the images, straight from Google Drive
    img.src =
      isExample
        ? preview.dataset.exampleImage
        : `https://lh3.googleusercontent.com/d/${encodeURIComponent(id)}=w400`;
    img.addEventListener("load", () => placeholder.remove());
    img.addEventListener("error", () => img.remove());
    setPosition(img, image);

    bleed.append(placeholder, img);
  }

  card.append(bleed);

  if (cropMarks && cropMarks.width > 0) {
    for (const horizontal of ["left", "right"]) {
      for (const vertical of ["top", "bottom"]) {
        const mark = document.createElement("div");
        mark.className = `crop-mark ${horizontal} ${vertical}`;
        setPosition(mark, {
          [horizontal]: cropMarks.left,
          [vertical]: cropMarks.top,
          width: cropMarks.width,
        });
        card.append(mark);
      }
    }
  }

  return card;
}

function drawPage() {
  currentPage = Math.max(0, Math.min(currentPage, pages.length - 1));
  const page = pages[currentPage];

  preview.replaceChildren(...page.cards.map(createCard));
  pageName.textContent = hasDeck() ? `Page ${page.name}` : "Example";
  previousButton.disabled = currentPage === 0;
  nextButton.disabled = currentPage === pages.length - 1;
}

function updateBrightness() {
  preview.style.setProperty("--brightness", document.getElementById("brightness-adjust").value);
}

const COUNTS = {
  cards: ["card", "cards"],
  unique: ["unique", "unique"],
  two_sided: ["two-sided", "two-sided"],
  sheets: ["page", "pages"],
  until_new_page: ["until new page", "until new page"],
};

function showSummary(deck) {
  const describe = (count) => COUNTS[count][deck[count] === 1 ? 0 : 1];
  deckDetails.textContent = `${deck.cards} ${describe("cards")} on ${deck.sheets} ${describe("sheets")}`;

  for (const number of deckSummary.querySelectorAll("[data-count]")) {
    const { count } = number.dataset;
    number.textContent = deck[count];
    number.nextElementSibling.textContent = describe(count);
  }
  deckSummary.hidden = false;
}

export async function updatePreview() {
  const update = ++latestUpdate;
  updateBrightness();

  try {
    const { pages: newPages, deck } = await sendForm("/preview");
    if (update !== latestUpdate) {
      // The options have been changed again since
      return;
    }

    pages = newPages;
    drawPage();
    showError(null);
    submitButton.disabled = !deck;

    if (deck) {
      showSummary(deck);
    }
  } catch (error) {
    if (update === latestUpdate) {
      showError(error.message);
      submitButton.disabled = true;
    }
  }

  if (update === latestUpdate) {
    document.dispatchEvent(new Event("preview-updated"));
  }
}

document.addEventListener("custom-images-changed", updatePreview);

export function showFirstPage() {
  currentPage = 0;
}

function turnPage(step) {
  currentPage += step;
  drawPage();
}

previousButton.addEventListener("click", () => turnPage(-1));
nextButton.addEventListener("click", () => turnPage(1));

// Sliders send many events while being dragged
document.getElementById("input-form").addEventListener("input", () => {
  updateBrightness();
  clearTimeout(timer);
  timer = setTimeout(updatePreview, 50);
});

updatePreview();
