"use server";

import { refresh } from "next/cache";

import { postAdmin } from "@/lib/admin";

const CHANGED = "이미 바뀐 항목이에요. 아래 내용을 다시 확인해 주세요.";

/** One action for every button. The button's value says what to do: "approve/<id>/<keep>". */
export async function manage(_: string | null, form: FormData): Promise<string | null> {
  const [action, target = "", keep = ""] = String(form.get("do")).split("/");
  const id = encodeURIComponent(target);
  let done: boolean;
  switch (action) {
    case "approve":
      done = await postAdmin(`/merge-candidates/${id}/approve`, { keep_id: keep });
      break;
    case "reject":
    case "reopen":
      done = await postAdmin(`/merge-candidates/${id}/${action}`);
      break;
    case "collect":
      done = await postAdmin(`/sources/${id}/retry`);
      break;
    default:
      return "알 수 없는 작업이에요.";
  }
  refresh();
  return done ? null : CHANGED;
}
