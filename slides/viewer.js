const viewer = document.querySelector(".viewer");
const stage = viewer.querySelector(".viewer-stage");
const canvas = viewer.querySelector(".viewer-canvas");
const placeholder = viewer.querySelector(".viewer-placeholder");
const prevButton = viewer.querySelector(".viewer-prev");
const nextButton = viewer.querySelector(".viewer-next");
const counter = viewer.querySelector(".viewer-counter");
const progressBar = viewer.querySelector(".viewer-progress-bar");
const fullscreenButton = viewer.querySelector(".viewer-fullscreen");

const pdfjsBase = `https://cdn.jsdelivr.net/npm/pdfjs-dist@${viewer.dataset.pdfjsVersion}/build`;
const pdfjsLib = await import(`${pdfjsBase}/pdf.min.mjs`);
pdfjsLib.GlobalWorkerOptions.workerSrc = `${pdfjsBase}/pdf.worker.min.mjs`;

const pdf = await pdfjsLib.getDocument({ url: new URL(viewer.dataset.pdf, location.href).href }).promise;
const total = pdf.numPages;

const pageFromUrl = () => {
  const n = Number(new URLSearchParams(location.search).get("slide"));
  return Number.isInteger(n) && n >= 1 && n <= total ? n : 1;
};

let current = pageFromUrl();
let renderTask = null;

const render = async () => {
  const page = await pdf.getPage(current);
  const base = page.getViewport({ scale: 1 });
  const scale = Math.min(stage.clientWidth / base.width, stage.clientHeight / base.height);
  const ratio = window.devicePixelRatio || 1;
  const viewport = page.getViewport({ scale: scale * ratio });

  // 連続でページ送りされた場合に、前の描画が後の描画を上書きしないよう中断する
  renderTask?.cancel();
  canvas.width = viewport.width;
  canvas.height = viewport.height;
  canvas.style.width = `${viewport.width / ratio}px`;
  canvas.style.height = `${viewport.height / ratio}px`;
  renderTask = page.render({ canvas, viewport });
  try {
    await renderTask.promise;
  } catch (error) {
    if (error?.name !== "RenderingCancelledException") throw error;
    return;
  }
  placeholder.hidden = true;
  canvas.hidden = false;
};

const update = () => {
  counter.textContent = `${current} / ${total}`;
  progressBar.style.width = `${(current / total) * 100}%`;
  prevButton.disabled = current === 1;
  nextButton.disabled = current === total;
  render();
};

const go = (page) => {
  const next = Math.min(Math.max(page, 1), total);
  if (next === current) return;
  current = next;
  const url = new URL(location.href);
  url.searchParams.set("slide", String(current));
  history.replaceState(null, "", url);
  update();
};

prevButton.addEventListener("click", (event) => {
  event.stopPropagation();
  go(current - 1);
});
nextButton.addEventListener("click", (event) => {
  event.stopPropagation();
  go(current + 1);
});

stage.addEventListener("click", (event) => {
  const { left, width } = stage.getBoundingClientRect();
  go(event.clientX - left < width / 3 ? current - 1 : current + 1);
});

document.addEventListener("keydown", (event) => {
  if (event.target instanceof Element && event.target.closest("input, textarea")) return;
  const keyActions = {
    ArrowLeft: () => go(current - 1),
    ArrowRight: () => go(current + 1),
    PageUp: () => go(current - 1),
    PageDown: () => go(current + 1),
    Home: () => go(1),
    End: () => go(total),
  };
  const action = keyActions[event.key];
  if (!action) return;
  event.preventDefault();
  action();
});

let touchStartX = null;
stage.addEventListener("touchstart", (event) => {
  touchStartX = event.touches[0].clientX;
}, { passive: true });
stage.addEventListener("touchend", (event) => {
  if (touchStartX === null) return;
  const dx = event.changedTouches[0].clientX - touchStartX;
  touchStartX = null;
  if (Math.abs(dx) < 40) return;
  go(dx < 0 ? current + 1 : current - 1);
});

fullscreenButton.addEventListener("click", () => {
  if (document.fullscreenElement) {
    document.exitFullscreen();
  } else {
    viewer.requestFullscreen();
  }
});

document.addEventListener("fullscreenchange", () => {
  const label = document.fullscreenElement ? "全画面表示を終了" : "全画面表示";
  fullscreenButton.setAttribute("aria-label", label);
  fullscreenButton.title = label;
});

// iPhoneのSafariはFullscreen APIを要素に対して提供していない
if (!viewer.requestFullscreen) fullscreenButton.hidden = true;

new ResizeObserver(() => render()).observe(stage);

update();
