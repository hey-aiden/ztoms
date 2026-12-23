import { useState } from "react";

export function PreviewPane() {
  const [route, setRoute] = useState("");
  const [nonce, setNonce] = useState(0);

  const base = import.meta.env.BASE_URL;
  const src = route ? `${base}preview/${route.replace(/^\/+/, "")}` : `${base}preview/`;

  return (
    <div className="preview">
      <div className="preview__bar">
        <div className="preview__addr">
          <span>preview</span>
          <input
            value={route}
            onChange={(e) => setRoute(e.target.value)}
            placeholder="路由 (如 about)"
            aria-label="路由"
          />
        </div>
        <button className="btn btn--ghost" onClick={() => setNonce((n) => n + 1)}>
          刷新
        </button>
      </div>
      <iframe className="preview__frame" key={nonce} src={src} title="预览" data-testid="preview" />
    </div>
  );
}
