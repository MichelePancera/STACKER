/* The models in a select, grouped by whose key they run on, each with its price; the earlier ones last (webapp/server/model_list.py). */
export interface ModelChoice { id: string; name: string; efforts: string[]; group?: string; price?: [number, number]; gone?: boolean }

const EARLIER = "Earlier models";
const money = (n: number) => "$" + (n < 0.095 ? n.toFixed(3) : n.toFixed(2)).replace(/\.?0+$/, "");
/* What a million tokens cost, read and written: "$2 / $10". */
const price = ([read, written]: [number, number]) => (read || written ? money(read) + " / " + money(written) : "free");

/* `off`: why this one can't be used now, "" when it can. Only those that can are listed, with the one chosen: a list of forty, most of
   them greyed out, was "an enormity of possibilities" (Michele, 2026-12-31). With no key at all, all of them, each saying what it needs. */
export function ModelOptions<M extends ModelChoice>({ models, off, chosen }: { models: M[]; off: (m: M) => string; chosen?: string }) {
  const why = (m: M) => off(m) || (m.gone ? "its provider no longer offers it" : "");
  const some = models.some((m) => !why(m));
  models = models.filter((m) => m.id === chosen || !some || !why(m));
  const groups = [...new Set(models.map((m) => m.group ?? ""))].sort((a, b) => Number(a === EARLIER) - Number(b === EARLIER));
  return (
    <>
      {groups.map((g) => (
        <optgroup key={g} label={g || "Models"}>
          {models.filter((m) => (m.group ?? "") === g).map((m) => (
            <option key={m.id} value={m.id} disabled={!!why(m) && m.id !== chosen}>{m.name + (why(m) ? " (" + why(m) + ")" : m.price ? " · " + price(m.price) : "")}</option>
          ))}
        </optgroup>
      ))}
    </>
  );
}
