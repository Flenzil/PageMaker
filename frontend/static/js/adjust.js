import { fillSlider } from "./options.js";

const dialog = document.getElementById("adjust");
const view = document.getElementById("adjust-view");
const corners = document.querySelectorAll("#adjust-corners canvas");
const slider = document.getElementById("adjust-slider");
const number = document.getElementById("adjust-number");

const CARD_WIDTH = Number(dialog.dataset.cardWidth); // mm
const CARD_HEIGHT = CARD_WIDTH * Number(dialog.dataset.cardRatio);
const CARD_BORDER = Number(dialog.dataset.cardBorder); // mm
const NUDGE = 0.1; // mm
const CORNER_SIZE = 7; // mm across each magnified corner
const CORNER_MARGIN = 2; // mm of that which is outside of the card

let picture;
let trim = 0;

// The same as get_card_area in src/card_images.py
function getCardArea() {
  const { naturalWidth, naturalHeight } = picture;
  const pixelsPerMm = Math.min(
    naturalWidth / (CARD_WIDTH + 2 * trim),
    naturalHeight / (CARD_HEIGHT + 2 * trim),
  );
  const width = CARD_WIDTH * pixelsPerMm;
  const height = CARD_HEIGHT * pixelsPerMm;
  return { left: (naturalWidth - width) / 2, top: (naturalHeight - height) / 2, width, height, pixelsPerMm };
}

// With two colours, to be visible on any picture
function drawLine(context, path, colour, scale) {
  const pixel = devicePixelRatio / scale;
  context.lineWidth = 1.5 * pixel;
  context.setLineDash([]);
  context.strokeStyle = "black";
  context.stroke(path);
  context.setLineDash([6 * pixel, 6 * pixel]);
  context.strokeStyle = getComputedStyle(dialog).getPropertyValue(colour);
  context.stroke(path);
}

// Draws the part of the picture around a point, which is in pixels of the picture
function drawAround(canvas, x, y, visibleWidth, area) {
  canvas.width = Math.round(canvas.clientWidth * devicePixelRatio);
  canvas.height = Math.round(canvas.clientHeight * devicePixelRatio);

  const context = canvas.getContext("2d");
  const scale = canvas.width / visibleWidth;
  context.imageSmoothingQuality = "high";
  context.setTransform(scale, 0, 0, scale, canvas.width / 2 - x * scale, canvas.height / 2 - y * scale);
  context.drawImage(picture, 0, 0);

  // Dim what is cut off
  const card = [area.left, area.top, area.width, area.height];
  context.beginPath();
  context.rect(0, 0, picture.naturalWidth, picture.naturalHeight);
  context.rect(...card);
  context.fillStyle = "rgb(0 0 0 / 55%)";
  context.fill("evenodd");

  const cutLine = new Path2D();
  cutLine.rect(...card);
  drawLine(context, cutLine, "--cut-line-colour", scale);

  // Where the frame of most cards starts, for when the edge is black on black. Only at the sides, as the
  // border at the top and bottom is different for each frame.
  const border = CARD_BORDER * area.pixelsPerMm;
  const borderLine = new Path2D();
  for (const lineX of [area.left + border, area.left + area.width - border]) {
    borderLine.moveTo(lineX, area.top);
    borderLine.lineTo(lineX, area.top + area.height);
  }
  drawLine(context, borderLine, "--border-line-colour", scale);
}

function draw() {
  const area = getCardArea();
  const { left, top, width, pixelsPerMm } = area;

  // Stays in place while adjusting: the largest that the card could be, and a bit around it
  const { naturalWidth, naturalHeight } = picture;
  const largest = Math.min(naturalWidth, (naturalHeight * CARD_WIDTH) / CARD_HEIGHT);
  drawAround(view, naturalWidth / 2, naturalHeight / 2, largest * 1.06, area);

  // Mostly what is inside of the card, to include the start of the frame. The top corners, as the sides
  // of the frame end further from the bottom ones.
  const visible = CORNER_SIZE * pixelsPerMm;
  const margin = CORNER_MARGIN * pixelsPerMm;
  const insetX = visible / 2 - margin;
  const insetY = (visible * corners[0].clientHeight) / corners[0].clientWidth / 2 - margin;
  drawAround(corners[0], left + insetX, top + insetY, visible, area);
  drawAround(corners[1], left + width - insetX, top + insetY, visible, area);
}

function setTrim(value) {
  trim = Math.max(0, Math.min(Number(slider.max), Number(value.toFixed(3))));
  slider.value = trim;
  fillSlider(slider);
  draw();
}

slider.addEventListener("input", () => {
  setTrim(slider.valueAsNumber);
  number.value = trim;
});

number.addEventListener("input", () => {
  if (number.validity.valid) {
    setTrim(number.valueAsNumber);
  }
});

for (const input of [slider, number]) {
  input.addEventListener("keydown", (event) => {
    // Left and right move the cursor in the number
    const more = event.key === "ArrowUp" || (event.key === "ArrowRight" && input === slider);
    const less = event.key === "ArrowDown" || (event.key === "ArrowLeft" && input === slider);
    if (more || less) {
      event.preventDefault();
      setTrim(trim + (more ? NUDGE : -NUDGE));
      number.value = trim;
    }
  });
}

window.addEventListener("resize", () => {
  if (dialog.open) {
    draw();
  }
});

// Lets the user line up the edges of the card. Returns how much to cut off in mm, or null if cancelled.
export async function adjustTrim(url, currentTrim) {
  const loading = new Image();
  loading.src = url;
  await loading.decode();
  if (dialog.open) {
    return null;
  }

  picture = loading;
  dialog.returnValue = "";
  dialog.showModal();
  setTrim(currentTrim);
  number.value = trim;
  slider.focus();

  await new Promise((resolve) => dialog.addEventListener("close", resolve, { once: true }));
  return dialog.returnValue === "done" ? trim : null;
}
