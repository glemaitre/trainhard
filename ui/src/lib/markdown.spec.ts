import { describe, expect, it } from "vitest";
import { renderMarkdown } from "./markdown";

describe("renderMarkdown", () => {
  it("renders the allowed subset", () => {
    const html = renderMarkdown(
      "**bold** and *italic*\n\n- one\n- two\n\n[site](https://example.com)"
    );

    expect(html).toContain("<strong>bold</strong>");
    expect(html).toContain("<em>italic</em>");
    expect(html).toContain("<li>");
    expect(html).toContain('href="https://example.com"');
  });

  it("strips raw HTML and javascript links", () => {
    const html = renderMarkdown(
      'Hello <script>alert(1)</script> [x](javascript:alert(1)) <img src="x" onerror="alert(1)">'
    );

    expect(html).not.toContain("<script");
    expect(html).not.toContain("javascript:");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("<a ");
    expect(html).toContain("Hello");
  });
});
