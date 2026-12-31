/*
 * Whether the bank's current version of a question was reviewed (issue #28; agents/question_review.py).
 *
 * A review is tied to the exact question: when it is added to the bank (Add to bank, after the
 * Planner's review or from the editor), a fingerprint of that version is kept in the bank. Any later
 * change, made on GitHub, in Moodle through gitsync or by an agent outside a review, clears it.
 * Shown only, never blocking (Michele, 2026-11-11).
 *
 *   Reviewed by the AI, Put in the bank by a person
 *                          the version in the bank is the one approved, and by whom (when, on hover): "Reviewed" alone
 *                          left a careful person wondering who had looked at what they had just added (2026-12-29)
 *                          In the list a person's says "No AI review": "By a person" there read as who wrote it (T29, 2026-12-31).
 *   Changed since review   approved once, changed since
 *   Never reviewed         no approval kept (every question from before 2026-11-11)
 */
import type { QuestionReview } from "../api";
import { shortDate } from "../bankData";

/* A person who pressed Add to bank did that, and no more: "Reviewed by a person", then "Approved by a person", were read
   as claims nobody had earned (T17, twice, 2026-12-29); "Added by a person", on words the AI wrote, as who wrote them (T58, 2026-12-31). */
const verb = (review: QuestionReview) => (review.by.includes("planner") ? "Reviewed" : "Put in the bank");
const whose = (review: QuestionReview) => review.by.map((who) => (who === "planner" ? "the AI" : "a person")).join(" and ");

function whoReviewed(review: QuestionReview): string {
  return [whose(review), review.when ? shortDate(review.when) : ""].filter(Boolean).join(", ");
}

/* `short`: in a list, where the whole words covered the date beside them (T28, 2026-12-31). */
export function ReviewBadge({ review, short }: { review?: QuestionReview; short?: boolean }) {
  if (!review) return null;
  if (review.state === "reviewed" && short && !review.by.includes("planner")) {
    return <span className="muted small" title={`${verb(review)}${whose(review) ? ` by ${whoReviewed(review)}` : ""}. The AI didn't review this version.`}>No AI review</span>;
  }
  if (review.state === "reviewed") {
    return (
      <span className="badge badge--success" title={short && whose(review) ? `${verb(review)} by ${whoReviewed(review)}.` : `This version was reviewed: ${whoReviewed(review)}.`}>{whose(review) ? short ? "AI reviewed" : `${verb(review)} by ${whose(review)}` : "Reviewed"}</span>
    );
  }
  if (review.state === "changed") {
    return (
      <span className="badge badge--warning"
        title={`Reviewed (${whoReviewed(review)}), then changed: this version wasn't reviewed.`}>Changed since review</span>
    );
  }
  return <span className="muted small" title="No review of this version is kept in the bank.">Never reviewed</span>;
}
