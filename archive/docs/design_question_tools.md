# Draft — "Il modulo": gli strumenti tipizzati per editare una domanda STACK

**Stato: BOZZA DA DISCUTERE.** Scritta da Claude su richiesta di Michele
(2026-07-27), da rivedere insieme prima di scrivere una riga di codice.
Le decisioni ancora aperte sono raccolte in fondo, sezione "Da decidere
insieme" — quelle non le ho prese io apposta.

---

## 1. Il problema che questo modulo risolve

Oggi un agente comunica il proprio lavoro **scrivendo un testo** in un formato
concordato a parole, e poi un pezzo di codice cerca di capire cosa ha scritto:

```
SELF_FIX_DIFF:
--- campo: question_variables
- a : rand(5)
+ a : rand_with_prohib(2,5,[3])
```

Se l'agente sbaglia il formato — e succede: è il bug ancora aperto nel `TODO.md`,
dove la ricostruzione PRT/QTEST del Reviewer sparisce senza rumore se scritta
come prosa dopo `KEY_FACTS` — il lavoro si perde **in silenzio**.

Con uno strumento tipizzato la stessa modifica diventa:

```json
{ "name": "set_field",
  "input": { "field": "question_variables",
             "content": "a : rand_with_prohib(2,5,[3])" } }
```

**La differenza chiave non è estetica.** Il formato non è più garantito dalla
buona volontà del modello: è garantito dal *fornitore* del modello, che rifiuta
lato server qualunque risposta non conforme allo schema. Un parser fatto in casa
può fallire; una risposta fuori schema non arriva proprio.

Effetti a catena:

- spariscono ~1.600 righe di parser scritti a mano
  ([prt_qtest_format.py](../agents/prt_qtest_format.py),
  [author_fields.py](../agents/author_fields.py),
  [text_sections.py](../agents/text_sections.py),
  [edit_apply.py](../agents/edit_apply.py));
- sparisce la catena a quattro rappresentazioni
  (XML → modello → spec magra → testo campi → agente): resta **agente → modello → XML**;
- l'agente **tira** solo quel che gli serve invece di ricevere tutto: è lì che
  sta il 96% di token in input che oggi paghiamo.

---

## 2. Il principio di fondo

> **Ogni strumento di scrittura chiama direttamente il writer 1:1
> ([question_writer.py](../agents/question_writer.py)), mai un assemblatore che
> ricostruisce il documento da zero.**

Questo è ciò che fa ereditare al modulo la garanzia che hai già: quello che
nessuno tocca resta identico byte per byte, comprese le ~20 opzioni a livello
domanda e la "ferramenta" delle PRT (score mode, quiet, testoptions,
autosimplify, feedbackstyle) che la spec magra oggi butta via.

Corollario, e va detto chiaro: **questo modulo dipende dalla chiusura della
"crepa 1"** — il fallback strutturale in
[question_fields_bridge.py:174](../agents/question_fields_bridge.py#L174), il
cui commento ammette *"PRT plumbing may reset — accepted"*. Con gli strumenti,
`add_input` e `add_prt` diventano operazioni di prima classe: il writer deve
saper **inserire** un elemento nel punto giusto del documento, non solo
sostituirne uno esistente. Finché non lo sa fare, l'operazione più comune
dell'autoring resta l'unica non coperta dalla garanzia.

---

## 3. Gli strumenti — la bozza

Tre famiglie. I nomi dei campi sono esattamente quelli del modello che esiste
già, così non c'è traduzione in mezzo.

### 3a. Lettura (l'agente tira il contesto invece di riceverlo)

| Strumento | Parametri | Ritorna |
|---|---|---|
| `get_outline` | — | Lo scheletro: titolo, elenco input (nome + tipo), elenco PRT (nome + n° nodi), n° di qtest. Poche righe. |
| `get_field` | `field` | Il contenuto di uno fra `question_text`, `question_variables`, `general_feedback`, `question_note`. |
| `get_input` | `name` | Tipo, `tans`, e tutte le opzioni dell'input. |
| `get_prt` | `name` | Il giudizio completo della PRT (vedi la forma sotto). |
| `get_qtests` | — | I casi di test, in forma strutturata. |

**Perché la lettura è a strumenti e non tutta spinta nel prompt:** oggi ogni
chiamata riceve l'intera domanda renderizzata più il preambolo di
[reference_cache.py](../agents/reference_cache.py) — anche quando l'agente deve
cambiare una virgola in un feedback. `get_outline` costa poche decine di token e
dice all'agente cosa esiste; il resto lo chiede solo se gli serve.

**Alternativa considerata e scartata:** spingere comunque tutto e usare gli
strumenti solo in scrittura. Più semplice, ma lascia intatto proprio il costo
che vogliamo aggredire. Compromesso proposto: `get_outline` viene **spinto
d'ufficio** nella prima chiamata (è piccolo), tutto il resto si tira.

### 3b. Scrittura

```json
{
  "name": "set_field",
  "description": "Sostituisce il contenuto di un campo testuale della domanda.",
  "input_schema": {
    "type": "object",
    "properties": {
      "field": {
        "type": "string",
        "enum": ["question_text", "question_variables",
                 "general_feedback", "question_note"]
      },
      "content": { "type": "string" }
    },
    "required": ["field", "content"]
  }
}
```

Nota l'`enum`: il modello **non può** inventarsi un nome di campo. Oggi può, e
il parser se ne accorge tardi o non se ne accorge.

```json
{
  "name": "set_input",
  "description": "Crea o modifica un input. Se il nome non esiste, lo crea.",
  "input_schema": {
    "type": "object",
    "properties": {
      "name":       { "type": "string" },
      "type":       { "type": "string",
                      "enum": ["algebraic", "numerical", "matrix", "checkbox",
                               "dropdown", "radio", "textarea", "string",
                               "boolean", "units", "equiv", "notes", "parsons"] },
      "tans":       { "type": "string",
                      "description": "La risposta esatta, come espressione Maxima." },
      "options":    { "type": "object",
                      "description": "Opzioni dell'input (forbidFloat, boxWidth, ...), nome->valore." }
    },
    "required": ["name", "type", "tans"]
  }
}
```

> L'`enum` dei tipi è **anche** l'aggancio alla RAG deterministica di cui
> parlavamo: nel momento in cui il modello dichiara `"type": "checkbox"`, il
> codice sa — senza cercare niente — che va allegata
> `Authoring/Inputs/Multiple_choice_input.md`. Era il 15 su 15 della misura sui
> tuoi 34 log.

E la PRT, che è il pezzo interessante:

```json
{
  "name": "set_prt",
  "description": "Crea o sostituisce l'albero di giudizio di una PRT.",
  "input_schema": {
    "type": "object",
    "properties": {
      "name": { "type": "string" },
      "feedback_variables": { "type": "string" },
      "nodes": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "answer_test": { "type": "string", "enum": ["AlgEquiv", "..."] },
            "sans":        { "type": "string" },
            "tans":        { "type": "string" },
            "true":  { "$ref": "#/branch" },
            "false": { "$ref": "#/branch" }
          },
          "required": ["answer_test", "sans", "tans", "true", "false"]
        }
      }
    },
    "required": ["name", "nodes"]
  }
}
```

dove ogni ramo (`branch`) è:

```json
{
  "next_node": { "type": ["integer", "null"],
                 "description": "Indice del nodo successivo, o null per fermarsi." },
  "score":     { "type": "number" },
  "penalty":   { "type": "number" },
  "feedback":  { "type": "string" }
}
```

**Perché una PRT intera per chiamata, e non un nodo alla volta.** Ho considerato
tre granularità:

| Granularità | Pro | Contro |
|---|---|---|
| Grossa: `set_prt(name, testo_spec)` | pochissimi strumenti | il testo va ancora *parsato* → non risolve niente |
| **Media: PRT intera, strutturata** ✅ | zero parsing, una chiamata per PRT, l'albero è coerente per costruzione | payload un po' più grande |
| Fine: `set_prt_node(prt, n, ...)` | modifiche chirurgiche | tante chiamate; un albero può restare in stato incoerente a metà strada |

La media vince perché **l'albero di una PRT è una cosa sola**: cambiare un
`next_node` senza guardare gli altri nodi produce rami orfani. Passandola intera,
la coerenza è verificabile in un colpo solo prima di scrivere.

E — punto importante — l'indice del nodo **sparisce dai parametri**: è la
posizione nell'array. Oggi `NODE 0:`, `NODE 1:` sono numeri che il modello scrive
a mano e può sbagliare (e la non-sequenzialità è una delle cause per cui
`prt_spec_is_faithful()` dichiara una PRT non fedele). Con l'array il problema
non esiste proprio.

Restano, simmetrici: `remove_input(name)`, `remove_prt(name)`,
`set_qtests(cases)`.

### 3c. Verifica e consegna — qui si risponde alla domanda 3

| Strumento | A cosa serve |
|---|---|
| `validate` | Manda la domanda a STACK-API e **ritorna gli errori strutturati** (campo, messaggio), non un blob di testo. |
| `record_fact` | `{ field, fact, why }` — un fatto durevole, come record, non come riga di prosa in fondo a un file. |
| `report_issue` | `{ severity, field, what, why }` — un rilievo del Reviewer come record. |
| `finish` | `{ decision, summary }` — sostituisce i blocchi `MODE:` / `DECISION:` scritti a mano. |

Questa terza famiglia è **la stessa risposta alla terza domanda** (come si passano
il lavoro gli agenti). Oggi le tre cose che viaggiano nel passaggio di consegne
sono mescolate in prosa dentro `preamble()`
([reference_cache.py:161](../agents/reference_cache.py#L161)):

| Cosa | Oggi | Con il modulo |
|---|---|---|
| **Il manufatto** (la domanda) | l'XML su git ✅ | invariato — si legge con `get_*` |
| **Le decisioni** | testo dentro `KEY_FACTS` | record da `record_fact` / `report_issue` |
| **La cronaca** | narrazione lunga, rispedita ogni volta | si può *scegliere* cosa serve |

Con `record_fact` un fatto ha un campo, un autore, una data, un perché: lo puoi
contare, filtrare, ordinare per gravità, **mostrare in una interfaccia web** — ed
è impossibile che sparisca perché è finito nel paragrafo sbagliato.

**Ed è qui che il bug aperto del TODO muore per costruzione**, non per una patch.

---

## 4. Cosa succede quando l'agente sbaglia

Oggi: il parser fallisce, e nella migliore delle ipotesi si costruisce a mano un
messaggio di retry.

Con gli strumenti, l'errore è **già** il messaggio di retry, perché il risultato
di uno strumento torna al modello nella stessa conversazione:

```
Error: input 'ans2' does not exist. Existing inputs: ans1 (algebraic).
```

Il modello legge, corregge, richiama. Nessun giro di orchestrazione, nessun
prompt di feedback da comporre. È lo stesso motivo per cui una chat come questa
recupera dai propri errori meglio della pipeline: **vede il risultato di ogni
azione.**

---

## 5. Model-agnosticism — verificare, non dare per scontato

Buona notizia: JSON Schema è il denominatore comune fra Anthropic
(`tools` / `input_schema`) e le API OpenAI-compatibili
(`function.parameters`), e
[backend_router.py](../agents/backend_router.py) passa già `tools` e
`tool_executor` in modo neutro rispetto al fornitore. Il seam esiste.

⚠️ **Ma due cose vanno verificate prima di impegnarsi, non dopo:**

1. **Profondità dell'annidamento.** `set_prt` ha un array di oggetti che
   contengono oggetti. I modelli piccoli e alcuni backend OpenAI-compatibili
   gestiscono male schemi profondi. Se si rompe, il piano B è appiattire:
   `nodes` come array di oggetti *piatti* con chiavi tipo `true_score`,
   `true_feedback`. Meno elegante, molto più portabile.
2. **`$ref` interni.** Li ho usati sopra per leggibilità, ma non tutti i backend
   li risolvono. In implementazione probabilmente vanno espansi a mano.

Il modo giusto di scoprirlo è la prova che ti avevo proposto: convertire **solo
l'Author** agli strumenti e girare la stessa domanda su Sonnet e su un modello
economico. Se il modello economico regge lo schema, il modulo è portabile davvero.

---

## 6. Costi

- Le definizioni degli strumenti stanno nel **prefisso cachato** del prompt: si
  pagano piene una volta, poi a 0,1×.
- Sparisce la spinta d'ufficio della domanda intera + spec + preambolo a ogni
  chiamata.
- Si aggiungono round-trip: ogni `get_*` è un giro in più. **Su una modifica
  piccola si guadagna molto; su una riscrittura totale si guadagna poco o
  niente.** Non è gratis ovunque, ed è onesto dirlo.

---

## 7. Come lo costruirei, in ordine

1. **Chiudere la crepa 1**: il writer deve saper *inserire* input e PRT. Senza,
   `add_input` non può mantenere la promessa 1:1. *(Nessuna spesa in API.)*
2. **Solo `set_field` + `get_outline` + `get_field`**, sull'Author, dietro un
   interruttore in [agent_settings.py](../agents/agent_settings.py) — così il
   vecchio percorso resta e i due si possono confrontare. *(Nota 2026-08-10:
   qui c'era scritto "accanto a `REFERENCE_MODES`", che non esiste più — quel
   modo di scegliere fra due meccanismi è stato rimosso insieme al RAG, ed è
   proprio l'esempio di un interruttore A/B mai usato per il confronto per cui
   era stato creato. Vale come avvertimento per questo punto.)*
3. **`set_input` + `set_prt`**: qui sparisce `prt_qtest_format.py`.
4. **`record_fact` / `report_issue`**: il Reviewer, e la fine del bug del TODO.
5. **Prova su due modelli**, uno costoso e uno economico, stessa domanda.

Ogni passo è utile da solo e nessuno rompe il percorso esistente.

---

## 8. Da decidere insieme — non ho deciso io

1. **Granularità della PRT**: intera (la mia proposta) o nodo per nodo? Cambia
   quanto è verboso il modello e quanto è portabile lo schema.
2. **`get_outline` spinto d'ufficio, oppure l'agente tira anche quello?**
   Spingerlo costa pochi token e toglie un giro a ogni chiamata.
3. **I qtest li scrive l'agente o li generiamo noi?** Un caso di test che deve
   colpire il ramo T del nodo 2 è *derivabile* dalla PRT: potremmo generarli in
   modo deterministico e chiedere all'agente solo le risposte-esempio. Meno
   libertà, ma zero qtest strutturalmente impossibili — proprio l'errore che il
   Reviewer ha ripetuto e che è stato dovuto scrivere a mano nel suo prompt.
4. **`set_field` sostituisce tutto il campo, o serve anche una modifica
   parziale?** Su un `question_text` lungo, riscriverlo intero per cambiare una
   parola costa. Ma le modifiche parziali reintroducono un formato di diff — cioè
   esattamente il problema da cui stiamo scappando.
5. **I nomi.** Sono in inglese perché il codice lo è, ma li leggi tu: se
   preferisci altro, si cambia adesso che costa zero.

---

## 9. Cosa NON cambia

Niente di questo tocca l'XML come sorgente di verità, né il modello che lo legge
senza perdite ([question_model.py](../agents/question_model.py)), né il writer
che innesta invece di ricostruire. Quel livello è già giusto: il modulo gli si
appoggia sopra, non lo sostituisce.
