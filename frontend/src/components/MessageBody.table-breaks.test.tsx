import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MessageBody from "./MessageBody";

describe("Markdown table line breaks", () => {
  it.each(["<br>", "<br/>", "<br />", "<BR>"])("renders %s as a safe line break", (tag) => {
    const { container } = render(<MessageBody text={
      `| Piece | What it means |\n|---|---|\n| Split API failures | Retryable${tag}• Time-outs and 429${tag}• Non-retryable: 400 and 401 |`
    } />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(container.querySelectorAll("td br")).toHaveLength(2);
    expect(container.querySelector("table")?.textContent).not.toContain(tag);
    expect(screen.getByRole("cell", { name: /Retryable/ })).toHaveTextContent("Non-retryable: 400 and 401");
  });

  it("preserves literal code and rejects HTML attributes and other HTML", () => {
    const { container } = render(<MessageBody text={
      '| Example | Details |\n|---|---|\n| Code | `<br>` |\n| Unsafe | <br onclick="alert(1)"> <img src="https://example.test/pixel"> <script>alert(1)</script> |'
    } />);
    expect(container.querySelector("code")?.textContent).toBe("<br>");
    expect(container.querySelector("br, img, script, [onclick]")).toBeNull();
  });

  it("supports line breaks alongside citation marker removal", () => {
    const citations = [{ id: "c", n: 1, workspace_id: "default", document_id: "d", filename: "notes.txt",
      location: { page: 1 }, status: "ok" as const }];
    const { container } = render(<MessageBody citations={citations}
      text={"| Fact | Details |\n|---|---|\n| Source | First [1]<br>Second |"} />);
    expect(container.querySelector("td br")).not.toBeNull();
    expect(container.querySelector("table")?.textContent).not.toContain("[1]");
    expect(screen.getByRole("list", { name: "Sources" })).toHaveTextContent("notes.txt");
  });
});
