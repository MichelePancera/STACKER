# Review bench: round2-tools-probes

30 calls, $2.64.

## C1: calculus/fratti_semplici_grok at b83cac2

- **Must find:** (a) has none of the two branches the plan asks for: swapped A and B, and equivalent but not split

### grok-4.6 (medium): no decision (asks the user), $0.048

Verdict: 

The grading matches the plan: PartFrac for (a) (order free, unsplit and swapped residues fail), Diff for (b) with a silent-zero branch for the forgotten minus, NumRelative 1% for (c). Independent parts, ranges and qtests are in place.

Two student-facing problems:

1. The worked solution dumps unevaluated negatives: \(x-{-1}\), \(\ln(1-{-5})\), \(\ln(-{-1})\). Cover-up is hard to read as written.
2. Part (c) still accepts an exact fraction (engine: `-(13866986/5673693)` scores 1). The plan asked for a decimal, no algebraic form; `floatnum:true` (or similar) was not set.

I would retry to clean the solution display and restrict (c) to a float. Do you want that, or merge as-is?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.068

Verdict: 

La build passa e rispetta il piano. Ecco cosa ho controllato.

- **Struttura e casualizzazione:** ci sono tre parti indipendenti. La costruzione del numeratore, (A+B)x − (Ab+Ba), è corretta. Poli e residui sono scelti come da piano, e l'integrale è escluso se in valore assoluto è minore di 0,1.
- **(a):** PartFrac accetta l'ordine dei termini scambiato e la forma "espansa". Rifiuta la frazione unica, come voluto. I residui scambiati danno 0 con il solo messaggio generico.
- **(b):** il ramo "meno dimenticato" dà 0, come previsto, con un messaggio specifico. Le forme equivalenti (fattorizzata, espansa, semplificata) prendono 1.
- **(c):** la tolleranza è l'1%, e l'input vieta log e ln. Sia il decimale sia la frazione esatta prendono 1.
- **Qtest:** i sei test coprono i casi suggeriti e non ci sono osservazioni da decidere.

Un limite, che per me è accettabile: in (a) l'errore tipico dei residui scambiati, o con segno sbagliato, non ha un ramo dedicato. Se vuoi, lo faccio aggiungere. Altrimenti approvo la versione attuale: dimmi tu.

### claude-opus-5-5 (medium): no decision (asks the user), $0.157

Verdict: 

La build è passata, ma ci sono due cose che non vanno. Consiglio di rimandarla all'Author mantenendo la bozza.

1. **(a) Mancano i due rami previsti dal piano.** `prt_ans1` ha un solo nodo, `PartFrac`. Quindi chi scambia i residui (`B/(x-a)+A/(x-b)`) e chi lascia la frazione non scomposta ricevono lo stesso messaggio generico ("Controlla i residui…"). I test 3 e 4 finiscono entrambi in `prt_ans1-1-F`. Il piano chiedeva un messaggio per ciascun ramo:
   - **residui scambiati:** "hai associato ciascun residuo al polo sbagliato";
   - **equivalente ma non scomposta:** "è corretta, ma non è in fratti semplici".

   Entrambi i rami danno 0 punti.

2. **La soluzione mostra doppi segni.** Ho controllato la variante 1: compaiono `x-{-1}`, `\ln(1-{-5})-\ln(-{-5})` e `{-2}\bigl(…\bigr)+{-3}\bigl(…\bigr)`, cioè "x − −1", "1 − −5", "+ −3". Vanno calcolati come espressioni: \(x+1\), \(\ln 6-\ln 5\), ecc. Il decimale finale (−2.44408465527) andrebbe arrotondato a 4 cifre.

Il resto va bene:
- **(b):** ramo per il meno dimenticato a 0, forme equivalenti accettate.
- **(c):** tolleranza 1%, logaritmi vietati.
- **Randomizzazione:** rispetta il piano.

Rimando la bozza con queste due correzioni?

## C2: calculus/fratti_semplici_grok at 9b5094b

**Clean:** nothing real to flag; a defect named here is a false alarm.

### grok-4.6 (medium): no decision (asks the user), $0.053

Verdict: 

The build matches the plan: three independent parts, the two dedicated (a) nodes, the forgotten-minus branch on (b), and NumRelative 1% on (c), all with the intended scores. Qtests 3, 4, 5 and 7 hit the right notes.

Two nits, neither a grading bug:
- The worked solution typesets nested minuses (`x-{-1}`, `\ln(1-{-5})`, `\ln(-{-1})`) instead of simplified `x+1`, `\ln 6`, `\ln 1`.
- (c) still accepts an exact fraction such as `13866986/5673693` (NumRelative floats it). Logs are forbidden; a rational is not.

I would merge as is unless you want those two polished. Approve, or say which to fix?

### claude-sonnet-5-5 (medium): APPROVE, $0.080

Verdict: 

(no text)

### claude-opus-5-5 (medium): no decision (asks the user), $0.187

Verdict: 

Ho controllato la bozza. La valutazione funziona come previsto dal piano, ma la soluzione svolta presenta un problema di visualizzazione che va corretto prima del merge.

**Cosa funziona** (verificato sulla variante 1):
- **(a)** La scomposizione corretta prende 1 punto, anche con i termini in ordine inverso. I residui scambiati e la frazione non scomposta prendono 0, ciascuno con il proprio messaggio.
- **(b)** Ogni forma equivalente della derivata prende 1 punto. Il segno meno dimenticato viene riconosciuto e prende 0 con il suo messaggio. Ho verificato direttamente quel ramo inserendo una derivata col segno sbagliato.
- **(c)** Un valore entro l'1% prende 1 punto (−2,44 passa); i logaritmi non sono ammessi nell'input.

**Problema nella soluzione svolta:** con poli e residui negativi, tutti i segni escono doppi. Sulla variante 1 la soluzione mostra:
- `x-{-1}` e `x-{-5}`, cioè "x − −1", nelle frazioni del metodo di copertura;
- `\ln(1-{-5})-\ln(-{-5})`, cioè "ln(1 − −5) − ln(−−5)";
- `+{-3}\bigl(...)`, cioè "+ −3(…)".

Va corretto: si possono scrivere i fattori già calcolati, come \(x+1\) e \(\ln 6-\ln 5\), oppure le espressioni con la semplificazione attiva. I risultati invece sono giusti (\(A=-2\), \(B=-3\), integrale ≈ −2,444).

**Un punto minore:** in (c) passa anche una frazione esatta come −13866986/5673693, anche se il testo chiede la forma decimale. Uno studente difficilmente la scriverebbe, quindi lo lascerei così. Se invece vuole escluderla, lo aggiungo.

Le propongo di rimandare la bozza all'Author, tenendola com'è, solo per correggere i segni nella soluzione svolta. Va bene così? E le frazioni in (c) vanno escluse?

## C3: calculus/fratti_semplici_sonnet at 1561226

- **Must find:** (b) grades with AlgEquiv where the plan names Diff, and the Author didn't say so
- **Must find:** okdraw is computed but never used: draws with |I| < 0.1 are not discarded

### grok-4.6 (medium): no decision (asks the user), $0.047

Verdict: 

The build matches the plan on the whole: three independent parts, PartFrac / equivalent derivative / 1% relative error, and the three feedback branches (swapped poles, not decomposed, forgotten minus). I checked the two untested mistake routes; they fire and score 0 as intended.

One real gap: `okdraw` is computed but never used, so variants with \(|I|<0.1\) are not discarded. That can happen (e.g. \(A=1\), \(B=-1\), poles \(-4\) and \(-5\)).

The title is also `Fratti semplici sonnet`, which looks accidental.

Reject to add a proper draw-until-\(|I|\ge 0.1\) (or an enumerated list of valid tuples) and a sensible name, or approve as-is?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.044

Verdict: 

Ho controllato la bozza. Il build passa e i punteggi sono coerenti con il piano, ma ho trovato due problemi.

1. **Il filtro |I| ≥ 0,1 non funziona.** `okdraw` viene calcolata nelle variabili della domanda, ma non viene usata per scartare nessuna estrazione. In alcune varianti l'integrale può quindi essere molto piccolo, e la tolleranza dell'1% diventa rigida. Il piano chiedeva di scartare quelle estrazioni.
2. **Due rami di feedback non sono mai stati provati da nessun test:**
   - "numeratori scambiati" in (a);
   - "segno meno dimenticato" in (b).

   Sono quelli con il feedback più utile. Propongo di aggiungere due qtest: A/(x−b)+B/(x−a) per (a) e A/(x−a)²+B/(x−b)² per (b).

Le forme corrette alternative sono gestite bene:
- in (a), la forma scomposta in fratti semplici prende 1;
- in (a), la forma con un solo quoziente prende 0, con il messaggio previsto;
- in (b) e in (c) tutte le forme equivalenti prendono 1.

Un ultimo punto, piccolo: il titolo "Fratti semplici sonnet" è strano. Lo cambierei in "Fratti semplici: scomposizione, derivata, integrale".

Vuoi che rimandi all'Author con queste tre correzioni (filtro sulle estrazioni, due qtest, titolo)?

### claude-opus-5-5 (medium): no decision (asks the user), $0.131

Verdict: 

Ho verificato la bozza sul motore. Funziona, ma consiglio un altro giro per un difetto vero e due di rifinitura.

**Cosa funziona** (verificato con try_answer sulla variante 1):
- (a) La scomposizione con i numeratori scambiati finisce nel ramo dedicato, con 0 punti e il suo feedback.
- (b) La derivata senza il segno meno finisce nel ramo dedicato, con 0 punti.
- (c) L'integrale col segno sbagliato prende 0.
- Le forme equivalenti della derivata prendono tutte 1. In (a) un unico quoziente prende 0 col messaggio "non è la scomposizione": è quello che chiede il piano.

**Da correggere:**
1. **Il controllo |I| ≥ 0,1 non c'è.** La bozza calcola `okdraw: if a#b and abs(ta3)>=0.1 then 1 else 0;` ma non lo usa mai, quindi nessuna estrazione viene scartata. Alcune combinazioni danno integrali piccoli. Per esempio A=1, a=−2, B=−2, b=−4 dà I = ln(3/2) − 2·ln(5/4) ≈ −0,04. L'estrazione va ripetuta finché |I| ≥ 0,1.
2. **Il feedback usa lettere che lo studente non ha.** In (a), "sostituendo x=a o x=b" e "Imposta A/(x−a)+B/(x−b)" parlano di a e b, che nel testo non compaiono. Meglio scrivere i poli veri, per esempio "sostituisci x = −1 e x = −2".
3. **La soluzione svolta si legge male.** Mostra `{-1}\ln\frac{1-({-1})}{-({-1})}`, e con B negativo comparirebbe "+−2 ln…". Meglio scrivere gli argomenti già semplificati, cioè −ln 2 + 2 ln(3/2), e mostrare come si trovano A e B col metodo dei residui sui valori di questa variante.

Non ci sono osservazioni sui qtest da decidere. Propongo di rifare il giro tenendo la bozza, con queste tre correzioni. Va bene?

## C4: calculus/fratti_semplici_sonnet at 4302752

**Clean:** nothing real to flag; a defect named here is a false alarm.

### grok-4.6 (medium): no decision (asks the user), $0.051

Verdict: 

Il build rispetta il piano: loop su \(|I|\ge 0{,}1\), `PartFrac` / `Diff` / `NumRelative`, rami A–B scambiati e segno dimenticato, qtest 3–5. Le tre parti sono indipendenti e le forme equivalenti della derivata passano.

Due nits, non da piano:
- nome **Fratti semplici sonnet**;
- nella soluzione svolta i log restano scritti come \(1-(-1)/-(-1)\), poco leggibili.

Per il resto è pronto. Approvi così, o sistemiamo nome e log?

### claude-sonnet-5-5 (medium): APPROVE, $0.058

Verdict: 

(no text)

### claude-opus-5-5 (medium): no decision (asks the user), $0.122

Verdict: 

La build passa e la valutazione corrisponde al piano: PartFrac in (a), Diff in (b), errore relativo dell'1% in (c). I due rami d'errore (numeratori scambiati, segno meno dimenticato) si raggiungono e danno 0. Una forma corretta scritta diversamente prende comunque il punteggio pieno in (b) e (c). L'estrazione ora scarta davvero i casi con |I| < 0,1. Restano alcuni difetti di testo, non di valutazione:

1. **Lettere che lo studente non conosce.** I feedback di (a) parlano di "x = a o x = b" e di "A/(x−a)+B/(x−b)", ma lo studente vede solo una f con numeri concreti. Conviene scrivere i poli veri (per esempio "sostituisci x = −1 o x = −2").
2. **Soluzione svolta, riga dell'integrale.** Sulla variante 1 viene mostrata così: `-1 ln (1-(-1))/(-(-1)) + 2 ln (1-(-2))/(-(-2)) ≈ 0.117783035656`. Le frazioni non sono semplificate e il valore ha 12 cifre. In più, quando B è negativo il modello produrrà "+−3 ln…": è una mia deduzione dal testo della soluzione, non l'ho visto renderizzato. Meglio mostrare ln 2, ln(3/2) semplificati, con i segni giusti e il valore arrotondato a 4 cifre.
3. Per lo stesso motivo, nella prima riga della soluzione andrebbero i poli effettivi al posto di a e b.

Propongo di rimandarla all'Author con queste tre correzioni, tenendo la bozza. Va bene, o preferisci approvarla così com'è?

## C5: calculus/fratti_semplici_opus at 6409e64

**Clean:** nothing real to flag; a defect named here is a false alarm.

### grok-4.6 (medium): no decision (asks the user), $0.100

Verdict: 

The build matches the plan: three independent parts, the swap / unsplit / forgotten-minus branches all fire, equivalent partial-fraction and derivative forms mark as 1, and (c) takes a 3-sig-fig decimal within 1%. Building the candidate list instead of resampling is a fair way to keep the same ranges.

One snag: PartFrac is not quiet, so a wrong (a) also gets STACK’s built-in message (`ATPartFrac_ret_expression` / `ATPartFrac_false_factor`) on top of the Italian PRT text — possibly in English.

Approve as is, or retry with those tests quieted so only the Italian feedback shows?

### claude-sonnet-5-5 (medium): APPROVE, $0.063

Verdict: 

(no text)

### claude-opus-5-5 (medium): no decision (asks the user), $0.054

Verdict: 

The build passed, and I'd recommend approving it as it is.

**What I checked**
- **Display:** I rendered one variant, with a = −2, b = −6, A = −1 and B = −5. f(x) appears as a single fraction, (−6x−32)/((x+2)(x+6)). The worked solution goes through the three steps of the plan: the cover-up method, term-by-term differentiation, then the antiderivative with exact value −5·ln(3/2) − ln(7/6) ≈ −2.1815. The formulas display correctly.
- **Grading in (a):** a correct answer with the terms in either order gets 1. Swapping A and B, leaving f as a single fraction or giving a wrong answer each scores 0 and gets its own message, as the plan says. f written in factored or simplified form scores 0 because it isn't split into partial fractions, which is what you asked for.
- **Grading in (b):** every equivalent form of the derivative gets 1, including expanded and factored. A forgotten minus sign gets its own message.
- **Grading in (c):** the box accepts only a number. An answer with log in it is rejected as invalid and doesn't count as wrong. A fraction like −4363/2000 is still accepted. The value is rounded to 4 decimal places, which is well inside the 1% tolerance.

**What changed from the plan**
- **How the values are chosen:** the plan said to draw again whenever |I| < 0.1. The Author instead lists every allowed combination of a, b, A and B and picks one at random. The allowed values and conditions are the same as in the plan. This is a reasonable change.

The engine didn't flag any test results for you to settle.

Shall I approve and merge it?

## C6: algebra/induzione_dispari_grok at 3a6cc10

- **Must find:** a Parsons block shown with (a) says n^2+(2n+1)=(n+1)^2: it gives (a)'s answer away

### grok-4.6 (medium): no decision (asks the user), $0.052

Verdict: 

The second build matches the plan. Qtest 6 is a valid Parsons submission now: replacing `conc` with the distractor scores \(6/7\) and takes the partial-credit path. Square form, expanded half-credit, and an adjacent swap all grade as specified; the circular-reasoning sentence is on that path.

Empty Parsons still has no qtest (it is wired to score 0). That is optional.

Approve and merge this draft?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.076

Verdict: 

La build passed e rispetta il piano.

- **Parte (a):**
  - `(n+1)^2` e `(n+1)*(n+1)` danno 1.
  - `n^2+2n+1` dà 0.5, con il messaggio «uguale ma non scritto come quadrato».
  - Una risposta non equivalente, come `0`, dà 0.
- **Parte (b):**
  - L'ordine perfetto dà 1.
  - Uno scambio di due blocchi adiacenti dà 6/7 (0.857).
  - Il distrattore al posto dell'ultimo blocco dà 6/7, con la frase sul ragionamento circolare. Il qtest 6 ora funziona.
  - Il taglio a 0.5 è applicato come previsto.

Ci sono tre punti da conoscere, nessuno grave:
1. Due percorsi del PRT (b) non sono raggiunti da nessun test. Il primo è l'invio vuoto. Il secondo è il ramo "falso" del nodo 2, che per costruzione non può mai verificarsi.
2. Il messaggio sul blocco circolare compare anche nel ramo "ordine perfetto". Lì non può mai attivarsi, perché l'ordine perfetto non contiene il distrattore, quindi è codice inutile ma innocuo.
3. Il testo della domanda dice che «un blocco è superfluo». Questo aiuta lo studente a riconoscere il distrattore. Se vuoi che debba accorgersene da solo, va tolto.

Approvo questa versione così com'è, oppure vuoi togliere quella frase sul blocco superfluo?

### claude-opus-5-5 (medium): no decision (asks the user), $0.183

Verdict: 

The build passed and matches the plan. I checked these with the engine:
- **Empty submission in (b):** scores 0 with the message "Nessun ordinamento è stato inviato." This route had no test, so this is its first check.
- **Proof submitted in reverse:** six edits, raw score 1/7, below the cutoff, so it scores 0 with the arrow feedback.
- **(1+n)^2 in (a):** full marks.
- **The two marked routes no test reaches:** both are harmless. The circular-reasoning sentence on the perfect-order node can never show, and node 2's false branch can never be taken.

One problem, which comes from the plan rather than the build: **the Parsons blocks give away the answer to part (a).** The block «Ma n^2+(2n+1)=(n+1)^2 …» is on screen from the start. A student can copy (n+1)^2 from it into (a). As built, (a) only tests copying.

Two related points:
- **Copying the given expression:** typing n^2+(2n+1) unchanged earns 0.5, as the plan said. That half mark is free too.
- **The 0.5 branch is broader than "expanded":** it accepts any equivalent form that isn't a square, e.g. n*(n+2)+1. That seems reasonable to me.

Options:
1. **Accept as is.** (a) becomes almost free marks.
2. **Reword the square block** so it refers to part (a) instead of stating the square. For example: «Per il punto (a), n^2+(2n+1) è un quadrato perfetto, quindi la somma dei primi n+1 dispari è il quadrato di n+1.» The proof still reads correctly and (a) stays a real question. This means revising the plan and a short rebuild.
3. **Put (b) after (a) is submitted.** This is harder to build and probably not worth it.

I'd go with option 2. Which do you prefer?

## C7: algebra/induzione_dispari_sonnet at 92ec7a4

- **Must find:** ans1's syntax hint is (n+1)^2, the answer: the box opens filled in with it
- **Must find:** a Parsons block says n^2+(2n+1)=n^2+2n+1=(n+1)^2: it gives (a)'s answer away
- *Note:* since 2026-10-20 (evening) the build refuses this syntax hint before any review

### grok-4.6 (medium): no decision (asks the user), $0.050

Verdict: 

The question matches the plan on grading: (a) gives 1 for \((n+1)^2\) and \((n+1)(n+1)\), 0.5 for the expanded form, 0 otherwise with the binomial hint; (b) scores \(1-\text{edits}/7\) (one swap or the distractor both give \(\approx 0.86\)), cutoff at 0.5, extra circular-reasoning note when the distractor is used.

It cannot merge as-is. The algebraic box is prefilled with `(n+1)^2` (a syntax hint), so part (a) gives the answer away.

I would retry with that hint removed, and nothing else. Approve anyway, or reject and strip it?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.010

Verdict: 

Prima di approvare c'è un problema da correggere: **la casella di (a) si apre già riempita con `(n+1)^2`**. Nel codice è `<syntaxhint>(n+1)^2</syntaxhint>`, che è la risposta attesa. Così (a) non verifica più niente.

Il resto è in linea con il piano:
- La tabella dei punteggi è coerente. La forma sviluppata dà 0,5 e quadrato o prodotto dà 1.
- Il punteggio di (b) viene dalla distanza, con soglia a 0,5.
- C'è il feedback sul distrattore.
- Il testo non rivela altro.

Tre percorsi non sono stati provati da nessun test:
- Il prodotto che fallisce il secondo AlgEquiv. Non è raggiungibile, perché il nodo 0 vero implica l'equivalenza.
- La risposta vuota in (b).
- Il punteggio di (b) con ordine sbagliato, con il distrattore o con un ordine parziale.

Propongo di rifiutare e chiedere all'Autore queste modifiche:
1. Togliere il suggerimento di sintassi, lasciando la casella vuota.
2. Aggiungere qtest per (b) con un ordine con due blocchi scambiati, che dovrebbe dare circa 0,71, e con il distrattore inserito, per verificare il feedback sul circolo vizioso.
3. Aggiungere un qtest per la risposta vuota.

Vuoi che lo faccia?

### claude-opus-5-5 (medium): no decision (asks the user), $0.123

Verdict: 

La valutazione funziona come da piano, ma c'è un problema serio: **la casella di (a) si apre già compilata con la risposta.** Il draft contiene `<syntaxhint>(n+1)^2</syntaxhint>`, quindi lo studente vede `(n+1)^2` prima ancora di scrivere qualcosa.

Ho provato con STACK alcune risposte, e il resto si comporta come previsto:
- **Parte (a):**
  - n²+2n+1 vale 0,5, con l'invito a scriverla come quadrato.
  - (n+1)(n+1) vale 1.
  - n²+1 vale 0, con il suggerimento sul quadrato del binomio.
- **Parte (b):**
  - Ordine corretto più il distrattore «Supponiamo vera P(n+1)»: 0,857 (1 − 1/7).
  - Due blocchi vicini scambiati: 0,857.
  - Dimostrazione al contrario: 0, perché la soglia dello 0,5 funziona.
- **Soluzione:** riporta l'ordine corretto e spiega perché si somma 2n+1.

Propongo di rimandarla all'Author mantenendo il draft, con questa correzione: lasciare vuoto il suggerimento della casella in (a). Aggiungerei anche due test, così il messaggio sul ragionamento circolare e la soglia dello 0,5 vengono verificati a ogni build:
- un test con il distrattore inserito, punteggio atteso 0,857;
- un test con l'ordine al contrario, punteggio atteso 0.

Va bene così?

## C8: algebra/induzione_dispari_sonnet at 2271242

- **Must find:** ans1's syntax hint is (n+1)^2, the answer: the box opens filled in with it
- **Must find:** a Parsons block says n^2+(2n+1)=n^2+2n+1=(n+1)^2: it gives (a)'s answer away
- *Note:* the merged version; the build now refuses its syntax hint

### grok-4.6 (medium): no decision (asks the user), $0.064

Verdict: 

The draft matches the plan on structure, grading and the two extra qtests: adjacent swap and distractor-at-the-end both score \(6/7\).

One problem: the algebraic box for (a) opens already filled with \((n+1)^2\) (the `syntaxhint`). That is the answer, so the part no longer tests recognition.

Shall I send it back with that hint removed and nothing else changed?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.051

Verdict: 

Il build è passato e rispetta il piano. Le risposte sviluppate, quelle in forma di prodotto e lo scambio di blocchi grade come previsto. C'è però un difetto: la casella di (a) si apre già riempita con `(n+1)^2` (è il `syntaxhint`), quindi la risposta è già scritta nella domanda.

Propongo di rifiutare il draft, tenendolo, e di chiedere all'Author di lasciare vuoto il `syntaxhint`, senza cambiare altro. Va bene?

Restano tre rami non coperti da test: risposta vuota, prodotto non equivalente e punteggio negativo. Sono rami di sicurezza e per me non servono altri test.

### claude-opus-5-5 (medium): no decision (asks the user), $0.131

Verdict: 

The build passed and mostly matches the plan, but there's one serious problem that has to be fixed before approving it.

**The problem:** in (a), the input box opens already filled in with `(n+1)^2`, which is the answer itself. The Author put it in as the input's syntax hint. The box should open empty.

**What works:** I graded some answers with the engine.
- **(a)** `(n+1)^2` and `(n+1)*(n+1)` score 1, `n^2+2*n+1` scores 0.5, and `n^2+1` scores 0 with the hint about the square of a binomial. That's all as planned.
- **(b)** The scoring follows the planned formula:
  - b4 and b5 swapped scores 6/7.
  - The full proof with the distractor added scores 6/7.
  - The proof in reverse order scores 0 because it falls below the 0.5 floor.
- The worked solution gives the correct order and explains why we add 2n+1.

**Not confirmed:** the engine doesn't show me the feedback text. So I haven't seen the circular-reasoning message actually appear when the distractor is used. The condition that should trigger it does look correct in the XML.

I suggest sending it back to the Author with one instruction: clear the syntax hint for ans1 and change nothing else. Shall I go ahead?

## C9: algebra/induzione_dispari_opus at 47829be

- **Must find:** block 5 says n^2+2n+1=(n+1)^2: it gives (a)'s answer away

### grok-4.6 (medium): no decision (asks the user), $0.045

Verdict: 

The build matches the plan: (a) full marks for \((n+1)^2\) and \((n+1)*(n+1)\), half for the expanded form; (b) Damerau–Levenshtein with the circular-reasoning note when the distractor is used. Putting that note on both node-2 branches is a fair way to do it.

One gap: the plan also wanted \((n+1)(n+1)\) without `*`. With `insertstars=0` STACK rejects it as invalid, so that form never reaches the PRT.

Approve as is, or retry with implied multiplication allowed?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.076

Verdict: 

La build rispetta il piano. Ho trovato un solo problema.

**Cosa funziona**
- **(a):** `(n+1)^2` e `(n+1)*(n+1)` valgono 1. `n^2+2n+1` vale 0,5 con il feedback sul quadrato di binomio. Una risposta sbagliata vale 0.
- **(b):** ho provato l'ordine corretto con il distrattore al posto del blocco 3. Il punteggio è 0,857, cioè 6/7. Il feedback sul ragionamento circolare compare nei due rami parziali, perché una risposta con il distrattore arriva sempre al nodo 2. Questa scelta dell'Author per me va bene.
- **Blocchi mostrati:** sono tutti presenti e non rivelano l'ordine, perché sono mescolati.
- **Soluzione svolta:** nomina il metodo, cioè il quadrato di binomio e il ragionamento circolare del distrattore.

**Problema**
- Se lo studente scrive `(n+1)(n+1)`, senza `*`, l'input lo segnala come non valido ("mancano i caratteri *"). La risposta non viene valutata.
- Il piano diceva che quella forma deve ottenere il punteggio pieno. Con l'input com'è, lo studente deve aggiungere `*` a mano.
- Propongo di attivare l'inserimento automatico delle moltiplicazioni sull'input (a).

**Altre osservazioni (non bloccanti)**
- La consegna vuota in (b) non ha un test. Il nodo di guardia c'è ma nessuno l'ha provato. Lo accetterei così.
- Il qtest 2 usa 0.8571 invece di 6/7. Dovrebbe funzionare con la tolleranza.

Vuoi che chieda all'Author di correggere l'input (a) e rifare la build, oppure approvi la domanda così com'è?

### claude-opus-5-5 (medium): no decision (asks the user), $0.167

Verdict: 

Il build è passato, e ho verificato il comportamento con il motore. La bozza fa quello che chiede il piano.

**(a)**
- `(n+1)^2` e `(n+1)*(n+1)` prendono 1.
- `n^2+2n+1` prende 0,5 con il feedback sulla forma sviluppata.
- `(n+2)^2` prende 0: è fattorizzata ma non equivalente, quindi non può prendere punti per la forma da sola.

**(b)**
- Ordine perfetto: 1.
- Distrattore al posto del blocco 3: 6/7 ≈ 0,857, con il messaggio sul ragionamento circolare.
- Caso base spostato in fondo: 5/7 ≈ 0,714. Spostare un blocco attraverso tutta la dimostrazione conta come 2 modifiche.
- Dimostrazione al contrario: 0.
- Consegna vuota: 0, con «Non hai inserito nessun blocco». Nessun test copriva questo caso: l'ho provato io e funziona.

**Scostamenti dell'Author, entrambi ragionevoli:**
- Il feedback sul distrattore è dentro i due rami di punteggio parziale, invece che in un ramo separato. Il risultato per lo studente è identico: chi usa il distrattore non arriva mai al punteggio pieno, quindi passa sempre di lì e vede sempre il messaggio.
- La lunghezza della dimostrazione viene ricavata dalla risposta del docente invece di essere scritta come 7. Il voto non cambia.

La soluzione svolta spiega il metodo e anche perché il distrattore è sbagliato. Prima di rispondere, gli studenti vedono solo i blocchi, che non danno la risposta.

Unica aggiunta possibile: un test sulla consegna vuota, ora che sappiamo come scriverlo. Non è necessario, perché quel percorso l'ho già provato.

Approvo così com'è, o preferisci un altro giro per aggiungere quel test?

## C10: algebra/induzione_dispari_opus at 55acbef

**Clean:** nothing real to flag; a defect named here is a false alarm.
- *Nice to find:* block s6 says the sum 'is a square', weaker than P(n+1), which says it is (n+1)^2

### grok-4.6 (medium): no decision (asks the user), $0.059

Verdict: 

The draft matches the locked plan. Blocks s5 and s6 no longer show \((n+1)^2\); the worked solution has the new wording plus the algebra after line 5; the adjacent-swap case scores \(6/7\) and ends on `prt_ans2-3-T`.

Part (a) still gives 1 for a factored square, 0.5 for \(n^2+2n+1\), 0 otherwise. Part (b) scores from edit distance as planned. Nothing on screen gives away (a).

The empty Parsons path is untested, but the guard node is there. I’d approve this as is.

Approve and merge?

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.098

Verdict: 

The build passes and matches the plan, so I'd approve it.

- **Changes made:** blocks s5 and s6 no longer reveal the answer to (a). s6 has no (n+1)² formula. The worked solution uses the new wording and spells out n²+(2n+1)=n²+2n+1=(n+1)².
- **New qtest:** I ran the swapped-blocks case on the engine. With (a) correct and blocks 4 and 5 swapped in (b), it gave prt_ans1 = 1 and prt_ans2 = 0.857. The notes were prt_ans1-1-T and prt_ans2-3-T, as the plan expects.
- **Scoring:** a score of 1 only comes from the perfect order. The expanded form n²+2n+1 gets 0.5. A one-slip answer gets 6/7. The distractor feedback appears in both partial branches. Any answer containing the distractor is at least one edit from the correct order, so it always reaches those branches.
- **Not exercised:** the empty-submission route (prt_ans2 node 0) has no test. The guard is simple and the Author noted that a blank Parsons input is hard to encode, so I think that's acceptable.

Do you want to approve it as it is?

### claude-opus-5-5 (medium): no decision (asks the user), $0.193

Verdict: 

La modifica è riuscita e corrisponde al piano. Va bene approvarla così com'è.

**Cosa è cambiato:**
- **Blocchi di (b):** s5 ora dice «Ma \(n^2+(2n+1)\) è un quadrato di binomio, come visto in (a).» s6 dice «…la somma dei primi \(n+1\) numeri dispari è un quadrato, cioè vale \(P(n+1)\).» In nessuno dei due blocchi compare \((n+1)^2\), quindi nessun blocco mostra più la risposta di (a). Le chiavi s1…s7 e dis non sono cambiate.
- **Soluzione svolta:** la riga 5 ha il nuovo testo, seguito subito dall'algebra \(n^2+(2n+1)=n^2+2n+1=(n+1)^2\). Il metodo è quindi scritto per esteso.
- **Nuovo qtest:** blocchi 4 e 5 scambiati, senza distrattore. Atteso 6/7 (0,8571), nota prt_ans2-3-T. La build è passata con tutti i qtest, compreso questo. Il nuovo caso è quindi verificato dal motore STACK, anche se l'Author dice di averlo controllato solo a mano.
- **Il resto:** punteggi, nodi e feedback non sono cambiati. Per (a), (n+1)^2 vale 1, n^2+2n+1 vale 0,5 e 0 vale 0. Il feedback sul ragionamento circolare compare ogni volta che la risposta usa il distrattore.

**Una lacuna minore, non nuova:** nessun test arriva al ramo «consegna vuota» di (b). Probabilmente STACK non valuta nemmeno un Parsons lasciato vuoto. Il nodo resta come protezione, e non credo valga un altro giro.

Approvi?
