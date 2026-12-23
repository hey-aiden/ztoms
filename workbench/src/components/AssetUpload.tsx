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
    <div className="assets-panel">
      <h2 className="assets-panel__title">素材</h2>
      <p className="assets-panel__desc">
        上传图片等自定义素材，返回可访问路径并注入后续 AI 生成的上下文。
      </p>
      <label className="assets-panel__upload">
        <input ref={inputRef} type="file" accept="image/*" onChange={handleFile} aria-label="上传素材" />
        <span>选择图片上传</span>
      </label>
      {paths.length === 0 ? (
        <div className="assets-panel__empty">还没有素材，上传一张图片开始。</div>
      ) : (
        <ul className="assets-panel__list">
          {paths.map((p) => (
            <li key={p} className="assets-panel__item">
              <img className="assets-panel__thumb" src={p} alt={p} />
              <span className="assets-panel__path">{p}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
