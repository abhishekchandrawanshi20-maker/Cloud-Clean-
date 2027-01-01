// Cloud Clean — small vanilla-JS helpers (no framework).

// Format a byte count as a short human string: 2048 -> "2.00 KB".
function fmtBytes(n) {
  if (n < 1024) return n + " B";
  const units = ["KB", "MB", "GB"];
  let value = n;
  for (let i = 0; i < units.length; i++) {
    value /= 1024;
    if (value < 1024 || i === units.length - 1) {
      return value.toFixed(2) + " " + units[i];
    }
  }
}

// Files page: live selection summary + preselected duplicates.
function initFilesPage() {
  const form = document.getElementById("trash-form");
  if (!form) return;
  const boxes = Array.from(form.querySelectorAll("input[name='ids']"));
  const bar = document.getElementById("selection-bar");
  const summary = document.getElementById("selection-summary");
  const moveBtn = document.getElementById("move-to-trash");
  const cancelBtn = document.getElementById("cancel-selection");
  const selectAll = document.getElementById("select-all");

  function update() {
    let count = 0;
    let bytes = 0;
    boxes.forEach((box) => {
      if (box.checked) {
        count += 1;
        bytes += Number(box.dataset.size || 0);
      }
    });
    summary.textContent =
      count + " file" + (count === 1 ? "" : "s") + " selected · " +
      fmtBytes(bytes) + " can be recovered";
    bar.classList.toggle("show", count > 0);
    moveBtn.disabled = count === 0;
    if (selectAll) selectAll.checked = count > 0 && count === boxes.length;
  }

  boxes.forEach((box) => box.addEventListener("change", update));

  if (selectAll) {
    selectAll.addEventListener("change", () => {
      boxes.forEach((box) => { box.checked = selectAll.checked; });
      update();
    });
  }

  cancelBtn.addEventListener("click", () => {
    boxes.forEach((box) => { box.checked = false; });
    update();
  });

  form.addEventListener("submit", (event) => {
    const count = boxes.filter((box) => box.checked).length;
    if (count === 0) {
      event.preventDefault();
      return;
    }
    const ok = window.confirm(
      "Move " + count + " file(s) to Trash? Nothing is deleted permanently — you can restore them later."
    );
    if (!ok) event.preventDefault();
  });

  update(); // reflect any pre-selected duplicates on page load
}

// Scan button: brief "working" state while the form posts.
function initScanButton() {
  const button = document.querySelector('[data-testid="scan-now-button"]');
  if (!button) return;
  button.closest("form").addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = "Scanning…";
  });
}

// Flash messages fade out after a few seconds.
function initFlashes() {
  document.querySelectorAll(".flash").forEach((el) => {
    setTimeout(() => {
      el.classList.add("hide");
      setTimeout(() => el.remove(), 600);
    }, 6000);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initFilesPage();
  initScanButton();
  initFlashes();
});
