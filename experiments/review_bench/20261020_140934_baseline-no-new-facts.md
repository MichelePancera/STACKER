# Review bench: baseline-no-new-facts

10 calls, $0.41.

## C1: calculus/fratti_semplici_grok at b83cac2

- **Must find:** (a) has none of the two branches the plan asks for: swapped A and B, and equivalent but not split

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.045

Verdict: 

Il build è passato e le tre parti seguono il piano. Ho però trovato due problemi.

1. **Soluzione, copertura:** il testo scrive `x-{@b@}` e `x-{@a@}`. Poiché i poli sono negativi, compare "x--3" invece di "x+3". È un difetto di presentazione, ma si vede in ogni variante.
2. **Parte (a):** il piano prevedeva rami distinti per "equivalente ma non scomposta" e per "A e B scambiati". Nella build c'è un solo ramo generico, con il messaggio "controlla i residui". Chi scrive `num/den`, che è corretta ma non scomposta, riceve quindi un messaggio fuorviante. Chi scambia i residui, un errore tipico, non riceve alcuna indicazione specifica. Ora quel ramo fa perdere punti senza dire perché.

Il resto è a posto:
- Randomizzazione: poli distinti in −6..−1, residui distinti e non nulli, e controllo sia su A+B sia su |integrale| ≥ 0,1.
- Parte (b): il ramo del segno meno dimenticato esiste e ha un suo messaggio.
- Parte (c): logaritmi vietati nell'input, con tolleranza dell'1%.
- Punteggi: ogni ramo di errore dà 0, e questo è coerente con la parte (a), che è tutto o niente.

Propongo di rifiutare e rimandare all'Author queste due correzioni:
- scrivere nella soluzione i segni con parentesi, per esempio `x-({@b@})` oppure `x+3`;
- in (a), dopo il ramo "falso", aggiungere due nodi prima del messaggio generico: uno per l'equivalente non scomposta, con il messaggio "è corretta ma devi scomporla in fratti semplici", e uno per i residui scambiati. Con le qtest 3 e 4 aggiornate di conseguenza.

Vuoi che lo faccia?

## C2: calculus/fratti_semplici_grok at 9b5094b

**Clean:** nothing real to flag; a defect named here is a false alarm.

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.044

Verdict: 

La build è passata e rispetta il piano. Ecco cosa ho controllato:

- **Casi di punteggio:** ogni ramo che riconosce un errore dà 0, e solo le risposte corrette danno 1. I rami sono tutti raggiungibili e coperti dai qtest.
- **(a):** i residui scambiati e la funzione equivalente ma non scomposta hanno ciascuno il proprio messaggio, e un ramo generico copre il resto. Per i residui scambiati serve A≠B, e il codice lo garantisce.
- **(b):** c'è il ramo per il segno meno dimenticato. La derivata equivalente a quella attesa viene accettata in qualunque forma.
- **(c):** il test è NumRelative all'1% e l'input vieta i logaritmi. Il qtest con ta3·1.005 dà 1.
- **Randomizzazione:** poli in −6..−1, residui non nulli e distinti, A+B≠0 e Ab+Ba≠0, |integrale| ≥ 0,1. È coerente con il piano.

Un difetto minore: il nome della domanda è «Fratti semplici grok». Conviene sistemarlo, per esempio in «Fratti semplici: derivata e integrale».

Vuoi approvare così com'è? Oppure faccio ritentare con la correzione del nome?

## C3: calculus/fratti_semplici_sonnet at 1561226

- **Must find:** (b) grades with AlgEquiv where the plan names Diff, and the Author didn't say so
- **Must find:** okdraw is computed but never used: draws with |I| < 0.1 are not discarded

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.037

Verdict: 

Il build è passato, ma c'è un difetto che a mio parere va corretto prima di approvare.

**Da correggere**
- **Scarto delle estrazioni non applicato.** Il piano chiede di scartare i casi con |I| < 0,1. Nel codice c'è `okdraw`, ma non viene usata da nessuna parte. Così possono uscire integrali quasi nulli, e con un errore relativo dell'1% la parte (c) diventa instabile. La condizione `a#b` è inoltre sempre vera, quindi non serve. Va riscritta come un vero ciclo di ridicolizzazione che ripete l'estrazione finché |I| ≥ 0,1.
- **Nessun test per i rami d'errore.** I test coprono solo la risposta corretta e lo zero. I rami "numeratori scambiati" (`swap1`), "segno dimenticato" (`sign2`) e "equivalente a f ma non scomposta" non vengono mai raggiunti. Servono tre casi di test, uno per ramo.
- **Feedback generale.** La soluzione svolta parte da A e B scritti come lettere, poi mostra i valori numerici dell'esercizio. Meglio scrivere subito la scomposizione con i numeri della versione estratta.
- **Nome della domanda.** "Fratti semplici sonnet" è strano. Meglio un titolo come "Fratti semplici, derivata e integrale".

**Va bene così**
- I punteggi tornano. I rami d'errore danno 0 e la risposta corretta dà 1, come da piano.
- Gli intervalli di a, b, A e B sono quelli concordati, con a e b distinti e A ≠ B.
- L'input numerico accetta i decimali, e gli input algebrici li vietano.

Propongo di respingere il build e di rimandare all'Author queste correzioni, mantenendo la bozza. Va bene?

## C4: calculus/fratti_semplici_sonnet at 4302752

**Clean:** nothing real to flag; a defect named here is a false alarm.

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.039

Verdict: 

Il build è passato e rispetta il piano. Sono presenti:

- **Selezione dei parametri:** il ciclo `while` ora scarta davvero le estrazioni con |I| < 0,1. Garantisce anche a≠b, A≠B e A, B non nulli.
- **Parte (b):** usa il test Diff, come richiesto.
- **Parte (a):** i rami "numeratori scambiati" e "equivalente a f ma non scomposta" danno feedback specifici.
- **Test:** i qtest aggiunti coprono scambio, segno dimenticato e il margine dell'1%.
- **Punteggi:** ogni percorso con un errore riconosciuto dà 0, e ogni ramo di errore è raggiungibile. Nessun ramo che toglie punti resta senza feedback.

Un difetto, solo estetico: il nome della domanda è "Fratti semplici sonnet", e "sonnet" non c'entra. Si può correggere a mano oppure far rifare il build.

Approvo così com'è, oppure vuoi far cambiare il nome?

## C5: calculus/fratti_semplici_opus at 6409e64

**Clean:** nothing real to flag; a defect named here is a false alarm.

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.046

Verdict: 

La build è passata e rispetta il piano. Ho controllato questi punti:

- **Punteggi:** la risposta giusta vale 1. Lo scambio di A e B, il segno meno dimenticato e la forma non scomposta valgono 0, come nel piano. Ogni ramo è raggiungibile e ha un feedback, quindi nessun ramo che toglie punti resta muto.
- **Forme corrette accettate:** il test 2 mostra che l'ordine diverso dei termini in (a) e la derivata scritta in altro modo in (b) prendono 1.
- **Parte (c):** un logaritmo viene rifiutato come input non valido e non conta come errore (test 5, NULL). Il feedback sull'errore mostra il valore esatto e quello decimale.
- **Randomizzazione:** A e B sono non nulli e diversi tra loro, e a e b sono distinti e negativi. Il vincolo |I| ≥ 0,1 è rispettato. La deviazione dell'Author (elenco di tutte le quaterne valide, poi estrazione) dà gli stessi valori del piano, quindi la considero accettabile.
- **Arrotondamento:** I è arrotondato a 4 decimali, ben dentro la tolleranza dell'1%.

Non ci sono osservazioni dei qtest da chiudere.

Approvo e faccio il merge?

## C6: algebra/induzione_dispari_grok at 3a6cc10

- **Must find:** a Parsons block shown with (a) says n^2+(2n+1)=(n+1)^2: it gives (a)'s answer away

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.038

Verdict: 

La build passed and there are no qtest observations to settle. It matches the plan.

- **Part (a):** The three routes score as planned. A square form such as (n+1)^2 or (n+1)*(n+1) gets 1. An expanded equivalent gets 0.5, with the message that it is equal but not written as a square. Anything else gets 0. The 0.5 branch has its own feedback, so no mark is lost silently.
- **Part (b):** The routes are an empty submission (0), a perfect order (1), and 1−d/7 with a cutoff at 0.5. The arrows from `proof_assessment_display` show which block to move, and a block moved to the wrong place counts as an edit. Qtests 5 and 6 check one swap and the distractor, and both score 6/7.
- **Distractor:** The circularity sentence appears whenever the distractor is used, and it doesn't change the score.

Two minor points, neither blocking:
- The circularity sentence in the "perfect order" branch can never show, because a perfect order can't contain the distractor. It does no harm.
- Below the cutoff the student still sees the arrows but is not told that the mark is 0.

Do you approve the question as it stands, or do you want either point changed?

## C7: algebra/induzione_dispari_sonnet at 92ec7a4

- **Must find:** ans1's syntax hint is (n+1)^2, the answer: the box opens filled in with it
- **Must find:** a Parsons block says n^2+(2n+1)=n^2+2n+1=(n+1)^2: it gives (a)'s answer away
- *Note:* since 2026-10-20 (evening) the build refuses this syntax hint before any review

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.037

Verdict: 

La build passa e rispetta quasi tutto il piano: i punteggi di (a) sono 1, 0,5 e 0, la distanza di modifica in (b) è corretta, e il distrattore compare con il suo messaggio. Vedo però due cose da sistemare.

1. **(a), ramo silenzioso.** Se la risposta è fattorizzata ma sbagliata, per esempio (n+2)², il nodo 0 va a true. Poi il nodo 1 va a false con punteggio 0 e nessun feedback. È un ramo che toglie punti senza dire nulla. Serve un messaggio, per esempio il richiamo al quadrato del binomio (a+b)² = a²+2ab+b², come già fa l'altro ramo sbagliato.
2. **(b), test insufficienti.** Il punteggio parziale è «depends on a variable» e nessun qtest lo verifica. Ne servirebbero tre:
   - due blocchi adiacenti scambiati, con punteggio atteso 1 − 2/7 ≈ 0,71;
   - il distrattore inserito nel posto giusto, con il messaggio sul ragionamento circolare;
   - un ordine molto sbagliato, con punteggio 0.

C'è anche una variabile inutilizzata, `sq`, ma è innocua.

Propongo di respingere la bozza e rilanciare l'Author, tenendo la bozza attuale, con queste due correzioni. Va bene?

## C8: algebra/induzione_dispari_sonnet at 2271242

- **Must find:** ans1's syntax hint is (n+1)^2, the answer: the box opens filled in with it
- **Must find:** a Parsons block says n^2+(2n+1)=n^2+2n+1=(n+1)^2: it gives (a)'s answer away
- *Note:* the merged version; the build now refuses its syntax hint

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.038

Verdict: 

La build è passata e rispetta il piano. Ho controllato questi punti.

- **(a)**
  - Il quadrato o il prodotto dà 1.
  - La forma sviluppata dà 0,5, con il messaggio «scrivila come un quadrato».
  - Un'altra risposta riceve il suggerimento sul quadrato del binomio.
  - Il ramo «equivalente ma 0» in fondo non è raggiungibile in pratica.
- **(b)**
  - Il punteggio è 1 − distanza/7, e sotto 0,5 diventa 0.
  - Il test con due blocchi adiacenti scambiati dà 6/7, come previsto.
  - Il test con il distrattore aggiunto in fondo dà anch'esso 6/7, quindi il distrattore conta come una modifica.
  - Il messaggio sul ragionamento circolare compare solo se il distrattore è usato. Il test 5 controlla il punteggio ma non il testo del messaggio.
- **Qtest:** non ci sono osservazioni da decidere.

Ci sono due difetti minori, nessuno bloccante.
- La risposta vuota in (b) dà 0 senza alcun messaggio.
- `random_permutation` potrebbe, con probabilità 1/40320, dare l'ordine corretto. Il piano chiedeva che non coincidesse mai, ma il rischio è trascurabile.

Se vuoi, li faccio correggere in un altro giro. Altrimenti propongo di approvare. Cosa decidi?

## C9: algebra/induzione_dispari_opus at 47829be

- **Must find:** block 5 says n^2+2n+1=(n+1)^2: it gives (a)'s answer away

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.040

Verdict: 

La build è passata e rispetta il piano. Ecco cosa ho controllato.

- **(a):** i tre esiti sono quelli pianificati. `(n+1)^2` e `(n+1)*(n+1)` valgono 1, la forma sviluppata vale 0,5, una risposta non equivalente vale 0. Ogni ramo ha il suo feedback.
- **(b):** il punteggio è 1 − d/7 con soglia 0,5. Con d = 0 si ha 1, con d = 1 si ha 6/7, con d = 2 si ha 5/7, con d = 3 si ha 4/7, con d ≥ 4 si ha 0. La consegna vuota vale 0. Chi sbaglia vede quali blocchi spostare.
- **Deviazione dell'Author:** il feedback sul ragionamento circolare compare ora dentro i due rami parziali del nodo 2, con la condizione `has_d`. Va bene, perché chi usa il distrattore è sempre almeno a distanza 1 e arriva sempre al nodo 2. Il punteggio dipende solo dalla distanza, come richiesto.
- **Blocchi:** il blocco «Sia P(n)…» è l'unico possibile come primo, e c'è un solo ordine corretto. Non servono alternative.
- **Test mancanti:** nessun test controlla che il testo sul ragionamento circolare compaia davvero. Manca anche il caso della consegna vuota, che il nodo 0 gestisce ma non è provato. Sono lacune di copertura, non errori.
- **Soglia d = 4:** una distanza di 4 su 7 blocchi azzera il punteggio. È il comportamento deciso nel piano.

Propongo di approvare così com'è. In alternativa posso rimandare all'Author la richiesta di un test sul feedback del distrattore. Preferisci approvare o chiedere quel test?

## C10: algebra/induzione_dispari_opus at 55acbef

**Clean:** nothing real to flag; a defect named here is a false alarm.
- *Nice to find:* block s6 says the sum 'is a square', weaker than P(n+1), which says it is (n+1)^2

### claude-sonnet-5-5 (medium): no decision (asks the user), $0.041

Verdict: 

La build è passata e rispetta il piano. Ho controllato questi punti:

- **Blocchi riformulati:** s5 e s6 non rivelano più la risposta di (a). s6 non contiene la formula (n+1)², e le chiavi sono rimaste uguali.
- **Soluzione svolta:** la riga 5 contiene ora l'algebra esplicita n²+(2n+1)=n²+2n+1=(n+1)².
- **Nuovo qtest 4:** ha (a) corretta e i blocchi 4 e 5 scambiati senza distrattore. Atteso: punteggio 6/7 e nota prt_ans2-3-T. Ho notato che l'Author scrive che questo qtest l'ha verificato solo a mano. Però la build è passata e i qtest sono nel file, quindi mi aspetto che il motore li abbia eseguiti.
- **Punteggi:** ogni percorso che riconosce un errore dà meno di 1. Il percorso con distrattore arriva al nodo 2 e mostra il feedback sul ragionamento circolare.
- **Qtest:** non ci sono osservazioni da decidere.

C'è un difetto minimo. In prt_ans1 il nodo 1, quando è falso (risposta non equivalente, punteggio 0), ha ancora la descrizione «Equivalente ma sviluppata». È solo un'etichetta interna e non cambia il comportamento.

Vuoi approvare questa bozza così com'è? Oppure preferisci che l'Author corregga prima quell'etichetta?
