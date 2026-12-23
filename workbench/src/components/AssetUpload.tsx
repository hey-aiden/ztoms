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
    <div className="assets">
      <div className="assets__head">
        <span className="assets__label">素材</span>
        <input
          ref={inputRef}
          className="assets__input"
          type="file"
          accept="image/*"
          onChange={handleFile}
          aria-label="上传素材"
        />
      </div>
      {paths.length > 0 && (
        <ul className="assets__list">
          {paths.map((p) => (
            <li key={p} className="assets__item">
              {p}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
