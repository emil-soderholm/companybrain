// Renderöi vastauksen Markdownin ja lisää painikkeet vain tunnetuille viitteille.
import { memo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type MarkdownNode = {
  type: string;
  value?: string;
  children?: MarkdownNode[];
  url?: string;
  data?: { hProperties: { dataAskCitation: number } };
};

// Muuttaa tunnetut tekstiviitteet painikkeiksi koskematta koodiin tai Markdown-linkkeihin.
function linkCitations(node: MarkdownNode, indices: ReadonlySet<number>) {
  if (!node.children || ["link", "linkReference", "code", "inlineCode"].includes(node.type)) return;

  node.children = node.children.flatMap((child): MarkdownNode[] => {
    if (child.type !== "text" || !child.value) {
      linkCitations(child, indices);
      return [child];
    }

    return child.value.split(/(\[\d+\])/g).filter(Boolean).map((value) => {
      const index = Number(/^\[(\d+)\]$/.exec(value)?.[1]);
      return indices.has(index)
        ? {
          type: "link",
          url: `#source-${index}`,
          data: { hProperties: { dataAskCitation: index } },
          children: [{ type: "text", value }],
        }
        : { type: "text", value };
    });
  });
}

// Memoisointi pitää avauspainikkeen samana, kun lähdepaneeli avautuu ja sulkeutuu.
const AskMarkdown = memo(function AskMarkdown({ body, extractive, indices, onCite }: {
  body: string;
  extractive: boolean;
  indices: ReadonlySet<number>;
  onCite: (index: number, trigger: HTMLButtonElement) => void;
}) {
  // Extractive-vastauksessa yksi rivinvaihto erottaa lähdelohkot.
  const markdown = extractive ? body.replace(/\r?\n/g, "\n\n") : body;

  return (
    <div className="space-y-3 wrap-anywhere text-base leading-7 text-slate-800 [&_p]:whitespace-pre-line [&_p+p]:mt-4
      [&_h1]:text-lg [&_h2]:text-base [&_h1]:font-semibold [&_h2]:font-semibold [&_h3]:font-semibold
      [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-5 [&_ol]:pl-5
      [&_blockquote]:border-l-2 [&_blockquote]:border-stone-300 [&_blockquote]:pl-4
      [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:bg-stone-100 [&_pre]:p-3
      [&_th]:border [&_td]:border [&_th]:border-stone-300 [&_td]:border-stone-300 [&_th]:p-2 [&_td]:p-2">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm, () => (tree: MarkdownNode) => linkCitations(tree, indices)]}
        components={{
          h1: ({ children }) => <h2>{children}</h2>,
          h2: ({ children }) => <h3>{children}</h3>,
          img: ({ alt }) => alt ? <span>{alt}</span> : null,
          table: ({ children }) => (
            <div className="overflow-x-auto" role="region" aria-label="Answer table" tabIndex={0}>
              <table className="w-full border-collapse text-left">{children}</table>
            </div>
          ),
          a: ({ node, children }) => {
            const index = node?.properties.dataAskCitation;
            return typeof index === "number" && indices.has(index) ? (
              <button
                type="button"
                aria-label={`Open source ${index}`}
                onClick={(event) => onCite(index, event.currentTarget)}
                className="font-semibold text-blue-700 underline underline-offset-2 hover:text-blue-800"
              >
                {children}
              </button>
            ) : <span>{children}</span>;
          },
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
});

export default AskMarkdown;
