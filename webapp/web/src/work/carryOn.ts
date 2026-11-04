/*
 * Carry on with the AI: a Planner on a draft that isn't in the bank yet (a stopped or kept
 * conversation, a draft holding only its plan), with no issue (POST drafts/continue; the
 * server starts it the same way an issue's Start working does). The sitting joins the tab's
 * chat (a new one while a Planner is in it: issue #38), and the page of the question being
 * written with the AI opens. Used by the Waiting
 * box, In progress, a question's draft and the AI page's "kept or stopped" ending.
 */
import { useCallback } from "react";
import { useNavigate } from "react-router";
import { ApiError, workApi } from "../api";
import { useChat } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { forgetBankWork } from "./workData";

/* Answers the server's refusal in words, or null once the AI page opened. */
export function useCarryOnWithAI(): (bank: string, branch: string, path: string) => Promise<string | null> {
  const chat = useChat();
  const navigate = useNavigate();
  const { forNewWork, adopt } = chat;
  return useCallback(async (bank: string, branch: string, path: string) => {
    try {
      const conversationId = await forNewWork();
      const sitting = await workApi.continueDraft(bank, branch, path, conversationId);
      adopt(sitting.id);
      forgetBankWork(bank);
      navigate(hrefFor("conversation", { bank, sitting: sitting.id }));
      return null;
    } catch (e) {
      return e instanceof ApiError ? e.detail : String(e);
    }
  }, [forNewWork, adopt, navigate]);
}
