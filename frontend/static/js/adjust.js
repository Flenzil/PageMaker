const dialog = document.getElementById("adjust");
const view = document.getElementById("adjust-view");
const corners = document.querySelectorAll("#adjust-corners canvas");
const slider = document.getElementById("adjust-slider");
const number = document.getElementById("adjust-number");

const CARD_WIDTH = Number(dialog.dataset.cardWidth); // mm
const CARD_HEIGHT = CARD_WIDTH * Number(dialog.dataset.cardRatio);
const NUDGE = 0.1; // mm
const CORNER_SIZE = 6; // mm of the card across each magnified corner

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

  // Two colours, to be visible on any picture
  const pixel = devicePixelRatio / scale;
  context.lineWidth = 1.5 * pixel;
  context.strokeStyle = "black";
  context.strokeRect(...card);
  context.setLineDash([6 * pixel, 6 * pixel]);
  context.strokeStyle = "rgb(60 250 225)";
  context.strokeRect(...card);
}

function draw() {
  const area = getCardArea();
  const { left, top, width, height, pixelsPerMm } = area;

  // Stays in place while adjusting: the largest that the card could be, and a bit around it
  const { naturalWidth, naturalHeight } = picture;
  const largest = Math.min(naturalWidth, (naturalHeight * CARD_WIDTH) / CARD_HEIGHT);
  drawAround(view, naturalWidth / 2, naturalHeight / 2, largest * 1.06, area);

  drawAround(corners[0], left, top, CORNER_SIZE * pixelsPerMm, area);
  drawAround(corners[1], left + width, top + height, CORNER_SIZE * pixelsPerMm, area);
}

function setTrim(value) {
  trim = Math.max(0, Math.min(Number(slider.max), Number(value.toFixed(3))));
  slider.value = trim;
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
