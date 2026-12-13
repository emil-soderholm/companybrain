// Hakee julkaistut tukiohjeet ja näyttää valitun oppaan.
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, getGuideDetails, searchGuides } from "../api/client";
import type { GuideDetails, GuideSummary } from "../api/types";
import GuideMarkdown from "../components/GuideMarkdown";

type SearchState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "complete"; items: GuideSummary[] };

type ReaderState =
  | { status: "loading"; guideRef: string }
  | { status: "error"; guideRef: string; message: string }
  | { status: "complete"; guide: GuideDetails };

export default function SupportGuides() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchState>({ status: "idle" });
  const [reader, setReader] = useState<ReaderState | null>(null);
  const searchRequest = useRef<AbortController | null>(null);
  const guideRequest = useRef<AbortController | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const guideDialog = useRef<HTMLDialogElement>(null);
  const guideHeading = useRef<HTMLHeadingElement>(null);
  const guideTrigger = useRef<HTMLButtonElement | null>(null);
  const pointerStartedOnBackdrop = useRef(false);
  const trimmedQuery = query.trim();
  const guideOpen = reader !== null;
  const selectedGuideRef = reader?.status === "complete" ? reader.guide.guide_id : reader?.guideRef;

  // Avaa sivupaneelin, lukitsee taustan vierityksen ja kohdistaa otsikkoon.
  useLayoutEffect(() => {
    const dialog = guideDialog.current;
    if (!guideOpen || !dialog) return;

    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    root.style.overflow = "hidden";
    dialog.showModal();
    guideHeading.current?.focus({ preventScroll: true });

    return () => {
      dialog.close();
      root.style.overflow = previousOverflow;
    };
  }, [guideOpen]);

  // Keskeyttää keskeneräiset API-pyynnöt sivulta poistuttaessa.
  useEffect(() => {
    return () => {
      searchRequest.current?.abort();
      searchRequest.current = null;
      guideRequest.current?.abort();
      guideRequest.current = null;
    };
  }, []);

  // Peruuttaa ohjepyynnön ja palauttaa kohdistuksen avauspainikkeeseen.
  function closeGuide() {
    guideRequest.current?.abort();
    guideRequest.current = null;
    guideDialog.current?.close();
    (guideTrigger.current ?? searchInput.current)?.focus({ preventScroll: true });
    guideTrigger.current = null;
    pointerStartedOnBackdrop.current = false;
    setReader(null);
  }

  // Haku alkaa lomakkeen lähetyksestä. Uusi hakusana peruuttaa edellisen pyynnön.
  async function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!trimmedQuery) return;

    searchRequest.current?.abort();
    const request = new AbortController();
    searchRequest.current = request;
    setQuery(trimmedQuery);
    setResults({ status: "loading" });

    try {
      const { items } = await searchGuides(trimmedQuery, request.signal);
      if (searchRequest.current === request) setResults({ status: "complete", items });
    } catch (error) {
      if (searchRequest.current === request) {
        setResults({ status: "error", message: error instanceof ApiError ? error.message : "Please try again." });
      }
    } finally {
      if (searchRequest.current === request) searchRequest.current = null;
    }
  }

  // Avaa uuden ohjeen lukijaan ja ohittaa edellisen pyynnön vastauksen.
  async function viewGuide(guideRef: string) {
    guideRequest.current?.abort();
    const request = new AbortController();
    guideRequest.current = request;
    setReader({ status: "loading", guideRef });
    const dialog = guideDialog.current;
    if (dialog?.open) {
      dialog.scrollTop = 0;
      guideHeading.current?.focus({ preventScroll: true });
    }

    try {
      const guide = await getGuideDetails(guideRef, request.signal);
      if (guideRequest.current === request) setReader({ status: "complete", guide });
    } catch (error) {
      if (guideRequest.current === request) {
        setReader({ status: "error", guideRef, message: error instanceof ApiError ? error.message : "Please try again." });
      }
    } finally {
      if (guideRequest.current === request) guideRequest.current = null;
    }
  }

  return (
    <div className="@container">
      <h1 className="text-2xl font-bold text-slate-900">Support guides</h1>
      <p className="mt-2 text-sm text-slate-600">
        Look up published support guides by keyword or guide ID.
      </p>

      <form className="mt-6" onSubmit={submitSearch}>
        <label htmlFor="guide-search" className="block text-sm font-medium text-slate-900">
          Search guides
        </label>
        <div className="mt-2 grid gap-2 @xs:grid-cols-[minmax(0,1fr)_auto]">
          <input
            id="guide-search"
            ref={searchInput}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. loan"
            className="w-full min-w-0 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <button
            type="submit"
            disabled={!trimmedQuery}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition enabled:hover:bg-slate-800 disabled:opacity-50"
          >
            Search
          </button>
        </div>
      </form>

      <div
        role="status"
        className="mt-6 wrap-anywhere rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-slate-600"
      >
        {results.status === "idle" && "Enter a search term to find a support guide."}
        {results.status === "loading" && "Searching for guides…"}
        {results.status === "error" && `Could not search guides. ${results.message}`}
        {results.status === "complete" && (
          results.items.length === 0
            ? "No matching guides found. Try a different keyword or guide ID."
            : `${results.items.length} matching ${results.items.length === 1 ? "guide" : "guides"} found.`
        )}
      </div>

      {results.status === "complete" && results.items.length > 0 && (
        <ul aria-label="Matching guides" className="mt-4 grid auto-rows-fr gap-4 @2xl:grid-cols-2">
          {results.items.map((guide) => (
            <li
              key={`${guide.guide_id}-${guide.version}`}
              className="flex min-w-0 flex-col gap-4 wrap-anywhere rounded-lg border border-stone-200 bg-white p-4"
            >
              <h2 className="font-semibold text-slate-900">{guide.title}</h2>
              <dl className="grid gap-3 text-sm text-slate-900 @sm:grid-cols-2">
                <div>
                  <dt className="text-slate-600">Guide ID</dt>
                  <dd>{guide.guide_id}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Version</dt>
                  <dd>{guide.version}</dd>
                </div>
              </dl>
              <button
                type="button"
                aria-label={`View guide ${guide.guide_id}: ${guide.title}`}
                aria-haspopup="dialog"
                aria-expanded={selectedGuideRef === guide.guide_id}
                aria-controls={selectedGuideRef === guide.guide_id ? "guide-details" : undefined}
                onClick={(event) => {
                  guideTrigger.current = event.currentTarget;
                  void viewGuide(guide.guide_id);
                }}
                className="mt-auto self-start rounded-md border border-stone-300 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-stone-50"
              >
                View guide
              </button>
            </li>
          ))}
        </ul>
      )}

      {reader && (
        <dialog
          id="guide-details"
          ref={guideDialog}
          aria-labelledby="guide-details-heading"
          onCancel={(event) => {
            event.preventDefault();
            closeGuide();
          }}
          onPointerDown={(event) => {
            pointerStartedOnBackdrop.current =
              event.target === event.currentTarget &&
              event.clientX < event.currentTarget.getBoundingClientRect().left;
          }}
          onClick={(event) => {
            if (pointerStartedOnBackdrop.current && event.target === event.currentTarget) closeGuide();
            pointerStartedOnBackdrop.current = false;
          }}
          className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-[760px] overflow-y-auto overscroll-contain wrap-anywhere border-l border-stone-200 bg-stone-50 p-0 text-slate-900 shadow-xl backdrop:bg-slate-900/25"
        >
          <div className="@container min-h-full p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2
                id="guide-details-heading"
                ref={guideHeading}
                tabIndex={-1}
                className="min-w-0 text-lg font-semibold text-slate-900"
              >
                Guide details
              </h2>
              <button
                type="button"
                onClick={closeGuide}
                className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 hover:bg-stone-100"
              >
                Close details
              </button>
            </div>
            <div role="status" className="text-sm text-slate-600">
              {reader.status === "loading" && <p className="mt-6">Loading guide…</p>}
              {reader.status === "complete" && <span className="sr-only">{reader.guide.title} loaded.</span>}
            </div>
            {reader.status === "error" && (
              <div className="mt-6 rounded-md border border-stone-200 bg-white p-3 text-sm">
                <p role="alert">Could not load guide. {reader.message}</p>
                <button
                  type="button"
                  className="mt-2 font-medium underline underline-offset-2"
                  onClick={() => void viewGuide(reader.guideRef)}
                >
                  Try again
                </button>
              </div>
            )}
            {reader.status === "complete" && (
              <article className="mt-4">
                <p className="mb-4 border-b border-stone-200 pb-3 text-sm text-slate-600">
                  {reader.guide.guide_id} · <span className="capitalize">{reader.guide.status}</span> · v{reader.guide.version}
                </p>
                <GuideMarkdown key={reader.guide.filename_slug} body={reader.guide.body_markdown} onViewGuide={viewGuide} />
              </article>
            )}
          </div>
        </dialog>
      )}
    </div>
  );
}
