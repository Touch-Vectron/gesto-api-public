# Gesto Retail API · Ghid de integrare

**Pilot • contract în curs de validare.** Această pagină servește exclusiv documentația.
Nu trimite chei sau cereri API la docs.gesto.app. Înlocuiește pilot.example.invalid din OpenAPI cu domeniul API comunicat separat.
[OpenAPI](https://docs.gesto.app/api/openapi.json) · [Referință](https://docs.gesto.app/api/) · [Pentru agenți](https://docs.gesto.app/api/llms.txt)

Versiune pentru pilot. Rutele de mai jos se folosesc după instalarea versiunii și primirea adresei HTTPS și a cheii. Exemplele au date fictive. Folosește o firmă de test. Emiterea facturii poate trimite e-mail și poate porni automat transmiterea în SPV.

## Prima conexiune

Setează `GESTO_BASE` la adresa primită, inclusiv `/api/v1/public`, fără slash final. Păstrează `GESTO_API_KEY` pe server. Trimite cheia numai în antet. Toate exemplele folosesc căi relative la această bază.

```bash
curl -sS "$GESTO_BASE/me/" -H "X-API-Key: $GESTO_API_KEY"
curl -sS "$GESTO_BASE/locations/" -H "X-API-Key: $GESTO_API_KEY"
```

Verifică firma și permisiunile din `me`. Alege casa din `poses` și folosește gestiunea ei, `inventory_id`. O locație (`branch_id`) poate avea mai multe gestiuni. Exemplu pentru `locations`:

```json
{"inventories":[{"id":7,"name":"Magazin","branch_id":3}],"poses":[{"id":12,"name":"Magazin:1","inventory_id":7,"payment_methods":[{"code":"1","name":"Numerar"},{"code":"2","name":"Card"}]}]}
```

| Cerere | Permisiune | Rezultat |
|---|---|---|
| GET /me/ | Orice cheie activă | Firmă, locații, permisiuni, expirare |
| GET /locations/ | catalog:read | Gestiuni, case și metode de plată |
| GET /poses/12/products/ | catalog:read | Produse, coduri de bare, TVA, preț cu TVA la casa aleasă |
| GET /inventories/7/stock/ | stock:read | Cantitatea curentă pe produs în gestiunea 7 |
| GET /inventories/7/operations/ | operations:read | Bonuri, recepții, avize și transferuri, cu linii și plăți |
| POST /partners/resolve/ | partners:read + partners:write | Client după CUI |
| POST /poses/12/cash-movements/ | cash:write | Intrare sau ieșire de numerar |
| GET /poses/12/cash-journal/ | cash:read | Jurnalul sertarului |
| POST /poses/12/cash-counts/ | cash:write | Monetar pe cupiuri |
| POST /poses/12/z-reports/ | z:write | Înregistrarea raportului Z |
| GET /partners/ | partners:read | Partenerii firmei, cu ID și cod fiscal |
| POST /poses/12/receipts/ | sales:write | Pune bonul în coadă |
| GET /receipts/81/ | sales:write | Starea bonului trimis cu aceeași cheie |
| POST /receptions/ | receptions:write | Creează o recepție confirmată |
| POST /transfers/ | transfers:write | Creează un aviz intern care generează o recepție |
| POST /receipts/81/invoice/ | invoices:write, partners:read, einvoices:write | Emite factura pentru bon |
| POST /receipts/81/einvoice/ | einvoices:write | Cere exportul unei facturi eligibile |

Produsele, stocurile, operațiunile și partenerii au pagini de maximum 200 de înregistrări. Folosește valoarea `next` în `?after=...` până la `null`. Cursorul parcurge ID-urile. La operațiuni, filtrarea după permisiuni și tip poate lăsa o pagină goală. Continuă și când `items` este gol dacă `next` are o valoare. Reia de la prima pagină pentru a vedea modificările înregistrărilor existente. Operațiunile care ating o gestiune neautorizată sunt omise.

```json
{"items":[{"id":42,"code":"101","name":"Pâine","barcodes":["00123456"],"active":true,"unit":"buc","vat":"11.00","price":"5.25"}],"next":null}
```

Leagă produsul prin `id`. Păstrează codurile de bare ca text. Un preț `null` înseamnă că lipsește prețul. Trimite la vânzare doar produse active, cu PLU unic, departament cu cod și TVA configurat. Stocul este de forma `{"items":[{"product_id":42,"qty":"15.2500"}],"next":null}`.

## Bon cu plată mixtă

Aplicația POS emite bonul fiscal. Gesto înregistrează vânzarea și aplică regulile de stoc ale produselor la procesare. Nu trimite o a doua scădere de stoc. Folosește ora locală a României, fără offset, în ultimele 24 de ore sau 7 zile cu `sales:backfill`. Sunt tolerate cel mult 5 minute în viitor. Înlocuiește data, identificatorii și codurile de plată cu cele reale din test.

```bash
curl -i "$GESTO_BASE/poses/12/receipts/" \
  -H "X-API-Key: $GESTO_API_KEY" -H "Content-Type: application/json" \
  -H "Idempotency-Key: POS-12-20261215-41" \
  -d '{
    "document_no":41, "date":"2026-12-15T12:35:10",
    "lines":[{"product_id":42,"qty":"2","price":"5.25"}],
    "payments":[{"code":"1","amount":"5.00"},{"code":"2","amount":"5.50"}]
  }'
```

`document_no` este între 1 și 999999. Prețul unitar final include TVA și are cel mult două zecimale. Cantitatea este pozitivă, cu cel mult patru zecimale. Totalul plăților trebuie să egaleze suma liniilor rotunjite la ban, jumătățile în sus. Grupează încasările pe cod. Sunt acceptate până la 500 de linii și 30 de metode. Include reducerile direct în prețul unitar final. Pentru corecții vezi „Retur și storno”.

Pentru RO pe bon adaugă `"customer_id":93` în corp, cu ID din `/partners/` și cod fiscal completat. Ai nevoie și de `partners:read`.

HTTP 202 înseamnă că bonul a intrat în coadă. Exemplu:

```json
{"receipt_id":81,"status":"pending","processed":false,"operation_id":null,"documentNo":41}
```

Verifică `GET /receipts/81/` după câteva secunde. La `done`, salvează `operation_id` pentru reconciliere. La `rejected`, verifică documentul cu echipa Gesto. Cât timp este `pending`, continuă verificarea fără să creezi alt bon.

Alege un identificator stabil și unic pentru fiecare bon pe casă, până la 100 de litere ASCII, cifre, puncte, cratime sau underscore. La timeout retrimite exact același corp și aceeași cheie de idempotență. Răspunsul repetat are HTTP 200. Un corp schimbat sau două bonuri diferite pe aceeași casă în aceeași secundă produc 409. Păstrează ora originală și cere reconciliere. Nu retrimite bonul pe alt canal. La rotația cheii API, rezolvă mai întâi bonurile în așteptare.

## Lucrul offline și identificarea bonului

La prima trimitere, fereastra obișnuită este de 24 h. Cu permisiunea suplimentară `sales:backfill` poți trimite bonuri din ultimele 7 zile. Folosește data fiscalizării, ora României. Salvează local corpul și cheia înainte de prima încercare. După reconectare, procesează coada în ordine cronologică, începând cu cele mai vechi bonuri. Retrimiterea identică a unui bon deja acceptat returnează starea și după expirarea ferestrei, pe aceeași cheie API și același POS. Pentru un bon nou prea vechi, păstrează originalul pentru reconciliere și oprește reluările automate la 422.

Pe lângă `document_no`, poți trimite `"fiscal_no":"000041","serial":"ABC-001"`. Ambele sunt texte de maximum 64 de caractere, cu litere ASCII, cifre, punct, cratimă sau underscore. Numărul fiscal acceptă și slash. Gesto le întoarce și la citirea stării. Ele servesc reconcilierii. Identitatea POS-ului și ruta de stoc provin în continuare din configurarea Gesto.

Limita configurată este **120 de cereri/minut pe IP**, cu un vârf de 30 peste ritmul normal. Include verificările de stare. Împarte bugetul între casele din spatele aceluiași IP. La 429, așteaptă progresiv, de exemplu 2, 4, 8 secunde cu o mică variație aleatorie, apoi reia cu aceleași date.

## Retur și storno

Folosește aceeași rută `POST /poses/12/receipts/`, cu `sales:write` și `refunds:write`. Așteaptă `done` pentru original. Folosește o **cheie de idempotență nouă** pentru fiecare document de corecție. Păstreaz-o la reluări. Exemplu pentru returul unei unități din bonul 81:

```json
{"document_no":42,"date":"2026-12-15T13:05:00","correction":"return","original_receipt_id":81,"lines":[{"product_id":42,"qty":"1","price":"5.25"}],"payments":[{"code":"1","amount":"5.25"}]}
```

Trimite cantități, prețuri și rambursări pozitive. Gesto inversează cantitățile și plățile la import. Nu trimite separat o intrare de stoc sau o ieșire din sertar pentru aceeași rambursare. `return` permite și un retur parțial. Pentru a inversa integral un bon necorectat, folosește `"correction":"storno"` și toate liniile. Este o operațiune compensatoare, cu dată ulterioară și număr propriu.

Originalul trebuie să fie al aceleiași chei, case și gestiuni. Păstrează același client, produse, prețuri unitare și cote TVA. Gesto rezervă cantitățile și sumele la acceptare. O depășire, un bon deja facturat sau o nouă corecție a unui storno dau 409. Pentru o corecție respinsă de procesator, cere reconciliere înainte de altă încercare. Facturarea automată a bonurilor corectate este blocată.

## Client nou cu CUI

`POST /partners/resolve/` primește `{"cui":"RO18547290"}`. Exemplul este pentru simulare. Răspunsul conține `id`, `name`, `ro`. Refolosește `id` în `customer_id`. O asociere existentă dă 200, una nouă 201. CUI-ul trebuie să fie românesc și valid. Pentru firme noi este necesară verificarea prin ANAF. Dacă serviciul nu confirmă datele, verifică partenerul în Gesto. Evită crearea unui client fictiv pentru a debloca bonul.

## Numerar și raport Z

Pentru cele trei scrieri de mai jos, folosește câte o cheie `Idempotency-Key` stabilă ca la bonuri. Trimite sumele ca **numere întregi în bani** și ora locală în ultimele 7 zile. Primești `{"id":71}` cu 201 la înregistrare și 200 la reluarea identică. O referință refolosită cu altă cheie dă 409.

**Mișcare în sertar** · `POST /poses/12/cash-movements/`

```json
{"at":"2026-12-15T08:00:00","direction":"in","amountBani":10000,"reference":"IN-20261215-1","reason":"Fond de rest"}
```

Pentru o ieșire folosește `out` și o sumă pozitivă. Alege o referință unică pe casă. Verifică jurnalul prin `GET /poses/12/cash-journal/` cu paginare. Aceste mișcări au jurnal propriu, separat de vânzări, registrul contabil al locației și raportul Z.

**Numărare fizică** · `POST /poses/12/cash-counts/`

```json
{"at":"2026-12-15T21:59:00","totalBani":10000,"expectedBani":10000,"items":[{"den":"den_50","qty":2}]}
```

Listează o singură dată fiecare cupiură. `den_50` înseamnă 50 lei, `den_0_5` înseamnă 50 bani. Lista completă este în OpenAPI. Totalul trebuie să rezulte din numărare. `expectedBani` este opțional și reprezintă soldul așteptat.

După salvare, Gesto verifică totalurile și poate semnala diferențele. Dacă firma are activată închiderea de zi prin Facturion, Gesto programează și trimiterea monetarului. HTTP 201 confirmă salvarea în Gesto. Retrimiterea identică (HTTP 200) nu repetă verificarea sau trimiterea către Facturion.

**Raport Z deja emis** · `POST /poses/12/z-reports/`

```json
{"at":"2026-12-15T22:00:00","zNo":"123","receipts":1,"totalBani":1210,"vat":[{"group":1,"rate":21,"netBani":1000,"vatBani":210}],"media":[{"code":1,"name":"Numerar","amountBani":1210}]}
```

`zNo` este unic pe POS. `firstAt` poate indica ora primului bon. `group` și `code` sunt poziții numerice de la 1 la 8 în raportul casei. Configurează corespondența cu metodele de plată înainte de import. Verifică separat că baza plus TVA și suma plăților dau totalul Z. Trimiterea Z înregistrează raportul în Gesto fără a genera din nou vânzările.

## Recepții și transferuri

Adaugă `Content-Type: application/json` și `Idempotency-Key` unic de 1–64 caractere ASCII imprimabile. Pentru aceste două rute, protecția la retrimitere este de 24 de ore pe cheia API. După acest interval verifică documentele înainte de o nouă încercare.

`POST /receptions/` folosește ID-ul furnizorului din Gesto și prețul de achiziție al liniei.

```json
{"inventoryId":7,"partnerId":93,"documentDate":"2026-12-15T10:00:00","relatedDocumentNo":"F-37","relatedDocumentDate":"2026-12-15","lines":[{"product_id":42,"qty":"12","opPrice":"3.50"}]}
```

`POST /transfers/` cere acces la ambele locații. Partenerul trebuie configurat în Gesto ca locație proprie, cu recepție automată la destinația indicată. Trimite doar product_id și qty pe linie. Prețul de stoc este calculat de Gesto. Gesto verifică potrivirea înainte să numeroteze avizul.

```json
{"inventoryId":7,"partnerId":104,"destinationBranchId":5,"documentDate":"2026-12-15T11:00:00","lines":[{"product_id":42,"qty":"4"}]}
```

Răspunsul include `id` și `generatedReceptionPending`. Dacă al doilea câmp este adevărat, verifică ulterior recepția la destinație. Nu o crea manual. HTTP 201 indică document nou, iar `existing:true` indică o recepție găsită deja.

## Facturare

După `done`, folosește `receipt_id` și aceeași cheie API. Pentru `POST /receipts/81/invoice/`:

```json
{"companyId":93,"delegate":{"name":"Ana Pop"},"invoiceDate":"15/12/2026"}
```

Păstrează `invoiceNo`. Dacă `einvoiceQueued` este adevărat, transmiterea e deja programată. Dacă e fals, verifică furnizorul și configurarea firmei. Pentru o factură eligibilă care necesită export manual, trimite `{}` la `POST /receipts/81/einvoice/`. Confirmarea exportului nu certifică acceptarea de către ANAF. Verifică rezultatul în Gesto. După un timeout la facturare verifică factura înainte de a repeta cererea.

## Erori

La 401 verifică cheia, la 403 permisiunile, la 404 identificatorii și accesul la locație. La 400 sau 422 corectează datele. La 409 verifică starea documentului. La 429 așteaptă înainte să reiei. La 5xx păstrează corpul și cheia de idempotență. Pentru suport trimite ruta, ora, codul HTTP și antetul de răspuns `X-Request-ID`. Păstrează cheia API confidențială.

## Lucrul cu un agent de programare

Descarcă `openapi.json`, `integration-guide.md` și `llms.txt` de la https://docs.gesto.app/api/. Contractul OpenAPI 3.1 folosește un server demonstrativ. Configurează originea HTTPS primită de la Gesto. Evită dublarea prefixului `/api/v1/public`. Exemplele pentru clienți recomandă șiruri zecimale și date explicite, inclusiv acolo unde serverul acceptă și alte reprezentări. Verifică toate permisiunile din `x-required-scopes`. Pentru `customer_id` verifică suplimentar `partners:read`.

### Prompt de pornire

> Implementează un client Gesto Retail pe server, folosind ghidul și OpenAPI. Începe cu un test offline pe date fictive. Ia GESTO_BASE și GESTO_API_KEY din mediul de execuție. Nu afișa antetul de autentificare. Verifică prin GET /me/ firma așteptată, apoi citește locațiile și catalogul. Oprește-te la orice nepotrivire. Folosește tipuri zecimale exacte. Separă citirile de comenzile de scriere. Persistă cererea și cheia de idempotență înainte de prima încercare. Nu efectua scrieri fără aprobare explicită. Pentru facturare și SPV solicită o confirmare separată. Returnează un raport cu testele, identificatorii și erorile fără date personale sau chei.

### Python · catalog paginat

Exemplul necesită Python 3 și `requests`. Setează `GESTO_COMPANY_ID`, `GESTO_DB_SOURCE` și `GESTO_POS_ID` la valorile confirmate pentru firma de test. Niciun exemplu de client nu scrie date.

```python
import os
from decimal import Decimal
import requests

base = os.environ["GESTO_BASE"].rstrip("/")
if not base.startswith("https://"):
    raise ValueError("HTTPS required")

def read(path, **params):
    r = requests.get(base + path, params=params, timeout=(5, 20), allow_redirects=False,
                     headers={"X-API-Key": os.environ["GESTO_API_KEY"]})
    if r.status_code != 200:
        raise RuntimeError(r.status_code, r.headers.get("X-Request-ID"))
    return r.json()

me = read("/me/")
company = me["company"]
if (company["company_id"] != int(os.environ["GESTO_COMPANY_ID"])
        or company["db_source"] != os.environ["GESTO_DB_SOURCE"]
        or "catalog:read" not in me["scopes"]):
    raise RuntimeError("Unexpected tenant or scope")
pos = int(os.environ["GESTO_POS_ID"])
if not any(p["id"] == pos for p in read("/locations/")["poses"]):
    raise RuntimeError("POS unavailable")
cursor = 0
while True:
    page = read(f"/poses/{pos}/products/", after=cursor)
    for p in page["items"]:
        if p["active"] and p["price"] is not None:
            print(p["id"], Decimal(p["price"]))
    if page["next"] is None:
        break
    if page["next"] <= cursor:
        raise RuntimeError("Invalid cursor")
    cursor = page["next"]
```

### TypeScript · verificarea unui bon deja trimis

Pe server, cu Node.js 20+ și tipurile Node. Folosește `receipt_id` salvat împreună cu identificatorul firmei și referința cheii originale. Rulează funcția după verificarea identității. La expirarea așteptării, programează o nouă citire.

```typescript
type Receipt = {
  status: "pending" | "done" | "rejected";
  receipt_id: number; operation_id: number | null; processed: boolean;
};

export async function pollReceipt(id: number): Promise<Receipt> {
  const base = process.env.GESTO_BASE?.replace(/\/$/, "");
  const key = process.env.GESTO_API_KEY;
  if (!base?.startsWith("https://") || !key || !Number.isSafeInteger(id) || id < 1)
    throw new Error("Invalid configuration");
  for (const delay of [0, 2000, 4000, 8000, 16000]) {
    await new Promise(resolve => setTimeout(resolve, delay));
    const r = await fetch(`${base}/receipts/${id}/`, {
      headers: {"X-API-Key": key}, redirect: "error", signal: AbortSignal.timeout(10000)
    });
    if (!r.ok) throw new Error(`${r.status} ${r.headers.get("X-Request-ID")}`);
    const value = await r.json() as Receipt;
    if (value.receipt_id !== id) throw new Error("Unexpected receipt");
    if (value.status === "done" && value.processed && value.operation_id) return value;
    if (value.status === "rejected") throw new Error("Reconcile rejected receipt");
    if (value.status !== "pending") throw new Error("Unexpected state");
  }
  throw new Error("Still pending. Schedule another GET.");
}
```

### Verificări de acceptanță

1. Simulează două pagini de produse și o poziție cu preț lipsă. Codul `00123456` își păstrează zerourile. Pagina finală are `next: null`.
2. Pe date fictive, 2 × 5,25 = 10,50 lei. Numerar 5,00 și card 5,50 se potrivesc. Card 5,49 trebuie refuzat. Pentru 0,5 × 1,01, valoarea liniei este 0,51.
3. Simulează pierderea răspunsului după trimitere. Retrimiterea păstrează cheia și corpul. Două răspunsuri pentru același bon trebuie să indice același `receipt_id`, cu o singură operațiune finală.
4. Verifică separat `pending`, `done`, `rejected` și 409. Niciuna dintre ultimele două situații nu generează o nouă cheie. O cheie fără permisiune primește 403. O gestiune din afara accesului primește 404.
5. Într-un mediu de test aprobat, pornește de la 15,25 bucăți ale unui articol simplu cu stoc, fără rețetă și fără mișcări simultane. După procesarea vânzării de două bucăți verifică 13,25 și o singură operațiune. Rapoartele zilnice pot avea întârziere.
6. Simulează facturarea și exportul. Dacă `einvoiceQueued` este adevărat, clientul nu mai solicită exportul. Nu utiliza SPV real pentru un test.
