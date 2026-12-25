"use client";

// ChangeRelay: paste what the client wrote next, see which promise it moves and what stays,
// then apply or reject it. The preview changes nothing; a person can correct every day first.

import { useState } from "react";

import { AlertIcon, ArrowIcon, CalendarIcon, CheckCircleIcon, CheckIcon } from "@/components/icons";
import { RelayIcon } from "@/components/landing/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { AiBadge, Badge, Button, Card, Field, Notice, controlClass, cx, inputClass } from "@/components/ui";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { calendarDate, timeAgo } from "@/lib/dates";
import type { ClientChange, ClientRequest } from "@/lib/types";

const EXAMPLE = "Move only the training to Sunday.";

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : String(err);
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

export function ChangeRelay({ request, onChanged }: { request: ClientRequest; onChanged: () => void }) {
  const open = request.changes.find((c) => c.status === "proposed");
  const past = request.changes.filter((c) => c.status !== "proposed");
  if (!request.commitments.some((c) => c.status === "confirmed")) return null;
  return (
    <>
      {open ? <Preview key={open.id} change={open} onChanged={onChanged} /> : <NewChange request={request} onChanged={onChanged} />}
      {past.length > 0 && <PastChanges changes={past} />}
    </>
  );
}

// ------------------------------------------------------------------ paste the follow-up
function NewChange({ request, onChanged }: { request: ClientRequest; onChanged: () => void }) {
  const { me } = useSession();
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const gemini = me?.ai?.active_provider === "gemini";

  async function preview(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost<ClientChange>(`/api/promisedesk/requests/${request.id}/changes`, { body });
      setBody("");
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Did the client change something?" icon={<RelayIcon />}
          description="Paste their new message to see what would move and what stays. Nothing moves until you apply it.">
      <form onSubmit={preview}>
        <Field label={`What ${request.client_name} wrote`} hint={gemini
          ? "It is also sent to Google Gemini to be read; email addresses and phone numbers are hidden first." : undefined}>
          <textarea className={inputClass} rows={2} value={body} onChange={(e) => setBody(e.target.value)} required
                    minLength={3} maxLength={20000} placeholder={EXAMPLE} />
        </Field>
        {error && <Notice tone="bad" className="mt-3">{error}</Notice>}
        <div className="mt-3 flex flex-wrap gap-2">
          <Button type="submit" loading={busy} disabled={body.trim().length < 3}>
            {!busy ? "Preview the change" : gemini ? "Gemini is reading…" : "Checking…"}
          </Button>
          {body === "" && <Button variant="secondary" onClick={() => setBody(EXAMPLE)}>Use the example</Button>}
        </div>
      </form>
    </Card>
  );
}

// ------------------------------------------------------------------ preview, correct, decide
interface Row {
  id: number;
  title: string;
  old: string;
  moving: boolean;
  day: string;
  quote: string | null;
  note: string;
  works: boolean | null;
  check: string;
  finished: boolean;
}

function Preview({ change, onChanged }: { change: ClientChange; onChanged: () => void }) {
  const toast = useToast();
  const [rows, setRows] = useState<Row[]>(() => [
    ...change.items.map((i) => ({
      id: i.commitment_id, title: i.title, old: i.old_date, moving: true, day: i.new_date ?? "", quote: i.quote, note: i.note,
      works: i.works, check: i.check, finished: false,
    })),
    ...change.unchanged.map((u) => ({
      id: u.commitment_id, title: u.title, old: u.agreed_date, moving: false, day: "", quote: null, note: "", works: null, check: "",
      finished: u.finished,
    })),
  ]);
  const [busy, setBusy] = useState<"apply" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const moving = rows.filter((r) => r.moving);
  const staying = rows.filter((r) => !r.moving);
  const ready = moving.length > 0 && moving.every((r) => r.day && r.day !== r.old);

  function edit(id: number, patch: Partial<Row>) {
    setRows((now) => now.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  }

  async function pickDay(id: number, day: string) {
    edit(id, { day, works: null, note: "", check: day ? "Checking…" : "Choose the new day." });
    if (!day) return;
    let result: Partial<Row>;
    try {
      result = await apiGet<{ works: boolean; text: string }>(`/api/promisedesk/commitments/${id}/check?day=${day}`)
        .then((r) => ({ works: r.works, check: r.text }));
    } catch (err) {
      result = { works: null, check: `This day couldn't be checked: ${errorText(err)}` };
    }
    // ignore an answer for a day that was changed again meanwhile
    setRows((now) => now.map((r) => (r.id === id && r.day === day ? { ...r, ...result } : r)));
  }

  async function decide(kind: "apply" | "reject") {
    setBusy(kind);
    setError(null);
    try {
      await apiPost(`/api/promisedesk/changes/${change.id}/${kind}`, kind === "apply"
        ? { items: moving.map((r) => ({ commitment_id: r.id, new_date: r.day })) } : undefined);
      toast(kind === "apply"
        ? { title: `${plural(moving.length, "promise")} moved`, description: staying.length > 0 ? `${staying.map((r) => r.title).join(", ")}: no change.` : undefined }
        : { title: "Change rejected", description: "Every date stays as it was.", tone: "info" });
      onChanged();
    } catch (err) {
      setError(errorText(err));
      if (err instanceof ApiError && err.status === 409) onChanged();
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label="Preview of the client's change" className="aa-pop rounded-2xl border border-brand-line bg-surface p-5 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight text-fg">
          <RelayIcon className="h-4 w-4 text-brand-ink" /> Preview: nothing has moved yet
        </h2>
        {change.ai_model ? (
          <AiBadge title={`Read by ${change.ai_model}`}>{change.ai_model.startsWith("gemini") ? "Gemini AI" : "Local AI"}</AiBadge>
        ) : <Badge>Built-in rules</Badge>}
      </div>
      <p className="mt-2 whitespace-pre-wrap break-words text-sm text-fg-2">“{change.body}”</p>
      {change.fallback_reason && <Notice tone="info" className="mt-3">{change.fallback_reason}</Notice>}

      <h3 className="mt-5 text-sm font-semibold text-fg">What moves</h3>
      {moving.length === 0 && (
        <p className="mt-2 text-sm text-fg-2">
          No promise to move was found in this message. If the client does want a change, choose “Move this” below.
        </p>
      )}
      <ul className="mt-2 space-y-3">
        {moving.map((r) => (
          <li key={r.id} className={cx("rounded-xl border p-4", r.works === false ? "border-warn-line" : "border-line")}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-semibold text-fg">{r.title}</span>
              <Button variant="ghost" size="sm" disabled={busy !== null} onClick={() => edit(r.id, { moving: false })}>Don&apos;t move this</Button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <span className="text-sm text-fg-3 line-through">{calendarDate(r.old)}</span>
              <ArrowIcon className="h-4 w-4 text-fg-3" />
              {r.day && <span className="text-sm font-semibold text-ok-ink">{calendarDate(r.day)}</span>}
              <input type="date" aria-label={`New day for ${r.title}`} className={controlClass} value={r.day} disabled={busy !== null}
                     onChange={(e) => void pickDay(r.id, e.target.value)} />
            </div>
            {r.note && <p className="mt-2 text-xs text-fg-3 first-letter:uppercase">{r.note}.</p>}
            <p className={cx("mt-2 flex gap-2 text-sm", r.works === false ? "text-warn-ink" : "text-fg-2")}>
              {r.works === false ? <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
                : r.works ? <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-ok" />
                : <CalendarIcon className="mt-0.5 h-4 w-4 shrink-0" />}
              <span className="first-letter:uppercase">{r.day === r.old ? "That is the day already agreed." : r.check}</span>
            </p>
          </li>
        ))}
      </ul>

      {staying.length > 0 && (
        <>
          <h3 className="mt-5 text-sm font-semibold text-fg">What stays the same</h3>
          <ul className="mt-2 divide-y divide-line rounded-xl border border-line">
            {staying.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm">
                <span className="flex items-center gap-2 text-fg"><CheckIcon className="h-4 w-4 text-ok" />{r.title}</span>
                <span className="flex items-center gap-3 text-fg-2">
                  {calendarDate(r.old)}
                  {r.finished ? <Badge>Finished</Badge> : (
                    <Button variant="ghost" size="sm" disabled={busy !== null} aria-label={`Move ${r.title}`}
                            onClick={() => edit(r.id, { moving: true, check: r.check || "Choose the new day." })}>Move this</Button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}

      {error && <Notice tone="bad" className="mt-4">{error}</Notice>}
      <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <Button icon={<CheckIcon />} loading={busy === "apply"} disabled={!ready || busy !== null} onClick={() => void decide("apply")}>
          {moving.length === 0 ? "Apply" : `Move ${plural(moving.length, "promise")}`}
        </Button>
        <Button variant="ghost" loading={busy === "reject"} disabled={busy !== null} onClick={() => void decide("reject")}>
          {moving.length === 0 ? "Close, nothing to change" : "Reject"}
        </Button>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ what was decided before
function PastChanges({ changes }: { changes: ClientChange[] }) {
  return (
    <Card title="Earlier changes" icon={<RelayIcon />}>
      <ul className="space-y-4">
        {changes.map((c) => (
          <li key={c.id} className="text-sm">
            <p className="flex flex-wrap items-center justify-between gap-2">
              <span className="min-w-0 break-words text-fg">“{c.body}”</span>
              <span className="flex items-center gap-2 text-xs text-fg-3">
                {timeAgo(c.decided_at ?? c.created_at)}
                <Badge tone={c.status === "applied" ? "green" : "slate"}>{c.status === "applied" ? "Applied" : "Rejected"}</Badge>
              </span>
            </p>
            {c.status === "applied" && c.items.map((i) => (
              <p key={i.commitment_id} className="mt-1 text-fg-2">
                {i.title}: <span className="line-through">{calendarDate(i.old_date)}</span> → <strong className="font-medium text-fg">{calendarDate(i.new_date!)}</strong>
              </p>
            ))}
            {c.status === "applied" && c.unchanged.length > 0 && (
              <p className="mt-1 text-xs text-fg-3">
                Stayed the same: {c.unchanged.map((u) => `${u.title} (${calendarDate(u.agreed_date)})`).join(", ")}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
