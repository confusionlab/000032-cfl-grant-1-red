import type { PreviewMark } from "./simple-edit";
import { cameraStyleId } from "./camera-marks";
import { PaintPreviewCache } from "./paint-preview-cache";

interface Card {
  mark: PreviewMark;
  button: HTMLButtonElement;
  image: HTMLImageElement;
  note: HTMLElement;
  key?: string;
  url?: string;
  revision: number;
}
export class CameraGrid {
  readonly cache = new PaintPreviewCache();
  private cards: Card[] = [];
  private visible = new Set<number>();
  private pending = new Set<number>();
  private observer: IntersectionObserver;
  private revision = 0;
  private running = false;
  private active = false;
  private selected = 0;
  private columns = 3;
  private liveCanvas?:HTMLCanvasElement;
  private canvasHome?:HTMLElement;
  private rendering?:AbortController;
  private quietUntil=0;
  constructor(
    private root: HTMLElement,
    private hooks: {
      select: (index: number) => void;
      request: (
        mark: PreviewMark,
      ) => Promise<{ key: string; render: (signal?:AbortSignal) => Promise<Blob> }>;
    },
  ) {
    this.observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          const i = Number((e.target as HTMLElement).dataset.index);
          if (e.isIntersecting) {
            this.visible.add(i);
            this.pending.add(i);
          } else {
            this.visible.delete(i);
            this.pending.delete(i);
            const card = this.cards[i];
            if (card?.url) {
              URL.revokeObjectURL(card.url);
              card.url = undefined;
              card.key = undefined;
              card.image.removeAttribute("src");
              card.note.textContent = "Paint preview queued";
            }
          }
        }
        void this.pump();
      },
      { root, rootMargin: "160px" },
    );
    new ResizeObserver(() => this.sizeCards()).observe(root);
  }
  private sizeCards() {
    const style = getComputedStyle(this.root);
    const gap = parseFloat(style.columnGap) || 12;
    const content =
      this.root.clientWidth -
      parseFloat(style.paddingLeft) -
      parseFloat(style.paddingRight);
    const width = (content - gap * (this.columns - 1)) / this.columns;
    this.root.style.setProperty(
      "--camera-card-height",
      Math.max(152, Math.round(width / 2.4 + 70)) + "px",
    );
    this.root.style.setProperty(
      "--card-fit-height",
      Math.max(
        152,
        this.root.clientHeight -
          parseFloat(style.paddingTop) -
          parseFloat(style.paddingBottom),
      ) + "px",
    );
  }
  setMarks(marks: PreviewMark[]) {
    this.rendering?.abort();
    if(this.liveCanvas&&this.canvasHome)this.canvasHome.append(this.liveCanvas);
    this.revision++;
    this.observer.disconnect();
    this.visible.clear();
    this.pending.clear();
    for (const c of this.cards) if (c.url) URL.revokeObjectURL(c.url);
    this.cards = marks.map((mark, i) => {
      const button = document.createElement("button");
      button.className = "camera-card";
      button.dataset.index = String(i);
      button.dataset.cameraId = cameraStyleId(mark.source.parameterMark);
      button.setAttribute(
        "aria-label",
        `Camera point ${i + 1}: ${mark.source.cameraName}, frame ${mark.sample}`,
      );
      button.onclick = () => this.hooks.select(i);
      const media = document.createElement("span");
      media.className = "camera-card-media";
      const image = document.createElement("img");
      image.alt = `Browser paint · ${mark.source.cameraName} · frame ${mark.sample}`;
      image.decoding = "async";
      const note = document.createElement("span");
      note.className = "camera-card-state";
      note.textContent = "Paint preview queued";
      note.setAttribute("role", "status");
      media.append(image, note);
      const caption = document.createElement("span");
      caption.className = "camera-card-caption";
      const title = document.createElement("strong");
      title.textContent = `${i + 1}. ${mark.source.cameraName}`;
      const detail = document.createElement("span");
      detail.textContent = `${mark.source.scene} · frame ${mark.sample} · cut ${mark.cut}`;
      const link = document.createElement("span");
      link.className = "camera-link";
      link.textContent = mark.source.parameterMark.cameraId
        ? `Camera ${mark.source.parameterMark.cameraId.slice(-6)}`
        : "Source anchor";
      caption.append(title, detail, link);
      button.append(media, caption);
      return { mark, button, image, note, revision: this.revision };
    });
    this.root.replaceChildren(...this.cards.map((c) => c.button));
    for (const c of this.cards) this.observer.observe(c.button);
    this.select(this.selected, false);
  }
  setColumns(value: number) {
    this.columns = Math.max(1, Math.min(6, Math.round(value)));
    this.root.dataset.columns = String(this.columns);
    this.root.style.setProperty("--camera-columns", String(this.columns));
    this.sizeCards();
  }
  show(active: boolean) {
    this.active = active;
    if(!active)this.rendering?.abort();
    this.attachLiveCanvas();
    this.root.classList.toggle("hidden", !active);
    if (active) {
      this.select(this.selected);
      for (const i of this.visible) this.pending.add(i);
      void this.pump();
    }
  }
  select(index: number, scroll = true) {
    const previous=this.selected;
    this.selected = index;
    this.attachLiveCanvas();
    if(previous!==index&&this.visible.has(previous))this.pending.add(previous);
    this.cards.forEach((c, i) => {
      c.button.classList.toggle("selected", i === index);
      c.button.setAttribute("aria-pressed", String(i === index));
    });
    if (scroll && this.active)
      this.cards[index]?.button.scrollIntoView({ block: "nearest" });
    if (this.cards[index]?.button.dataset.state === "error") {
      this.pending.add(index);
    }
    void this.pump();
  }
  refresh() {
    this.quietUntil=performance.now()+150;this.rendering?.abort();
    this.revision++;
    for (const c of this.cards) c.revision = this.revision;
    for (const i of this.visible) this.pending.add(i);
    void this.pump();
  }
  setLiveCanvas(canvas:HTMLCanvasElement){this.liveCanvas=canvas;this.canvasHome=canvas.parentElement!;this.attachLiveCanvas();}
  private attachLiveCanvas(){
    if(!this.liveCanvas||!this.canvasHome)return;
    const target=this.active?this.cards[this.selected]?.button.querySelector('.camera-card-media'):this.canvasHome;
    this.liveCanvas.classList.toggle('camera-live-canvas',this.active);
    target?.append(this.liveCanvas);
  }
  presentPreview(index:number,key:string,blob:Blob){
    const card=this.cards[index];if(!card||!this.active||!this.visible.has(index))return;
    if(card.key===key&&card.url){card.button.dataset.state='ready';card.note.textContent='';return;}
    if(card.url)URL.revokeObjectURL(card.url);
    card.url=URL.createObjectURL(blob);card.key=key;card.image.src=card.url;
    card.button.dataset.state='ready';card.note.textContent='';
  }
  async cachedPreview(mark: PreviewMark) {
    const request = await this.hooks.request(mark);
    return this.cache.get(request.key);
  }
  private async pump() {
    if (this.running || !this.active) return;
    this.running = true;
    try {
      while (this.pending.size && this.active) {
        if(performance.now()<this.quietUntil){await new Promise(resolve=>setTimeout(resolve,this.quietUntil-performance.now()));continue;}
        const i = [...this.pending].sort(
          (a, b) => Math.abs(a - this.selected) - Math.abs(b - this.selected),
        )[0];
        this.pending.delete(i);
        const card = this.cards[i];
        if (!card || !this.visible.has(i)) continue;
        const revision = card.revision;
        try {
          const request = await this.hooks.request(card.mark);
          if (revision !== card.revision || this.cards[i] !== card || !this.active || !this.visible.has(i)) continue;
          if(this.liveCanvas&&i===this.selected){
            const cached=await this.cache.get(request.key);
            if(cached&&revision===card.revision&&this.active&&this.visible.has(i))this.presentPreview(i,request.key,cached);
            continue;
          }
          if (card.key === request.key) continue;
          card.button.dataset.state = "loading";
          card.note.textContent = card.url
            ? "Updating paint…"
            : "Painting preview…";
          const controller=new AbortController();this.rendering=controller;
          let blob:Blob;
          try{blob=await this.cache.resolve(request.key,()=>request.render(controller.signal));}
          finally{if(this.rendering===controller)this.rendering=undefined;}
          if (revision !== card.revision || this.cards[i] !== card || !this.active || !this.visible.has(i)) continue;
          this.presentPreview(i,request.key,blob);
        } catch (error) {
          if(error instanceof DOMException&&error.name==='AbortError')continue;
          if (revision === card.revision) {
            card.button.dataset.state = "error";
            card.note.textContent = "Preview unavailable · select to retry";
            card.button.title = String(error);
          }
        }
      }
    } finally {
      this.running = false;
    }
  }
}
