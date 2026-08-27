import DOMPurify from "dompurify";
import { Marked } from "marked";

const marked = new Marked({
  breaks: true,
  gfm: false,
  renderer: {
    html() {
      return "";
    },
    image() {
      return "";
    },
  },
});

const ALLOWED_TAGS = new Set(["p", "br", "strong", "em", "ul", "ol", "li", "a"]);
const SAFE_HREF = /^(?:https?|mailto):/i;

function sanitizeTree(html: string): string {
  const template = document.createElement("template");
  template.innerHTML = html;
  const walk = (root: ParentNode) => {
    for (const node of [...root.childNodes]) {
      if (node.nodeType !== Node.ELEMENT_NODE) continue;
      const el = node as Element;
      if (!ALLOWED_TAGS.has(el.tagName.toLowerCase())) {
        const children = [...el.childNodes];
        el.replaceWith(...children);
        children.forEach((child) => {
          if (child.parentNode) walk(child.parentNode);
        });
        continue;
      }
      for (const attr of [...el.attributes]) {
        if (attr.name === "href" && SAFE_HREF.test(attr.value)) continue;
        el.removeAttribute(attr.name);
      }
      walk(el);
    }
  };
  walk(template.content);
  return template.innerHTML;
}

/** Turn a markdown subset into sanitized HTML. Unknown tags and javascript: links drop out. */
export function renderMarkdown(source: string): string {
  const html = marked.parse(source, { async: false }) as string;
  const purified = DOMPurify.sanitize(html, {
    ALLOWED_TAGS: [...ALLOWED_TAGS],
    ALLOWED_ATTR: ["href"],
  });
  return sanitizeTree(purified);
}
