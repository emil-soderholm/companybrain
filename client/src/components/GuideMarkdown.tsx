// Renderöi oppaan Markdownin ja ohjaa linkit turvalliseen kohteeseen.
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type GuideLink = { guideRef: string } | { externalUrl: string };
const linkStyle = "text-slate-900 underline underline-offset-2 hover:text-slate-600";

// Käyttää suhteellisesta Markdown-polusta vain hyväksyttyä tiedostonimeä.
function resolveLink(href: string): GuideLink | null {
  const internal = /^(?:(?:\.\.?|[a-z0-9][a-z0-9._-]*)\/)*([a-z0-9][a-z0-9._-]{0,124}\.md)$/i.exec(href);
  if (internal) return { guideRef: internal[1] };

  if (href.length > 2048 || !/^https?:\/\/[^\s\\]+$/i.test(href)) return null;
  const url = URL.parse(href);
  return url && !url.username && !url.password ? { externalUrl: url.href } : null;
}

export default function GuideMarkdown({ body, onViewGuide }: {
  body: string;
  onViewGuide: (guideRef: string) => void;
}) {
  const [linkFailed, setLinkFailed] = useState(false);

  // Electronin pääprosessi tarkistaa osoitteen ennen avaamista oletusselaimessa.
  async function openExternalLink(href: string) {
    setLinkFailed(false);
    try {
      if (!await window.companyBrainAPI?.openGuideLink(href)) setLinkFailed(true);
    } catch {
      setLinkFailed(true);
    }
  }

  return (
    <div className="space-y-4 wrap-anywhere text-sm leading-relaxed text-slate-700
      [&_h2]:text-xl [&_h3]:text-lg [&_h4]:text-base
      [&_h2]:font-semibold [&_h3]:font-semibold [&_h4]:font-semibold [&_h5]:font-semibold [&_h6]:font-semibold
      [&_h2]:text-slate-900 [&_h3]:text-slate-900 [&_h4]:text-slate-900
      [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5 [&_li]:my-1
      [&_blockquote]:border-l-2 [&_blockquote]:border-stone-300 [&_blockquote]:pl-4
      [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:bg-stone-100 [&_pre]:p-3
      [&_th]:border [&_th]:border-stone-300 [&_th]:bg-stone-100 [&_th]:p-2
      [&_td]:border [&_td]:border-stone-300 [&_td]:p-2">
      {linkFailed && <p role="alert">Could not open the link in your browser.</p>}
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => <h2>{children}</h2>,
          h2: ({ children }) => <h3>{children}</h3>,
          h3: ({ children }) => <h4>{children}</h4>,
          h4: ({ children }) => <h5>{children}</h5>,
          h5: ({ children }) => <h6>{children}</h6>,
          // Näyttää kuvasta vain tekstin, jotta oppaan avaaminen ei lataa etäkuvaa.
          img: ({ alt }) => alt ? <span>{alt}</span> : null,
          table: ({ children }) => (
            <div className="overflow-x-auto" role="region" aria-label="Guide table" tabIndex={0}>
              <table className="w-full border-collapse text-left">{children}</table>
            </div>
          ),
          a: ({ href, children }) => {
            const link = href ? resolveLink(href) : null;
            if (!link) return <span>{children}</span>;
            if ("guideRef" in link) return (
              <button type="button" className={linkStyle} onClick={() => onViewGuide(link.guideRef)}>
                {children}
              </button>
            );
            if (window.companyBrainAPI) return (
              <button type="button" className={linkStyle} onClick={() => void openExternalLink(link.externalUrl)}>
                {children}<span className="sr-only"> (opens in browser)</span>
              </button>
            );
            return (
              <a className={linkStyle} href={link.externalUrl} target="_blank" rel="noopener noreferrer">
                {children}<span className="sr-only"> (opens in a new tab)</span>
              </a>
            );
          },
        }}
      >
        {body}
      </ReactMarkdown>
    </div>
  );
}
