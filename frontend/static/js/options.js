const form = document.getElementById("input-form");

// How much of the slider is coloured in
export function fillSlider(slider) {
  slider.style.setProperty("--fill", `${(100 * (slider.value - slider.min)) / (slider.max - slider.min)}%`);
}

// Only shown if there is something to reset
function updateReset(number) {
  number.nextElementSibling.hidden = Number(number.value || NaN) === Number(number.defaultValue);
}

function setNumber(number, value) {
  number.value = value;
  const slider = form.querySelector(`[data-number="${number.id}"]`);
  slider.value = value;
  fillSlider(slider);
  updateReset(number);
}

for (const slider of form.querySelectorAll("[data-number]")) {
  const number = document.getElementById(slider.dataset.number);
  slider.addEventListener("input", () => setNumber(number, slider.valueAsNumber));
  number.addEventListener("input", () => {
    if (number.value !== "") {
      slider.value = number.value;
      fillSlider(slider);
    }
    updateReset(number);
  });
  number.nextElementSibling.addEventListener("click", () => {
    setNumber(number, number.defaultValue);
    // The same as if it was typed, to update the preview
    number.dispatchEvent(new Event("input", { bubbles: true }));
    number.focus();
  });
  fillSlider(slider);
}

for (const splittable of form.querySelectorAll(".splittable")) {
  const { name } = splittable.dataset;
  const [both, x, y] = [name, `${name}-x`, `${name}-y`].map((id) => document.getElementById(id));

  document.getElementById(`separate-${name}`).addEventListener("input", ({ target }) => {
    if (target.checked) {
      setNumber(x, both.value);
      setNumber(y, both.value);
    } else {
      setNumber(both, x.value);
    }
    for (const part of splittable.querySelectorAll("[data-part]")) {
      part.hidden = (part.dataset.part === "both") === target.checked;
    }
  });
}

// Options that only make a difference together with others
function updateAvailable() {
  const [images, pdf] = form.elements["save-as-pdf"];
  pdf.disabled = form.elements["page-size"].value.toLowerCase() !== "a4";
  if (pdf.disabled) {
    images.checked = true;
  }
  document.getElementById("collate-back-pages-option").hidden = !pdf.checked;

  const noBleed = form.elements["use-bleed"].value === "never";
  for (const element of [form.querySelector("[data-name=bleed]"), document.getElementById("crop-mark-size").parentElement]) {
    element.classList.toggle("muted", noBleed);
    element.inert = noBleed;
  }
}

form.addEventListener("input", updateAvailable);
updateAvailable();
