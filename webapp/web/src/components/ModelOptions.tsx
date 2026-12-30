/* The models in a select, grouped by whose key they run on, each with its price; the earlier ones last (webapp/server/model_list.py). */
export interface ModelChoice { id: string; name: string; efforts: string[]; group?: string; price?: [number, number] }

const EARLIER = "Earlier models";
const money = (n: number) => "$" + (n < 0.095 ? n.toFixed(3) : n.toFixed(2)).replace(/\.?0+$/, "");
/* What a million tokens cost, read and written: "$2 / $10". */
const price = ([read, written]: [number, number]) => (read || written ? money(read) + " / " + money(written) : "free");

/* `off`: why this one can't be used now, "" when it can. The one chosen stays selectable all the same. */
export function ModelOptions<M extends ModelChoice>({ models, off, chosen }: { models: M[]; off: (m: M) => string; chosen?: string }) {
  const groups = [...new Set(models.map((m) => m.group ?? ""))].sort((a, b) => Number(a === EARLIER) - Number(b === EARLIER));
  return (
    <>
      {groups.map((g) => (
        <optgroup key={g} label={g || "Models"}>
          {models.filter((m) => (m.group ?? "") === g).map((m) => {
            const why = off(m);
            return <option key={m.id} value={m.id} disabled={!!why && m.id !== chosen}>{m.name + (why ? " (" + why + ")" : m.price ? " · " + price(m.price) : "")}</option>;
          })}
        </optgroup>
      ))}
    </>
  );
}
