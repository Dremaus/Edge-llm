/**
 * Jedno źródło kroków samouczka Versus (web, po sparowaniu).
 * Teksty, kolejność, kotwice i warunki ukończenia zmieniaj tylko tutaj.
 */
export const TUTORIAL_STORAGE_KEY = "versus.tutorial.v1";

export const TUTORIAL_STEPS = [
  {
    id: "ask-first",
    title: "Zadaj pierwsze pytanie",
    why: "Tryb online wysyła treść pytania do NVIDIA. Nie wpisuj danych wrażliwych.",
    demoWhy: "To demo statyczne. Odpowiedzi są przygotowane, więc nic nie trafia do modelu ani do serwera.",
    anchor: "composer-input",
    doneWhen: "Wysłano pierwsze pytanie.",
  },
  {
    id: "answer-source",
    title: "Wybierz źródło odpowiedzi",
    why: "Odpowiedź pochodzi z wybranego modelu. Nad odpowiedzią widać, który to był.",
    demoWhy: "W demo odpowiedź jest przygotowana, ale nad wiadomością widać wybrany model.",
    anchor: "model-select",
    doneWhen: "Zmieniono model po pierwszej odpowiedzi.",
  },
  {
    id: "open-repo",
    title: "Otwórz repozytorium",
    why: "Przejrzyj pliki repo i wstaw wybrany plik do czatu.",
    anchor: "open-github",
    doneWhen: "Wyświetlono drzewo repozytorium.",
  },
  {
    id: "change-theme",
    title: "Zmień motyw",
    why: "Jasny lub ciemny — wybór zostaje na tym urządzeniu.",
    anchor: "setting-theme",
    doneWhen: "Zapisano inny motyw w Ustawieniach.",
  },
];
