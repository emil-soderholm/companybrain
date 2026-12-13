// Lähettää kysymyksen ja näyttää viimeisimmän lähteistetyn vastauksen.
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ApiError, askCompanyBrain } from "../api/client";
import { citationTarget, type CitationTarget } from "../api/askSources";
import type { AskResponse } from "../api/askTypes";
import AskMarkdown from "../components/AskMarkdown";
import AskSourceDetails from "../components/AskSourceDetails";

export type AskResult = { question: string; response: AskResponse };

type AskProps = {
  result: AskResult | null;
  onResult: (result: AskResult | null) => void;
};

type RequestState = { status: "idle" | "loading" | "cancelled" } | { status: "error"; message: string };

export default function Ask({ result, onResult }: AskProps) {
  const [query, setQuery] = useState(result?.question ?? "");
  const [state, setState] = useState<RequestState>({ status: "idle" });
  const [source, setSource] = useState<{ target: CitationTarget; trigger: HTMLButtonElement } | null>(null);
  const activeRequest = useRef<AbortController | null>(null);
  const questionInput = useRef<HTMLTextAreaElement>(null);
  const question = query.trim();
  const tooLong = [...question].length > 1000;
  const response = result?.response;
  // Vain tarkistetut viitteet saavat avauspainikkeen tekstissä ja lähdelistassa.
  const { targets, indices } = useMemo(() => {
    const targets = new Map<number, CitationTarget>();
    response?.citations.forEach((citation) => {
      const target = citationTarget(citation);
      if (target) targets.set(citation.index, target);
    });
    return { targets, indices: new Set(targets.keys()) };
  }, [response]);

  // Keskeyttää keskeneräisen kysymyksen näkymästä poistuttaessa.
  useEffect(() => () => {
    activeRequest.current?.abort();
    activeRequest.current = null;
  }, []);

  // Uusi kysymys korvaa aiemman ja vain aktiivinen pyyntö voi päivittää vastauksen.
  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question || tooLong) return;

    activeRequest.current?.abort();
    const request = new AbortController();
    activeRequest.current = request;
    setQuery(question);
    onResult(null);
    setState({ status: "loading" });

    try {
      const answer = await askCompanyBrain({ question }, request.signal);
      if (activeRequest.current === request) {
        onResult({ question, response: answer });
        setState({ status: "idle" });
      }
    } catch (error) {
      if (activeRequest.current === request) {
        setState({ status: "error", message: error instanceof ApiError ? error.message : "Please try again." });
      }
    } finally {
      if (activeRequest.current === request) activeRequest.current = null;
    }
  }

  function cancelQuestion() {
    activeRequest.current?.abort();
    activeRequest.current = null;
    setState({ status: "cancelled" });
    questionInput.current?.focus();
  }

  const openCitation = useCallback((index: number, trigger: HTMLButtonElement) => {
    const target = targets.get(index);
    if (target) setSource({ target, trigger });
  }, [targets]);

  return (
    <div className="@container">
      <h1 className="text-2xl font-bold text-slate-900">Ask Company Brain</h1>
      <p className="mt-2 text-sm text-slate-600">Ask a support question and check the sources behind the answer.</p>

      <form className="mt-6" onSubmit={submitQuestion}>
        <label htmlFor="ask-question" className="block text-sm font-medium text-slate-900">Question</label>
        <textarea
          id="ask-question"
          ref={questionInput}
          rows={4}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="e.g. What should I check before offering a loan laptop?"
          aria-invalid={tooLong || undefined}
          aria-describedby={tooLong ? "ask-question-limit" : undefined}
          className="mt-2 w-full min-w-0 resize-y rounded-md border border-stone-300 bg-white px-3 py-2 text-sm text-slate-900"
        />
        {tooLong && <p id="ask-question-limit" className="mt-1 text-sm text-slate-600">Use at most 1,000 characters.</p>}
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={!question || tooLong || state.status === "loading"}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition enabled:hover:bg-slate-800 disabled:opacity-50"
          >
            Ask
          </button>
          {state.status === "loading" && (
            <button type="button" onClick={cancelQuestion} className="rounded-md border border-stone-300 px-4 py-2 text-sm font-medium hover:bg-stone-100">
              Cancel
            </button>
          )}
        </div>
      </form>

      {state.status === "error" && (
        <p role="alert" className="mt-6 wrap-anywhere rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-slate-600">
          Could not get an answer. {state.message}
        </p>
      )}
      {!response && state.status !== "error" && (
        <p role="status" className="mt-6 rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-slate-600">
          {state.status === "loading" ? "Looking up sources and preparing an answer…"
            : state.status === "cancelled" ? "Question cancelled." : "Enter a question to get started."}
        </p>
      )}
      {response && (
        <section aria-labelledby="ask-answer" className="mt-6 rounded-lg border border-stone-200 bg-stone-50 p-4 sm:p-5">
          <h2 id="ask-answer" className="font-semibold text-slate-900">
            {response.provider === "none" && response.citations.length === 0 ? "Insufficient evidence" : "Answer"}
          </h2>
          <div className="mt-3">
            {response.answer.trim() ? (
              <AskMarkdown
                body={response.answer}
                extractive={response.provider === "extractive"}
                indices={indices}
                onCite={openCitation}
              />
            ) : <p className="text-sm text-slate-600">No answer was returned.</p>}
          </div>
        </section>
      )}
      {response && response.citations.length > 0 && (
        <section aria-labelledby="ask-sources" className="mt-6">
          <h2 id="ask-sources" className="font-semibold text-slate-900">Sources</h2>
          <ul className="mt-3 grid gap-3 @2xl:grid-cols-2">
            {response.citations.map((citation) => (
              <li key={citation.index} className="flex min-w-0 flex-col wrap-anywhere rounded-lg border border-stone-200 bg-white p-3 text-sm">
                <h3 className="font-medium">[{citation.index}] {citation.title}</h3>
                <p className="mt-1 text-xs text-slate-600">
                  {[citation.source_id, citation.section, citation.version && `v${citation.version}`, citation.status].filter(Boolean).join(" · ")}
                </p>
                <p className="mt-2 whitespace-pre-line text-slate-700">{citation.excerpt}</p>
                {targets.has(citation.index) && (
                  <div className="mt-auto pt-3">
                    <button
                      type="button"
                      aria-label={`Open source ${citation.index}: ${citation.title}`}
                    onClick={(event) => openCitation(citation.index, event.currentTarget)}
                      className="rounded-md border border-stone-300 px-3 py-2 font-medium hover:bg-stone-50"
                    >
                      Open source
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {source && (
        <AskSourceDetails
          source={source.target}
          trigger={source.trigger}
          onViewSource={(target) => setSource({ ...source, target })}
          onClose={() => setSource(null)}
        />
      )}
    </div>
  );
}
