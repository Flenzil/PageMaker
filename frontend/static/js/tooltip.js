// One tooltip for everything with a data-tooltip. It is outside of what it explains, so that it can't be
// cut off by something that scrolls.
const DELAY = 350; // ms, to not be in the way
const GAP = 6; // px

const tooltip = document.createElement("div");
tooltip.id = "tooltip";
tooltip.hidden = true;
document.body.append(tooltip);

let current = null;
let timer;

function show() {
  if (!current.isConnected) {
    return;
  }
  // Only what is in a dialog is shown above it
  (current.closest("dialog") ?? document.body).append(tooltip);
  tooltip.textContent = current.dataset.tooltip;
  tooltip.hidden = false;

  // Above if it fits, and always inside of the window
  const target = current.getBoundingClientRect();
  const { width, height } = tooltip.getBoundingClientRect();
  const above = target.top - height - GAP;
  const left = Math.min(target.left, document.documentElement.clientWidth - width - GAP);
  tooltip.style.left = `${Math.max(GAP, left)}px`;
  tooltip.style.top = `${above >= GAP ? above : target.bottom + GAP}px`;
}

function hide() {
  clearTimeout(timer);
  tooltip.hidden = true;
}

document.addEventListener("mouseover", ({ target }) => {
  const hovered = target.closest("[data-tooltip]");
  if (hovered !== current) {
    hide();
    current = hovered;
    if (current) {
      timer = setTimeout(show, DELAY);
    }
  }
});
document.documentElement.addEventListener("mouseleave", () => {
  hide();
  current = null;
});
document.addEventListener("pointerdown", hide);
document.addEventListener("input", hide);
document.addEventListener("scroll", hide, true);
