import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveFile } from "../api";
import { EditorPane } from "./EditorPane";

vi.mock("../api", () => ({
  saveFile: vi.fn(),
}));

vi.mock("@monaco-editor/react", () => ({
  default: ({ value, onChange }: { value: string; onChange: (v: string | undefined) => void }) => (
    <textarea value={value} onChange={(e) => onChange(e.target.value)} data-testid="monaco" />
  ),
}));

const saveFileMock = vi.mocked(saveFile);

describe("EditorPane", () => {
  beforeEach(() => {
    saveFileMock.mockReset();
  });

  it("calls saveFile and shows trigger", async () => {
    saveFileMock.mockResolvedValue({ ok: true, triggered: "build_frontend", message: "built" });

    render(<EditorPane path="app/frontend/src/App.tsx" content="hello" onChange={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    expect(await screen.findByText(/build_frontend/)).toBeInTheDocument();
    expect(saveFileMock).toHaveBeenCalledWith("app/frontend/src/App.tsx", "hello");
  });
});
