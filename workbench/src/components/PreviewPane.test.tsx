import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PreviewPane } from "./PreviewPane";

describe("PreviewPane", () => {
  it("reloads iframe on refresh while keeping src", () => {
    const { container } = render(<PreviewPane />);
    const before = container.querySelector("iframe")!;
    expect(before.getAttribute("src")).toBe("/ztoms/preview/");

    fireEvent.click(screen.getByRole("button", { name: "刷新" }));

    const after = container.querySelector("iframe")!;
    expect(after).not.toBe(before);
    expect(after.getAttribute("src")).toBe("/ztoms/preview/");
  });

  it("switches src when route is typed", () => {
    render(<PreviewPane />);
    fireEvent.change(screen.getByPlaceholderText(/路由/), { target: { value: "about" } });
    expect(screen.getByTestId("preview").getAttribute("src")).toBe("/ztoms/preview/about");
  });
});
