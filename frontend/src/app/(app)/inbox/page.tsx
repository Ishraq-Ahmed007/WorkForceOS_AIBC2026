"use client";

// PromiseDesk: paste a client message, see the promises in it next to the exact words, check
// each date against the team's skills and free hours, then record what the client accepted.
// Confirming a promise creates its task; a person still chooses who does the work.

import Link from "next/link";
import { useState } from "react";

import { ChangeRelay } from "@/components/change-relay";
import {
  AlertIcon, ArrowIcon, CalendarIcon, CheckCircleIcon, CheckIcon, ClockIcon, InboxIcon, PlusIcon, UserIcon,
} from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import {
  AiBadge, Badge, Button, Card, EmptyState, ErrorState, Field, LoadingState, Notice, Page, PageHeader, controlClass, cx, inputClass,
} from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { calendarDate, timeAgo } from "@/lib/dates";
import type { ClientRequest, Commitment, EmployeeSummary, PromiseClient } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const EXAMPLE = "Can you deliver a Bangla product demo and train our staff by Thursday?";

/** on track = the date works · conflict = the team can't make it · ask = a fact is missing · done / declined = decided */
type Outlook = "ok" | "conflict" | "ask" | "done" | "declined";

function outlook(c: Commitment): Outlook {
  if (c.status === "confirmed") return "done";
  if (c.status === "declined") return "declined";
  if (!c.conflict_reason) return "ok";
  return c.feasible_date ? "conflict" : "ask";
}

const MARK: Record<Outlook, string> = {
  ok: "bg-ok-soft text-ok-ink decoration-ok",
  done: "bg-ok-soft text-ok-ink decoration-ok",
  conflict: "bg-warn-soft text-warn-ink decoration-warn",
  ask: "bg-warn-soft text-warn-ink decoration-warn",
  declined: "bg-surface-3 text-fg-3 decoration-fg-3",
};

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : String(err);
}

export default function InboxPage() {
  const { me, can } = useSession();
  const allowed = can("promises.manage");
  const canAddClients = can("clients.manage");
  const requests = useApi<ClientRequest[]>(allowed ? "/api/promisedesk/requests" : null);
  const clients = useApi<PromiseClient[]>(allowed && canAddClients ? "/api/promisedesk/clients" : null);
  const people = useApi<EmployeeSummary[]>(allowed ? "/api/employees" : null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);

  if (me && !allowed) {
    return (
      <Page>
        <PageHeader title="Inbox" />
        <Card>
          <EmptyState icon={<InboxIcon />} title="You can't open the Inbox">
            It holds client messages and promised dates. Ask a workspace admin for the promises permission.
          </EmptyState>
        </Card>
      </Page>
    );
  }

  const list = requests.data ?? [];
  const selected = list.find((r) => r.id === chosen) ?? list[0];
  const showForm = canAddClients && (writing || (requests.data !== null && list.length === 0));

  return (
    <Page>
      <PageHeader title="Inbox" subtitle="Paste a client's message to see what it asks for, and which dates your team can keep.">
        {canAddClients && !showForm && requests.data && (
          <Button icon={<PlusIcon />} onClick={() => setWriting(true)}>Paste a message</Button>
        )}
      </PageHeader>

      {showForm && (
        <NewMessage
          clients={clients.data ?? []}
          onCancel={list.length > 0 ? () => setWriting(false) : undefined}
          onSaved={(request) => {
            setChosen(request.id);
            setWriting(false);
            requests.reload();
            clients.reload();
          }}
        />
      )}

      {requests.error ? (
        <ErrorState error={requests.error} />
      ) : !requests.data ? (
        <LoadingState rows={2} />
      ) : list.length === 0 ? (
        !canAddClients && (
          <Card>
            <EmptyState icon={<InboxIcon />} title="No client messages yet">
              Someone who manages clients can paste the first one.
            </EmptyState>
          </Card>
        )
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
          <RequestList requests={list} selectedId={selected?.id} onSelect={setChosen} />
          {selected && (
            <RequestDetail
              key={selected.id}
              request={selected}
              people={people.data ?? []}
              onChanged={() => { requests.reload(); people.reload(); }}
            />
          )}
        </div>
      )}
    </Page>
  );
}

// ------------------------------------------------------------------ paste a message
function NewMessage({ clients, onSaved, onCancel }: {
  clients: PromiseClient[];
  onSaved: (request: ClientRequest) => void;
  onCancel?: () => void;
}) {
  const toast = useToast();
  const { me } = useSession();
  const [client, setClient] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // a client added by a try that failed later is reused, not added twice
  const [added, setAdded] = useState<PromiseClient | null>(null);
  const name = client.trim();
  const known = [...clients, ...(added ? [added] : [])].find((c) => c.name.toLowerCase() === name.toLowerCase());

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const owner = known ?? await apiPost<PromiseClient>("/api/promisedesk/clients", { name });
      if (!known) setAdded(owner);
      const request = await apiPost<ClientRequest>("/api/promisedesk/requests", {
        client_id: owner.id, body, subject: subject.trim(),
      });
      const found = request.commitments.length;
      toast({
        title: found === 0 ? "Message saved" : `${found} ${found === 1 ? "promise" : "promises"} found`,
        description: request.fallback_reason ?? (found === 0 ? "Nothing in it looked like a request for work." : "Check the dates before you reply."),
        tone: found === 0 ? "info" : "ok",
      });
      onSaved(request);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <Card title="Paste a client message" icon={<InboxIcon />} className="aa-pop mb-6">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Field label="Client" hint={name.length >= 2 && !known ? "New client: it will be added." : undefined}>
          <input className={inputClass} list="promise-clients" value={client} onChange={(e) => setClient(e.target.value)}
                 required minLength={2} maxLength={120} placeholder="e.g. Riverstone" autoComplete="off" autoFocus />
          <datalist id="promise-clients">
            {clients.map((c) => <option key={c.id} value={c.name} />)}
          </datalist>
        </Field>
        <Field label="Subject" optional>
          <input className={inputClass} value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={200}
                 placeholder="e.g. Product launch" />
        </Field>
        <Field label="Message" className="sm:col-span-2" hint={
          "From email, WhatsApp or anywhere else, in English or Bangla. It is kept exactly as written."
          + (me?.ai?.active_provider === "gemini"
            ? " It is also sent to Google Gemini to be read; email addresses and phone numbers are hidden first." : "")
        }>
          <textarea className={inputClass} rows={4} value={body} onChange={(e) => setBody(e.target.value)} required
                    minLength={10} maxLength={20000} placeholder={EXAMPLE} />
        </Field>
        {error && <Notice tone="bad" className="sm:col-span-2">{error}</Notice>}
        {busy && me?.ai?.mode === "llm" && (
          <Notice tone="ai" role="status" className="sm:col-span-2">
            {me.ai.active_provider === "gemini"
              ? "Gemini is reading the message."
              : "The local AI is reading the message on this computer. The first one can take up to a minute."}
          </Notice>
        )}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <Button type="submit" loading={busy} disabled={name.length < 2 || body.trim().length < 10}>
            {busy ? "Checking…" : "Find the promises"}
          </Button>
          {body === "" && <Button variant="secondary" onClick={() => setBody(EXAMPLE)}>Use the example</Button>}
          {onCancel && <Button variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>}
        </div>
      </form>
    </Card>
  );
}

// ------------------------------------------------------------------ the list
function RequestList({ requests, selectedId, onSelect }: {
  requests: ClientRequest[];
  selectedId?: number;
  onSelect: (id: number) => void;
}) {
  return (
    <nav aria-label="Client messages">
      <ul className="max-h-72 space-y-2 overflow-y-auto p-0.5 lg:max-h-[70vh]">
        {requests.map((r) => {
          const active = r.id === selectedId;
          const open = r.commitments.filter((c) => c.status === "draft").length;
          return (
            <li key={r.id}>
              <button
                type="button"
                onClick={() => onSelect(r.id)}
                aria-current={active ? "true" : undefined}
                className={cx(
                  "w-full rounded-xl border px-3.5 py-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-brand",
                  active ? "border-brand-line bg-brand-soft" : "border-line bg-surface hover:border-line-strong",
                )}
              >
                <span className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-sm font-semibold text-fg">{r.client_name}</span>
                  <span className="shrink-0 text-xs text-fg-3">{timeAgo(r.received_at)}</span>
                </span>
                <span className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-fg-3">{r.subject || r.body}</span>
                <span className="mt-1.5 block text-xs font-medium">
                  {r.commitments.length === 0 ? <span className="text-fg-3">Nothing to promise</span>
                    : open > 0 ? <span className="text-warn-ink">{open} to decide</span>
                    : <span className="text-ok-ink">All decided</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

// ------------------------------------------------------------------ one message and its promises
/** The original message, with the words behind each promise highlighted and numbered. */
function MarkedMessage({ request }: { request: ClientRequest }) {
  // The server counts characters, not UTF-16 units, so emoji before a phrase don't shift the highlight.
  const chars = Array.from(request.body);
  const parts: React.ReactNode[] = [];
  let at = 0;
  request.commitments.forEach((c, i) => {
    if (c.source_start < at) return;
    parts.push(chars.slice(at, c.source_start).join(""));
    parts.push(
      <mark key={c.id} className={cx("rounded px-1 py-0.5 underline decoration-2 underline-offset-4", MARK[outlook(c)])}>
        {chars.slice(c.source_start, c.source_end).join("")}
        <sup className="ml-0.5 text-[11px] font-semibold"><span className="sr-only">promise </span>{i + 1}</sup>
      </mark>,
    );
    at = c.source_end;
  });
  parts.push(chars.slice(at).join(""));
  return <p className="whitespace-pre-wrap break-words text-base leading-8 text-fg">{parts}</p>;
}

function RequestDetail({ request, people, onChanged }: {
  request: ClientRequest;
  people: EmployeeSummary[];
  onChanged: () => void;
}) {
  return (
    <div className="min-w-0 space-y-4">
      <Card
        title={request.subject || `Message from ${request.client_name}`}
        description={`${request.client_name} · ${timeAgo(request.received_at)}`}
        icon={<InboxIcon />}
        action={request.project_id !== null ? (
          <Link href={`/projects/${request.project_id}`} transitionTypes={["nav-forward"]}
                className="inline-flex shrink-0 items-center gap-1 rounded-md text-sm font-medium text-brand-ink hover:underline focus-visible:outline-2 focus-visible:outline-brand">
            Open project <ArrowIcon className="h-3.5 w-3.5" />
          </Link>
        ) : undefined}
      >
        <MarkedMessage request={request} />
        <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-fg-3">
          {request.ai_model ? (
            <>
              <AiBadge title={`Read by ${request.ai_model}`}>{request.ai_model.startsWith("gemini") ? "Gemini AI" : "Local AI"}</AiBadge>
              Found by AI, checked by code. The highlighted words are the client&apos;s own.
            </>
          ) : (
            "Found by built-in rules. The highlighted words are the client's own."
          )}
        </p>
      </Card>
      {request.fallback_reason && <Notice tone="info">{request.fallback_reason}</Notice>}
      {request.commitments.length === 0 ? (
        <Card>
          <EmptyState icon={<InboxIcon />} title="No promises found">
            Nothing in this message looked like a request for work. You can still create a project by hand.
          </EmptyState>
        </Card>
      ) : (
        <ol className="aa-stagger space-y-4">
          {request.commitments.map((c, i) => (
            <li key={c.id} style={{ "--i": i } as React.CSSProperties}>
              <PromiseCard
                promise={c}
                number={i + 1}
                received={request.received_at.slice(0, 10)}
                movedFrom={request.changes.filter((x) => x.status === "applied").flatMap((x) => x.items).find((x) => x.commitment_id === c.id)?.old_date}
                projectId={request.project_id}
                person={people.find((p) => p.id === c.owner_employee_id)?.name}
                onChanged={onChanged}
              />
            </li>
          ))}
        </ol>
      )}
      <ChangeRelay request={request} onChanged={onChanged} />
    </div>
  );
}

function StatusBadge({ state }: { state: Outlook }) {
  if (state === "done") return <Badge tone="green" dot>Agreed</Badge>;
  if (state === "ok") return <Badge tone="green" dot>Date works</Badge>;
  if (state === "conflict") return <Badge tone="amber" dot>Date conflict</Badge>;
  if (state === "ask") return <Badge tone="amber" dot>Needs an answer</Badge>;
  return <Badge>Declined</Badge>;
}

function Fact({ icon, label, children, strong }: {
  icon: React.ReactNode; label: string; children: React.ReactNode; strong?: "ok" | "warn";
}) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-1.5 text-xs text-fg-3">{icon}{label}</dt>
      <dd className={cx("mt-0.5 text-sm font-medium", strong === "warn" ? "text-warn-ink" : strong === "ok" ? "text-ok-ink" : "text-fg")}>
        {children}
      </dd>
    </div>
  );
}

function PromiseCard({ promise: c, number, received, movedFrom, projectId, person, onChanged }: {
  promise: Commitment;
  number: number;
  received: string;
  /** The day it was agreed for before the client's latest change. */
  movedFrom?: string;
  projectId: number | null;
  person?: string;
  onChanged: () => void;
}) {
  const toast = useToast();
  const state = outlook(c);
  const [date, setDate] = useState(c.feasible_date ?? c.requested_date ?? "");
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const tooEarly = date !== "" && c.feasible_date !== null && date < c.feasible_date;
  const smallIcon = "h-3.5 w-3.5";

  async function decide(path: "confirm" | "decline", body: unknown, message: { title: string; description?: string }) {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/api/promisedesk/commitments/${c.id}/${path}`, body);
      toast(message);
      onChanged();
    } catch (err) {
      setError(errorText(err));
      if (err instanceof ApiError && err.status === 409) onChanged(); // someone else decided first: show it
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label={`Promise ${number}: ${c.title}`}
      className={cx("rounded-2xl border bg-surface p-5 shadow-card",
        state === "conflict" || state === "ask" ? "border-warn-line" : "border-line")}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold tracking-tight text-fg">
          <span className="mr-1.5 text-fg-3">{number}.</span>{c.title}
        </h2>
        <StatusBadge state={state} />
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
        <Fact icon={<CalendarIcon className={smallIcon} />} label="Client asked for">
          {c.requested_date ? calendarDate(c.requested_date) : "No date given"}
        </Fact>
        {state === "done" && c.agreed_date ? (
          <Fact icon={<CheckCircleIcon className={smallIcon} />} label="Agreed with the client" strong="ok">
            {calendarDate(c.agreed_date)}
            {movedFrom && <span className="block text-xs font-normal text-fg-3">Moved from {calendarDate(movedFrom)}</span>}
          </Fact>
        ) : (
          <Fact icon={<ClockIcon className={smallIcon} />} label="Earliest realistic" strong={state === "ok" ? "ok" : state === "conflict" ? "warn" : undefined}>
            {c.feasible_date ? (state === "ok" ? "Can be done by then" : calendarDate(c.feasible_date)) : "Not known yet"}
          </Fact>
        )}
        <Fact icon={<UserIcon className={smallIcon} />} label="Could do it">{person ?? "Nobody found yet"}</Fact>
      </dl>

      {c.conflict_reason && state !== "done" && (
        <p className={cx("mt-4 flex gap-2 rounded-xl px-3 py-2.5 text-sm", state === "declined" ? "bg-surface-2 text-fg-2" : "bg-warn-soft text-warn-ink")}>
          {state !== "declined" && <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />}
          <span>{c.conflict_reason}</span>
        </p>
      )}

      <details className="mt-3 text-sm text-fg-3">
        <summary className="w-fit cursor-pointer rounded text-xs font-medium hover:text-fg focus-visible:outline-2 focus-visible:outline-brand">How this was worked out</summary>
        <p className="mt-1.5 leading-relaxed first-letter:uppercase">{c.explanation}</p>
        <p className="mt-1 text-xs">
          Estimated {c.estimated_hours} hours{c.needed_skills.length > 0 && ` · needs ${c.needed_skills.join(", ")}`}
        </p>
      </details>

      {state === "done" && projectId !== null && (
        <p className="mt-4 flex flex-wrap items-center gap-x-2 border-t border-line pt-4 text-sm text-fg-2">
          <CheckIcon className="h-4 w-4 text-ok" />
          A task was created with suggested people.
          <Link href={`/projects/${projectId}`} transitionTypes={["nav-forward"]}
                className="rounded font-medium text-brand-ink hover:underline focus-visible:outline-2 focus-visible:outline-brand">Choose who does it</Link>
        </p>
      )}

      {c.status === "draft" && (declining ? (
        <form
          className="mt-4 flex flex-wrap items-end gap-2 border-t border-line pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            void decide("decline", { reason: reason.trim() }, { title: "Promise declined", description: "No task was created." });
          }}
        >
          <label className="min-w-0 flex-1 basis-60 text-sm font-medium text-fg-2">
            Why can&apos;t you promise this?
            <input className={cx(controlClass, "mt-1.5 block w-full")} value={reason} onChange={(e) => setReason(e.target.value)}
                   required minLength={3} maxLength={500} autoFocus />
          </label>
          <Button type="submit" variant="danger" loading={busy} disabled={reason.trim().length < 3}>Decline</Button>
          <Button variant="ghost" onClick={() => setDeclining(false)} disabled={busy}>Back</Button>
        </form>
      ) : (
        <form
          className="mt-4 border-t border-line pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            void decide("confirm", { agreed_date: date }, {
              title: `Agreed: ${calendarDate(date)}`, description: "A task was created with suggested people.",
            });
          }}
        >
          <div className="flex flex-wrap items-end gap-2">
            <label className="text-sm font-medium text-fg-2">
              Date the client accepted
              <input type="date" className={cx(controlClass, "mt-1.5 block")} value={date} min={received}
                     onChange={(e) => setDate(e.target.value)} required />
            </label>
            <Button type="submit" icon={<CheckIcon />} loading={busy} disabled={!date}>Confirm date</Button>
            <Button variant="ghost" onClick={() => setDeclining(true)} disabled={busy}>Decline</Button>
          </div>
          {tooEarly && (
            <p className="mt-2 text-sm text-warn-ink">
              That&apos;s earlier than the team can realistically finish ({calendarDate(c.feasible_date!)}). You can still confirm it.
            </p>
          )}
        </form>
      ))}
      {error && <Notice tone="bad" className="mt-3">{error}</Notice>}
    </section>
  );
}
