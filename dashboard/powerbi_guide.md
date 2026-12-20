# Guida Power BI Desktop

Cosa fare dopo aver generato i CSV con `.venv/bin/python -m src.dashboard`.
Le etichette del report vanno in inglese, come i CSV.

## 0. Prima di importare

1. **Impostazioni internazionali.** Se Windows è in italiano, Power BI legge `0.5372`
   come 5372 o come testo. Vai in *File > Opzioni e impostazioni > Opzioni > File corrente >
   Impostazioni internazionali* e imposta la lingua di importazione su **Inglese (Stati Uniti)**.
   Fallo prima di importare.
2. **Mappe.** In *Opzioni > Globale > Sicurezza* attiva l'oggetto visivo Azure Maps (le mappe
   Bing vengono convertite in Azure Maps all'apertura).
3. **Tema.** *Visualizza > Temi > Cerca temi* e scegli `dashboard/theme.json`: sono gli stessi
   colori delle figure del README.

## 1. Power Query: importare e tipizzare

Fai *Recupera dati > Testo/CSV* per i tre file in `dashboard/data/`, poi *Trasforma dati*.
Controlla i tipi colonna per colonna; il passaggio di modifica del tipo deve essere visibile,
perché è quello che dimostra di saper usare Power Query.

| Tabella | Colonna | Tipo |
| --- | --- | --- |
| customers | customer_id | Testo (è un codice, non si somma) |
| customers | first_purchase, last_purchase | Data |
| customers | churn_probability, clv_12m, clv_btyd, expected_return, revenue_at_risk, monetary | Numero decimale |
| customers | is_active | Vero/falso |
| sales_monthly | month | Data |
| sales_monthly | revenue | Numero decimale; orders e active_customers Numero intero |
| segments_summary | tutte tranne segment | Numero decimale o intero |

**Tabella Paesi.** *Nuova query > Riferimento* a `sales_monthly`, tieni solo `country` e
*Rimuovi duplicati*; chiamala `Countries`. Hanno acquistato tutti i clienti, quindi contiene
anche i paesi di `customers`. Imposta la categoria dati di `country` su **Paese/Area
geografica** (*Strumenti colonna > Categoria dati*).

*Chiudi e applica.*

## 2. Tabella date (DAX)

*Modellazione > Nuova tabella*:

```DAX
Dates =
ADDCOLUMNS (
    CALENDAR ( DATE ( 2009, 12, 1 ), DATE ( 2011, 12, 31 ) ),
    "Year", YEAR ( [Date] ),
    "Month", FORMAT ( [Date], "MMM yyyy" ),
    "MonthStart", DATE ( YEAR ( [Date] ), MONTH ( [Date] ), 1 ),
    "MonthNumber", YEAR ( [Date] ) * 100 + MONTH ( [Date] )
)
```

- Ordina `Month` per `MonthNumber` (*Strumenti colonna > Ordina per colonna*).
- Fai clic destro sulla tabella e scegli *Segna come tabella date*, colonna `Date`. Senza questo
  passaggio la time intelligence non funziona.

## 3. Modello a stella

Vista *Modello*, trascinando le colonne:

| Da (molti) | A (uno) |
| --- | --- |
| sales_monthly[month] | Dates[Date] |
| sales_monthly[country] | Countries[country] |
| customers[country] | Countries[country] |
| customers[segment] | segments_summary[segment] |

Tutte le relazioni sono uno-a-molti con filtro a direzione singola. `Dates`, `Countries` e
`segments_summary` sono le dimensioni. Nascondi le colonne chiave dalle tabelle dei fatti, così
nei filtri si usano sempre quelle delle dimensioni.

Eccezione: nelle tabelle dei clienti (pagine 3 e 4) segmento e paese vengono da
`customers[segment]` e `customers[country]`, anche se nascoste. Con le colonne delle
dimensioni la tabella incrocerebbe tre tabelle e mostrerebbe tutte le combinazioni.

I nomi delle misure non possono coincidere con quelli di una colonna, in nessuna tabella e senza
distinzione tra maiuscole e minuscole: per questo le misure si chiamano `Total Revenue`,
`Total Orders` e `Customer Count` e non `Revenue`, `Orders` e `Customers`.

Crea una tabella vuota per le misure (*Immetti dati*, chiamala `_Measures`) e metti lì tutte
le misure che seguono.

## 4. Misure DAX

### Panoramica

```DAX
Total Revenue = SUM ( sales_monthly[revenue] )
Total Orders = SUM ( sales_monthly[orders] )
Avg Order Value = DIVIDE ( [Total Revenue], [Total Orders] )
Customer Count = COUNTROWS ( customers )
Active Customers (month) = SUM ( sales_monthly[active_customers] )

Revenue PY = CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( Dates[Date] ) )
Revenue YoY % = DIVIDE ( [Total Revenue] - [Revenue PY], [Revenue PY] )

Scored Customers = CALCULATE ( [Customer Count], customers[is_active] = TRUE () )
Predicted Churn Rate =
    CALCULATE ( AVERAGE ( customers[churn_probability] ), customers[is_active] = TRUE () )
```

- `Active Customers (month)` va mostrata **solo per mese**. Sommata su più mesi conta più volte
  lo stesso cliente.
- `Predicted Churn Rate` è la quota attesa di clienti attivi che non comprerà nei prossimi 150
  giorni. Nel titolo del grafico scrivi proprio questo, non "churn rate" e basta.
- Dicembre 2011 è parziale: i dati finiscono il 9 dicembre. La variazione anno su anno di quel
  mese va commentata o esclusa con un filtro.

### Segmenti

```DAX
Segment Revenue = SUM ( customers[monetary] )
Revenue Share =
    DIVIDE ( [Segment Revenue], CALCULATE ( [Segment Revenue], ALL ( customers ) ) )
```

**Pareto: colonne calcolate in `customers`.**

```DAX
Revenue Rank = RANKX ( ALL ( customers ), customers[monetary], , DESC, SKIP )

Customer Pct = DIVIDE ( customers[Revenue Rank], COUNTROWS ( ALL ( customers ) ) )

Cumulative Revenue Share =
VAR m = customers[monetary]
RETURN
    DIVIDE (
        SUMX ( FILTER ( ALL ( customers ), customers[monetary] >= m ), customers[monetary] ),
        SUMX ( ALL ( customers ), customers[monetary] )
    )
```

Per una curva di Pareto metti `Customer Pct` sull'asse X (tipo *Continuo*) e
`Cumulative Revenue Share` sulla Y con aggregazione Massimo. Nel report finale la curva non c'è:
le colonne restano nel modello, la concentrazione del fatturato si legge già dalle barre
*Share of revenue by segment*.

### Rischio churn

```DAX
Revenue at Risk = SUM ( customers[revenue_at_risk] )
```

`revenue_at_risk` vale P(churn) × spesa attesa nei prossimi 12 mesi. È il fatturato che ci si
aspetta di perdere, non il profitto.

**Istogramma: colonne calcolate in `customers`.** Una fascia numerica per ordinare e
un'etichetta leggibile per l'asse.

```DAX
Churn Probability Bin =
IF (
    NOT ISBLANK ( customers[churn_probability] ),
    ROUNDDOWN ( customers[churn_probability] * 10, 0 ) / 10
)

Churn Probability Band =
VAR b = customers[Churn Probability Bin]
RETURN
    IF ( NOT ISBLANK ( b ), FORMAT ( b, "0.0" ) & "-" & FORMAT ( b + 0.1, "0.0" ) )
```

Ordina `Churn Probability Band` per `Churn Probability Bin` e nascondi `Churn Probability Bin`.

### Campagna con what-if

*Modellazione > Nuovo parametro > Intervallo numerico*. I valori sono interi: il tasso di
recupero è in punti percentuali, così lo slicer parte esattamente dal valore predefinito
(con passo 0,05 Power BI produce valori come 0,15000000000000002).

| Parametro | Min | Max | Incremento | Predefinito | Formato |
| --- | --- | --- | --- | --- | --- |
| Recovery Rate | 5 | 50 | 5 | 20 | `0"%"` |
| Strong Offer Cost | 10 | 100 | 5 | 40 | `£#,0` |
| Light Offer Cost | 0 | 50 | 1 | 10 | `£#,0` |

Power BI crea per ogni parametro una tabella con la colonna `Value` e una misura, che vanno
corrette così:

```DAX
Recovery Rate Value = SELECTEDVALUE ( 'Recovery Rate'[Value], 20 ) / 100
Strong Offer Cost Value = SELECTEDVALUE ( 'Strong Offer Cost'[Value], 40 )
Light Offer Cost Value = SELECTEDVALUE ( 'Light Offer Cost'[Value], 10 )
```

Il resto replica `src/targeting.py`: margine 30%, l'offerta leggera recupera metà della forte,
si sceglie l'offerta con il valore atteso più alto se è positivo, e a parità vince la forte.
Le misure di parametro si leggono una volta, fuori dall'iteratore.

```DAX
Margin = 0.30
Light Recovery Share = 0.5

Campaign Net Return =
VAR r = [Recovery Rate Value]
VAR cs = [Strong Offer Cost Value]
VAR cl = [Light Offer Cost Value]
VAR m = [Margin]
VAR ls = [Light Recovery Share]
RETURN
    SUMX (
        FILTER ( customers, customers[is_active] ),
        VAR base = customers[churn_probability] * customers[clv_12m] * m * r
        VAR evS = base - cs
        VAR evL = base * ls - cl
        RETURN MAX ( 0, MAX ( evS, evL ) )
    )

Strong Offers =
VAR r = [Recovery Rate Value]
VAR cs = [Strong Offer Cost Value]
VAR cl = [Light Offer Cost Value]
VAR m = [Margin]
VAR ls = [Light Recovery Share]
RETURN
    COUNTROWS (
        FILTER (
            customers,
            VAR base = customers[churn_probability] * customers[clv_12m] * m * r
            VAR evS = base - cs
            VAR evL = base * ls - cl
            RETURN customers[is_active] && evS > 0 && evS >= evL
        )
    ) + 0

Light Offers =
-- come Strong Offers, con la condizione finale:
--     customers[is_active] && evL > 0 && evL > evS

Customers Contacted = [Strong Offers] + [Light Offers]
Campaign Cost = [Strong Offers] * [Strong Offer Cost Value] + [Light Offers] * [Light Offer Cost Value]
Campaign ROI = DIVIDE ( [Campaign Net Return], [Campaign Cost] )

Recommended Action =
VAR r = [Recovery Rate Value]
VAR base =
    SELECTEDVALUE ( customers[churn_probability] )
        * SELECTEDVALUE ( customers[clv_12m] ) * [Margin] * r
VAR evS = base - [Strong Offer Cost Value]
VAR evL = base * [Light Recovery Share] - [Light Offer Cost Value]
RETURN
    SWITCH (
        TRUE (),
        NOT HASONEVALUE ( customers[customer_id] ), BLANK (),
        NOT SELECTEDVALUE ( customers[is_active] ), "Not scored",
        MAX ( evS, evL ) <= 0, "No action",
        evS >= evL, "Strong offer",
        "Light offer"
    )
```

`Recommended Action` è vuota quando nel contesto non c'è un solo cliente (per esempio nella
riga del totale).

**Controllo obbligatorio.** Con i valori predefiniti (20%, £40, £10) devi ottenere gli stessi
numeri di Python. Se non tornano, c'è un errore nelle misure o nell'importazione, quasi sempre
il punto decimale.

| Recovery Rate | Strong | Light | Contattati | Costo | Ritorno netto |
| --- | --- | --- | --- | --- | --- |
| 20 | 64 | 990 | 1.054 | £12.460 | £8.441 |
| 10 | | | 225 | | £1.427 |
| 30 | | | 2.029 | | £22.011 |

I CSV arrotondano la probabilità a 4 decimali, quindi il report può dare £1 in più (£8.442 con i
valori predefiniti, come nel report finale) e al massimo un cliente al confine può cambiare
offerta.

## 5. Le pagine

Tutte le pagine hanno un titolo e una riga che spiega come leggerle e usarle.

**0. About** (pagina iniziale)
- Scopo del report e periodo dei dati.
- Un riquadro per pagina con un pulsante *Open …* (azione *Navigazione pagina*).
- Definizioni chiave (churn, churn probability, CLV 12m, revenue at risk, recovery rate) e
  istruzioni d'uso.

**1. Overview**
- Slicer di anno (a tendina) e paese, salvati senza selezione. Country filtra tutta la
  pagina; Year filtra solo le misure di fatturato (`Total Revenue`, `Avg Order Value`, la
  linea), perché `customers` non è collegata a `Dates`: `Customer Count` e
  `Predicted Churn Rate` coprono sempre l'intero periodo. Il testo della pagina lo dice.
- Schede KPI: `Total Revenue` (in milioni, due decimali), `Customer Count`,
  `Avg Order Value`, `Predicted Churn Rate` con etichetta "Predicted churn (150 days)".
- Linee per `Dates[Month]`: `Total Revenue` ("Revenue") e `Revenue PY` ("Same month,
  previous year"), stesso asse. `Revenue PY` è vuota fino a novembre 2010, perché i dati
  partono da dicembre 2009.
- Barre orizzontali di `Total Revenue` per `Countries[country]`, filtro *Primi N* = 10 per
  `Total Revenue`, ordine decrescente, etichette dei dati attive (il Regno Unito domina e
  senza etichette gli altri paesi non si leggono). Sostituiscono la mappa, che nell'export
  PDF restava vuota.
- Nota su dicembre 2011 parziale.
- Valori senza filtri: Revenue £16,467,074; Customers 5,839; Avg order value £453.28;
  Predicted churn 40.3%.

**2. Segments**
- Barre di `Customer Count` e `Revenue Share` per segmento: due grafici, mai due assi Y,
  allineati ai margini della tabella e senza titoli tecnici sugli assi.
- Tabella del profilo RFM da `segments_summary`.
- Drill-through: nella pagina 3 c'è `segments_summary[segment]` nel riquadro *Drill-through*.
  Da una barra si va con clic destro alla lista dei clienti del segmento.

**3. Churn risk**
- Istogramma: `Churn Probability Band` sull'asse, `Customer Count` come valore, filtro
  `is_active` = Vero.
- Barre di `Revenue at Risk` per segmento.
- Tabella dei clienti attivi: customer_id, segment, country, churn_probability, clv_12m e
  revenue_at_risk, ordinata per revenue_at_risk con filtro *Primi N* = 50.
- Pulsante *Back* per tornare alla pagina di partenza del drill-through.
- Senza filtri: Revenue at risk per segmento Slipping £379,031, Best customers £364,414,
  Recent, occasional £286,555, Lost £135,038 (totale £1,165,038); primo cliente 15749
  (£13,349.90).
- Prima di salvare togli il filtro di drill-through rimasto attivo, altrimenti la pagina si
  apre su un solo segmento.

**4. Retention campaign**
- I tre slicer dei parametri, a tendina con selezione singola e intestazione nascosta.
- Una nota che ricorda che tasso di recupero e costi sono ipotesi, non dati.
- Schede: `Customers Contacted`, `Campaign Cost`, `Campaign Net Return`, `Campaign ROI`
  (unità di visualizzazione: nessuna, così si legge £12,460 e non £12K).
- Linee di `Campaign Net Return` e `Campaign Cost` per `'Recovery Rate'[Value]`: mostrano come
  cambia il risultato al variare del tasso di recupero. In *Formato > Modifica interazioni*
  lo slicer del tasso di recupero non filtra questo grafico.
- Barre di `Strong Offers` e `Light Offers` per segmento.
- Tabella dei clienti attivi con `Recommended Action`, ordinata per revenue_at_risk.

## 6. Da mettere nel repo

- `dashboard/retail_churn.pbix`
- `dashboard/retail_churn.pdf`: *File > Esporta > PDF*, una pagina per pagina del report
- `dashboard/theme.json`, se cambia il tema
