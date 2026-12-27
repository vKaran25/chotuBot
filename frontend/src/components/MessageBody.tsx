import { memo } from "react";
import type { Root, RootContent } from "mdast";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Citation } from "../types";
import CitationList from "./CitationList";

function tableLineBreaks() {
  const visit = (node: Root | RootContent) => {
    if (node.type === "tableCell") {
      node.children.forEach((child, index) => {
        if (child.type === "html" && /^<br\s*\/?>$/i.test(child.value)) {
          node.children[index] = { type: "break" };
        }
      });
    } else if ("children" in node) {
      node.children.forEach(visit);
    }
  };
  return visit;
}

const PLUGINS = [remarkGfm, tableLineBreaks];
const LITERAL = /\$\$[\s\S]*?\$\$|(?<!\\)\$[^\n$]*?(?<!\\)\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\b[\w.]+(?:\[[^\]\n]*\])+|=\s*\[\s*[-+\d.,\s]+\]|\b(?:range|interval)\s+\[[^\]\n]+\]/gi;

function stripProseMarkers(text: string, numbers: Set<string>) {
  const protectedRanges = [...text.matchAll(LITERAL)].map((match) => [match.index, match.index + match[0].length]);
  const literalList = /^\s*\[\d+(?:\s*,\s*\d+)*\](?=\s+\S)/.exec(text);
  if (literalList) protectedRanges.push([0, literalList[0].length]);
  return text.replace(/[ \t]*(?<![\w\\!])\[(\d+)\]/g, (marker, number, offset: number) =>
    numbers.has(number) && !protectedRanges.some(([start, end]) => start < offset + marker.length && end > offset)
      ? "" : marker);
}

function stripCitationMarkers({ citations, originalText }: { citations: Citation[]; originalText: string }) {
  const numbers = new Set(citations.map((citation) => String(citation.n)));
  const visit = (node: Root | RootContent) => {
    if (node.type === "text") {
      const source = originalText.slice(node.position?.start.offset, node.position?.end.offset);
      // shortcut: keep mixed text with escaped numeric literals; use source-mapped edits if cosmetic marker removal is needed.
      if (/\\\[\d+\\?\]/.test(source)) return;
      node.value = stripProseMarkers(node.value, numbers);
    } else if ("children" in node && node.type !== "link" && node.type !== "linkReference") {
      node.children.forEach(visit);
    }
  };
  return visit;
}

const COMPONENTS = {
  // Remote images can disclose document content via their URL or track conversation opens.
  img: ({ alt }: { alt?: string }) => <span>{alt ? `[Image omitted: ${alt}]` : "[Image omitted]"}</span>,
  // Model output is untrusted: external links open in a new tab without access to this page.
  a: ({ node: _node, ...props }: { node?: unknown } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
  ),
  // Wide tables scroll instead of stretching the page.
  table: ({ node: _node, ...props }: { node?: unknown } & React.TableHTMLAttributes<HTMLTableElement>) => (
    <div className="md-table">
      <table {...props} />
    </div>
  ),
};

/**
 * Assistant text is rendered as Markdown. Raw HTML in the text is NOT rendered (react-markdown's default),
 * and unsafe URL schemes such as javascript: are removed by its default URL transform.
 * User text is shown literally by the caller and never goes through this component.
 */
function MessageBody({ text, citations }: { text: string; citations?: Citation[] }) {
  const sources = Array.isArray(citations) && citations.length ? citations : undefined;
  return (
    <>
      <div className="md">
        <Markdown
          remarkPlugins={sources ? [...PLUGINS, [stripCitationMarkers, { citations: sources, originalText: text }]] : PLUGINS}
          components={COMPONENTS}
        >
          {text}
        </Markdown>
      </div>
      {sources && <CitationList citations={sources} />}
    </>
  );
}

export default memo(MessageBody);
