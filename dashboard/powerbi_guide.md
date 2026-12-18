# Guida Power BI Desktop

Cosa fare dopo aver generato i CSV con `.venv/bin/python -m src.dashboard`.
Le etichette del report vanno in inglese, come i CSV.

## 0. Prima di importare

1. **Impostazioni internazionali.** Se Windows è in italiano, Power BI legge `0.5372`
   come 5372 o come testo. Vai in *File > Opzioni e impostazioni > Opzioni > File corrente >
   Impostazioni internazionali* e imposta la lingua di importazione su **Inglese (Stati Uniti)**.
   Fallo prima di importare.
2. **Mappe.** In *Opzioni > Globale > Sicurezza* attiva "Usa gli oggetti visivi Mappa e Mappa
   colorata".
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

Crea una tabella vuota per le misure (*Immetti dati*, chiamala `_Measures`) e metti lì tutte
le misure che seguono.

## 4. Misure DAX

### Panoramica

```DAX
Revenue = SUM ( sales_monthly[revenue] )
Orders = SUM ( sales_monthly[orders] )
Avg Order Value = DIVIDE ( [Revenue], [Orders] )
Customers = COUNTROWS ( customers )
Active Customers (month) = SUM ( sales_monthly[active_customers] )

Revenue PY = CALCULATE ( [Revenue], SAMEPERIODLASTYEAR ( Dates[Date] ) )
Revenue YoY % = DIVIDE ( [Revenue] - [Revenue PY], [Revenue PY] )

Scored Customers = CALCULATE ( [Customers], customers[is_active] = TRUE () )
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

Nel grafico a linee metti `Customer Pct` sull'asse X (tipo *Continuo*, non categorico) e
`Cumulative Revenue Share` sulla Y, con aggregazione "Non riepilogare" o Massimo.

### Rischio churn

```DAX
Revenue at Risk = SUM ( customers[revenue_at_risk] )
```

`revenue_at_risk` vale P(churn) × spesa attesa nei prossimi 12 mesi. È il fatturato che ci si
aspetta di perdere, non il profitto.

Per l'istogramma: clic destro su `churn_probability` > *Nuovo gruppo* > *Intervalli*, ampiezza
0,1.

### Campagna con what-if

*Modellazione > Nuovo parametro > Intervallo numerico*, con "Aggiungi filtro dei dati a questa
pagina" attivo:

| Parametro | Min | Max | Incremento | Predefinito |
| --- | --- | --- | --- | --- |
| Recovery Rate | 0,05 | 0,50 | 0,05 | 0,20 |
| Strong Offer Cost | 10 | 100 | 5 | 40 |
| Light Offer Cost | 0 | 50 | 1 | 10 |

Power BI crea da solo le misure `Recovery Rate Value`, `Strong Offer Cost Value` e
`Light Offer Cost Value`. Il resto replica `src/targeting.py`: margine 30%, l'offerta leggera
recupera metà della forte, si sceglie l'offerta con il valore atteso più alto se è positivo, e
a parità vince la forte.

```DAX
Margin = 0.30
Light Recovery Share = 0.5

Campaign Net Return =
VAR r = [Recovery Rate Value]
VAR cs = [Strong Offer Cost Value]
VAR cl = [Light Offer Cost Value]
RETURN
    SUMX (
        FILTER ( customers, customers[is_active] ),
        VAR base = customers[churn_probability] * customers[clv_12m] * [Margin] * r
        VAR evS = base - cs
        VAR evL = base * [Light Recovery Share] - cl
        RETURN MAX ( 0, MAX ( evS, evL ) )
    )

Strong Offers =
VAR r = [Recovery Rate Value]
VAR cs = [Strong Offer Cost Value]
VAR cl = [Light Offer Cost Value]
RETURN
    COUNTROWS (
        FILTER (
            customers,
            VAR base = customers[churn_probability] * customers[clv_12m] * [Margin] * r
            VAR evS = base - cs
            VAR evL = base * [Light Recovery Share] - cl
            RETURN customers[is_active] && evS > 0 && evS >= evL
        )
    ) + 0

Light Offers =
VAR r = [Recovery Rate Value]
VAR cs = [Strong Offer Cost Value]
VAR cl = [Light Offer Cost Value]
RETURN
    COUNTROWS (
        FILTER (
            customers,
            VAR base = customers[churn_probability] * customers[clv_12m] * [Margin] * r
            VAR evS = base - cs
            VAR evL = base * [Light Recovery Share] - cl
            RETURN customers[is_active] && evL > 0 && evL > evS
        )
    ) + 0

Customers Contacted = [Strong Offers] + [Light Offers]
Campaign Cost = [Strong Offers] * [Strong Offer Cost Value] + [Light Offers] * [Light Offer Cost Value]
Campaign ROI = DIVIDE ( [Campaign Net Return], [Campaign Cost] )

Recommended Action =
VAR base =
    SELECTEDVALUE ( customers[churn_probability] ) * SELECTEDVALUE ( customers[clv_12m] )
        * [Margin] * [Recovery Rate Value]
VAR evS = base - [Strong Offer Cost Value]
VAR evL = base * [Light Recovery Share] - [Light Offer Cost Value]
RETURN
    SWITCH (
        TRUE (),
        NOT SELECTEDVALUE ( customers[is_active] ), "Not scored",
        MAX ( evS, evL ) <= 0, "No action",
        evS >= evL, "Strong offer",
        "Light offer"
    )
```

**Controllo obbligatorio.** Con i valori predefiniti (20%, £40, £10) devi ottenere gli stessi
numeri di Python. Se non tornano, c'è un errore nelle misure o nell'importazione, quasi sempre
il punto decimale.

| Recovery Rate | Strong | Light | Contattati | Costo | Ritorno netto |
| --- | --- | --- | --- | --- | --- |
| 0,20 | 64 | 990 | 1.054 | £12.460 | £8.441 |
| 0,10 | | | 225 | | £1.427 |
| 0,30 | | | 2.029 | | £22.011 |

I CSV arrotondano la probabilità a 4 decimali: al massimo un cliente al confine può cambiare
offerta.

## 5. Le quattro pagine

**1. Overview**
- Schede KPI: `Revenue`, `Customers`, `Avg Order Value`, `Predicted Churn Rate`.
- Linee: `Revenue` per `Dates[Month]`, con `Revenue PY` come seconda serie sullo stesso asse.
- Mappa: `Countries[country]` con dimensione `Revenue`.
- Filtri: anno e paese.

**2. Segments**
- Barre di `Customers` e `Revenue Share` per segmento: due grafici, mai due assi Y.
- Tabella del profilo RFM da `segments_summary`.
- Curva di Pareto.
- Drill-through: nella pagina 3 aggiungi `segment` al riquadro *Drill-through*. Così da un
  segmento si va con clic destro alla lista dei suoi clienti.

**3. Churn risk**
- Istogramma delle probabilità.
- Barre di `Revenue at Risk` per segmento.
- Tabella dei clienti attivi: customer_id, segment, country, churn_probability, clv_12m,
  revenue_at_risk e `Recommended Action`. Ordinala per revenue_at_risk e aggiungi un filtro
  *Primi N* = 50.

**4. Retention campaign**
- I tre slicer dei parametri.
- Schede: `Customers Contacted`, `Campaign Cost`, `Campaign Net Return`, `Campaign ROI`.
- Barre di `Strong Offers` e `Light Offers`.
- Tabella dei clienti con `Recommended Action`.
- Una riga di testo che ricordi che il tasso di recupero è un'ipotesi, non un dato.

## 6. Da mettere nel repo

- `dashboard/retail_churn.pbix`
- uno screenshot per pagina in `dashboard/screenshots/` (`01_overview.png` …)
- facoltativo: *File > Esporta > PDF* in `dashboard/retail_churn.pdf`
