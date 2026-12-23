import { useRef, useState, type ChangeEvent } from "react";
import { uploadAsset } from "../api";

export function AssetUpload() {
  const [paths, setPaths] = useState<string[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const { path } = await uploadAsset(file);
    setPaths((p) => [...p, path]);
  }

  return (
    <div>
      <input ref={inputRef} type="file" accept="image/*" onChange={handleFile} aria-label="上传素材" />
      <ul>
        {paths.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
    </div>
  );
}
