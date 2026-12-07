# Grafy domeny aplikacji

Data: 2026-12-07. Zasada: asystent Versus nie odpowiada z luźnego promptu.
Każda aplikacja ma graf swojej domeny, wybiera wycinek grafu dla zadania i dopiero
ten wycinek trafia do modelu. Dzięki temu model zna pojęcia, granice i kolejność
pytań, a nie dostaje całej dokumentacji ani bazy.

## Kontrakt grafu (wersja 1)

Plik `assistant/graph.json` w repozytorium aplikacji:

```json
{
  "version": 1,
  "app": "osk-control",
  "description": "Mapa domeny dla asystenta",
  "tasks": {
    "monthly-review": {
      "entry": ["task:monthly-review", "metric:margin"],
      "depth": 2,
      "max_nodes": 18
    }
  },
  "nodes": [
    {
      "id": "metric:margin",
      "type": "metric",
      "label": "Marża",
      "summary": "Przychód minus koszty; nie mówi, dlaczego tak wyszło."
    }
  ],
  "edges": [
    { "from": "metric:margin", "to": "concept:margin", "kind": "explains" }
  ]
}
```

Dozwolone typy węzłów: `domain`, `entity`, `metric`, `concept`, `scenario`,
`collection`, `source`, `rule`, `task`.

Dozwolone rodzaje krawędzi: `uses`, `derived_from`, `explains`, `requires`,
`constrained_by`, `cites`, `related_to`, `part_of`, `next_step`.

## Nawigacja

1. Aplikacja wybiera zadanie (`task`) na podstawie intencji użytkownika. Wybór
   jest regułą w kodzie, nie decyzją modelu.
2. Nawigator robi deterministyczny BFS od `entry`, maksymalnie `depth` kroków,
   zatrzymuje się na `max_nodes` (limit 40).
3. Kolejność węzłów wynika z kolejności `entry` i krawędzi w pliku. Ten sam
   graf i to samo zadanie dają ten sam wycinek.
4. Do modelu trafia wycinek: `id`, typ, etykieta, krótkie summary i krawędzie.
   Nie trafia cały graf ani dokumentacja produktu.
5. Model nie wybiera nowych węzłów. Jeśli brakuje danych, mówi „brak danych
   w grafie”, zamiast zgadywać.
6. Każde zadanie ma test: entry istnieje, wycinek zawiera wymagane reguły,
   liczba węzłów nie przekracza limitu, nieznane zadanie kończy się błędem.

## Prywatność

- Węzły grafu to metadane i zasady, nie rekordy klientów. Zakaz: imiona,
  e-maile, telefony, PESEL, numery PKK, treści dokumentów i notatki.
- Dane liczbowe idą osobnym, minimalnym payloadem (np. agregaty miesiąca).
  Graf mówi, jak je czytać; nie zawiera ich.
- Token Versus jest tylko po stronie serwera aplikacji. Przeglądarka nie
  dostaje ani grafu z danymi, ani tokenu.
- Wersja grafu i identyfikatory wycinka mogą trafić do audit logu; treść
  odpowiedzi nie.

## Aplikacje

| Aplikacja | Plik | Zadania | Stan |
| --- | --- | --- | --- |
| OSK Control | `assistant/graph.json` | `monthly-review` | [PR #34](https://github.com/Dremaus/osk-control/pull/34), draft |
| SignalSend | `assistant/graph.json` | `reply-draft`, `variant-draft` | [PR #7](https://github.com/Dremaus/signalsend/pull/7), draft |
| SerwisPro | `assistant/graph.json` | `explain-product`, `draft-work-description` | [PR #11](https://github.com/Dremaus/serwispro/pull/11), draft |
| ePapug | `assistant/graph.json` | `find-source`, `draft-letter` | [PR #6](https://github.com/Dremaus/epapug/pull/6), draft |
| eSkarbonka | `assistant/graph.json` | `explain-rule`, `explain-result` | [PR #2](https://github.com/Dremaus/eskarbonka/pull/2), draft |
| Fleet Tech | `assistant/graph.json` | `explain-diagnostic` | [PR #779](https://github.com/Dremaus/fleet-tech/pull/779), draft; tylko odczyt, przed scaleniem telefon do właściciela |

### OSK Control

Graf obejmuje kursanta, jazdę, instruktora, pojazd, dokument, PKK oraz metryki
miesiąca. Zadanie `monthly-review` wybiera metryki, pojęcie marży i reguły
`aggregates-only`, `no-pii`, `human-decision`. Model nie widzi nazwisk.

### SignalSend

Graf obejmuje lead, kampanię, wariant, bramkę unslop, akceptację człowieka,
wysyłkę, odpowiedź, intencję, suppression i unsubscribe. Zadanie `variant-draft`
prowadzi od kampanii przez bramkę do decyzji człowieka; nie prowadzi do
automatycznej wysyłki.

### SerwisPro

Graf obejmuje zlecenie, klienta, urządzenie, kartę pracy, zdjęcia, podpis,
wycenę, fakturę, FA(3), opcjonalny KSeF i kwoty w groszach. Zadanie
`draft-work-description` zbiera tylko opis pracy i reguły kwotowe; nie wysyła
danych klienta ani plików księgowej.

### ePapug

Graf obejmuje realne kolekcje ePapuga (ustawy, wzory pism, procedury,
orzecznictwo, poradniki) oraz reguły cytowania i zakaz AI widocznego dla
użytkownika. Zadanie `find-source` wybiera kolekcję i identyfikator źródła;
`draft-letter` prowadzi przez wzór, wymagane pola i przegląd autora.

### Fleet Tech

Graf ma opisywać jednostki, alarmy i diagnostykę bez adresów bramek, numerów
seryjnych, tras komend i narzędzi sterowania. Integracja pozostaje zablokowana
do decyzji o telemetrii i telefonu właściciela przed scaleniem.

## Wersjonowanie

- Zmiana produktu, która dodaje pojęcie lub zadanie: nowy węzeł, nowa krawędź,
  test i podniesienie `version` grafu.
- Usunięcie węzła wymaga sprawdzenia zadań, które go używają.
- Versus nie cache'uje grafu aplikacji. Aplikacja wysyła wycinek przy żądaniu.

## Otwarte

- Docelowo Versus może przyjmować pole `graph_slice` w API i renderować je
  wspólnym kodem. Wersja 1 zostawia budowę promptu po stronie aplikacji, bo
  każda aplikacja ma inny stack i inne dane.
- Wspólny walidator grafu dla Pythona i TypeScript jest duplikatem; wydzielenie
  biblioteki to decyzja na fazę 2.

## Skille asystentów

54 skille dla tych asystentów są w `Dremaus/Skill-Master` jako źródło `dremaus`:
`skills/dremaus/`. Kolekcja ma mapę, które skille ładuje dany asystent, oraz
wspólne reguły grafu, PII, zgody człowieka, cytatów i degradacji.

- Katalog: `node bin/skills.mjs info dremaus/osk-assistant-monthly-review`
- Weryfikacja: `npm test` i `npm run validate` w Skill-Master
- Commit dodatku: `0c689a9`, mapa: `0bd483f`

