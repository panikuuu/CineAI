import type { Ref } from "react";
import { ArrowUpRight, X } from "lucide-react";

export default function TrailerPanel({ title, trailer, close, panelRef }: {
  title: string;
  trailer: string;
  close: () => void;
  panelRef: Ref<HTMLElement>;
}) {
  return (
    <section className="trailer-panel" aria-label="Трейлер" tabIndex={-1} ref={panelRef}>
      <header>
        <h3>Трейлер</h3>
        <button type="button" className="icon-button" aria-label="Закрыть трейлер" onClick={close}><X size={17} /></button>
      </header>
      <div className="trailer-video">
        <iframe
          title={`Трейлер фильма «${title}»`}
          src={`https://www.youtube-nocookie.com/embed/${trailer}?autoplay=1&playsinline=1&rel=0`}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
          allowFullScreen
          referrerPolicy="strict-origin-when-cross-origin"
          sandbox="allow-scripts allow-same-origin allow-presentation"
        />
      </div>
      <a href={`https://www.youtube.com/watch?v=${trailer}`} target="_blank" rel="noopener noreferrer">
        Открыть на YouTube <ArrowUpRight size={14} />
      </a>
    </section>
  );
}
