import { useState } from "react";

export function PreviewPane() {
  const [route, setRoute] = useState("");
  const [nonce, setNonce] = useState(0);

  const src = route ? `/preview/${route.replace(/^\/+/, "")}` : "/preview/";

  return (
    <div>
      <div>
        <input
          value={route}
          onChange={(e) => setRoute(e.target.value)}
          placeholder="路由 (如 about)"
          aria-label="路由"
        />
        <button onClick={() => setNonce((n) => n + 1)}>刷新</button>
      </div>
      <iframe key={nonce} src={src} title="预览" data-testid="preview" />
    </div>
  );
}
