/*
 * On a question's page (issue #5): the requests it belongs to, linked, and who is working
 * on its draft. Someone else on it is a soft flag (plan "Shared work": "Anna has been
 * working on this since Tuesday", Ask on GitHub; never a lock: Edit still works). Asked
 * once per question opened, after the page itself has shown; nothing shows while GitHub
 * is being asked, and nothing at all when it can't be (the page works without it).
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { workApi } from "../api";
import { WorkFlag } from "./parts";
import { requestHref } from "./workData";

type Found = Awaited<ReturnType<typeof workApi.questionRequests>>;

export function QuestionWork({ bank, path }: { bank: string; path: string }) {
  const [found, setFound] = useState<{ for: string; data: Found } | null>(null);
  const key = `${bank}|${path}`;
  useEffect(() => {
    let live = true;
    workApi.questionRequests(bank, path).then((data) => { if (live) setFound({ for: key, data }); }, () => undefined);
    return () => { live = false; };
  }, [bank, path, key]);
  if (!found || found.for !== key) return null;
  const { requests, drafts, me } = found.data;
  const others = drafts.filter((d) => !d.working.includes(me) && d.working.length);
  if (!requests.length && !others.length) return null;
  return (
    <div className="stack-s">
      {requests.length ? (
        <p className="small muted">
          For {requests.map((r, i) => (
            <span key={r.number}>{i ? ", " : ""}<Link to={requestHref(bank, r.number)}>issue #{r.number} {r.title}</Link>{r.state === "CLOSED" ? " (closed)" : ""}</span>
          ))}
        </p>
      ) : null}
      {others.map((d) => (
        <div className="flag-strip" key={d.branch}>
          <WorkFlag logins={d.working} me={me} since={d.since} writing={d.writing} stage={d.stage} /><span className="grow" />
          <a className="btn btn--sm" href={d.url} target="_blank" rel="noreferrer">Ask on GitHub</a>
        </div>
      ))}
    </div>
  );
}
