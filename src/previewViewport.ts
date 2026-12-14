export type PreviewTransform = { x: number; y: number; scale: number };

/** Keep the image point under the cursor fixed as the view magnifies. */
export function zoomPreview(
  state: PreviewTransform,
  factor: number,
  point: { x: number; y: number },
): PreviewTransform {
  const scale = Math.max(0.1, Math.min(16, state.scale * factor));
  const ratio = scale / state.scale;
  return {
    scale,
    x: point.x - (point.x - state.x) * ratio,
    y: point.y - (point.y - state.y) * ratio,
  };
}

/** Screen-space inspection only. Never changes render size or scene camera. */
export function installPreviewViewport(
  stage: HTMLElement,
  image: HTMLElement,
  enabled: () => boolean = () => true,
) {
  let state: PreviewTransform = { x: 0, y: 0, scale: 1 };
  let drag: { id: number; x: number; y: number } | null = null;
  let gestureScale = 0;
  const navigation = document.createElement("div");
  navigation.className = "preview-navigation";
  navigation.setAttribute("aria-label", "Preview navigation");
  navigation.innerHTML =
    '<output title="Displayed size relative to rendered pixels" aria-label="Preview zoom">100%</output><button type="button" data-native title="Show rendered pixels at actual size">1:1</button><button type="button" data-fit title="Fit and center preview">Fit</button>';
  stage.append(navigation);
  stage.classList.add("preview-viewport");
  image.classList.add("preview-image");
  const canvas = image.querySelector("canvas");
  const interactive = (target: EventTarget | null) =>
    target instanceof Element &&
    !!target.closest("button,input,select,a,textarea");
  const pixelScale = () => {
    const active =
      image.querySelector<HTMLCanvasElement>(
        'canvas[data-preview-active="true"]',
      ) ?? canvas;
    if (!active?.width || !active.height) return 1;
    // The bridge letterboxes its canvas when stage height is constrained.
    return Math.min(
      active.clientWidth / active.width,
      active.clientHeight / active.height,
    );
  };
  function update() {
    image.style.transform = `translate(${state.x}px, ${state.y}px) scale(${state.scale})`;
    image.dataset.previewScale = String(state.scale);
    image.dataset.previewX = String(state.x);
    image.dataset.previewY = String(state.y);
    navigation.querySelector("output")!.textContent =
      `${Math.round(state.scale * pixelScale() * 100)}%`;
  }
  function point(clientX: number, clientY: number) {
    const rect = image.getBoundingClientRect();
    return {
      x: clientX - (rect.left + rect.width / 2 - state.x),
      y: clientY - (rect.top + rect.height / 2 - state.y),
    };
  }
  function reset() {
    state = { x: 0, y: 0, scale: 1 };
    update();
  }
  navigation.querySelector<HTMLButtonElement>("[data-fit]")!.onclick = reset;
  navigation.querySelector<HTMLButtonElement>("[data-native]")!.onclick =
    () => {
      state = {
        x: 0,
        y: 0,
        scale: Math.max(0.1, Math.min(16, 1 / pixelScale())),
      };
      update();
    };
  stage.addEventListener(
    "wheel",
    (event) => {
      if (!enabled() || interactive(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
      if (gestureScale) return;
      const unit =
        event.deltaMode === 1
          ? 16
          : event.deltaMode === 2
            ? stage.clientHeight
            : 1;
      if (event.ctrlKey || event.metaKey) {
        state = zoomPreview(
          state,
          Math.exp(-event.deltaY * unit * 0.01),
          point(event.clientX, event.clientY),
        );
      } else {
        state = {
          ...state,
          x: state.x - event.deltaX * unit,
          y: state.y - event.deltaY * unit,
        };
      }
      update();
    },
    { passive: false, capture: true },
  );
  // Safari exposes native trackpad pinch as gesture events rather than ctrl-wheel.
  const gesture = (event: Event) =>
    event as Event & { scale: number; clientX: number; clientY: number };
  stage.addEventListener(
    "gesturestart",
    (event) => {
      if (!enabled() || interactive(event.target)) return;
      event.preventDefault();
      gestureScale = gesture(event).scale || 1;
    },
    { passive: false },
  );
  stage.addEventListener(
    "gesturechange",
    (event) => {
      if (!gestureScale) return;
      event.preventDefault();
      const e = gesture(event);
      state = zoomPreview(
        state,
        e.scale / gestureScale,
        point(e.clientX, e.clientY),
      );
      gestureScale = e.scale;
      update();
    },
    { passive: false },
  );
  stage.addEventListener(
    "gestureend",
    (event) => {
      if (gestureScale) event.preventDefault();
      gestureScale = 0;
    },
    { passive: false },
  );
  stage.addEventListener(
    "pointerdown",
    (event) => {
      if (!enabled() || event.button !== 0 || interactive(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
      stage.setPointerCapture(event.pointerId);
      stage.classList.add("preview-dragging");
    },
    { capture: true },
  );
  stage.addEventListener("pointermove", (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    state = {
      ...state,
      x: state.x + event.clientX - drag.x,
      y: state.y + event.clientY - drag.y,
    };
    drag.x = event.clientX;
    drag.y = event.clientY;
    update();
  });
  const endDrag = () => {
    drag = null;
    stage.classList.remove("preview-dragging");
  };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
  stage.addEventListener("lostpointercapture", endDrag);
  const resize = new ResizeObserver(update);
  resize.observe(image);
  if (canvas)
    new MutationObserver(update).observe(image, {
      attributes: true,
      subtree: true,
      attributeFilter: ["width", "height", "data-preview-active"],
    });
  update();
  return { reset };
}
