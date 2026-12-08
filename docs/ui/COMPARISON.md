# Porównanie interfejsów czatu LLM

Data sprawdzenia wszystkich źródeł: **2026-12-07**. Zakres: 17 produktów.
Metoda: lektura oficjalnej dokumentacji produktu i pomocy; tam, gdzie producent
nie dokumentuje szczegółu, wprost zapisano „nie potwierdzono”. Nie kopiujemy
logotypów, palet kolorów ani charakterystycznego wyglądu — opis dotyczy
zachowania interfejsu i wzorców interakcji, nie warstwy wizualnej.

Legenda wymiarów: **pierwszy ekran**, **composer** (załączniki, głos, skróty),
**model** (wybór i widoczność), **streaming/stop**, **cytaty**, **bloki kodu**,
**historia**, **błędy/limity/offline**, **mobile**, **dostępność**, **ciemny motyw**.

Numery `[Sx]` prowadzą do tabeli źródeł na końcu dokumentu (URL + data).

---

## 1. ChatGPT

- **Pierwszy ekran**: pusty czat z composerem na dole; brak wyboru modelu jako
  osobnego kroku startowego — model wybiera się w composerze. [S3]
- **Composer**: „+” → „Add photos & files”; obsługuje dokumenty, arkusze,
  prezentacje, obrazy i audio; wklejenie obrazu ze schowka też działa. [S1]
  Głos: „Start Voice” w composerze (web) albo ikona Voice w pasku wiadomości
  (iOS/Android), plus osobne „Dictate”. [S2]
- **Model**: wybór modelu i poziomu rozumowania jest w composerze (od 04.2026),
  a od 06.2026 etykiety to m.in. Instant / Medium / High; na iOS/Android picker
  jest na górze rozmowy. [S3]
- **Streaming/stop**: odpowiedź jest streamowana; przerwanie i ponowienie opisane
  w release notes (uproszczone menu retry pod odpowiedzią). [S3]
- **Cytaty**: nie potwierdzono w przywołanych źródłach.
- **Bloki kodu**: blok ma etykietę języka, kopiowanie, edycję, pełny ekran oraz
  Code/Preview; dla Pythona „Run” z konsolą i „Stop”. [S5]
- **Historia**: lista rozmów w sidebarze; brak potwierdzenia szczegółów
  w przywołanych dokumentach. [S3]
- **Błędy/limity**: limity planu i uploadu opisane liczbowo (np. 80 plików / 3 h,
  3 pliki dziennie na Free); przy przekroczeniu limitu ChatGPT pokazuje błąd. [S1]
- **Mobile**: web i aplikacje iOS/Android; ustawienia wyglądu per urządzenie. [S4]
- **Dostępność**: osobne ustawienie kontrastu (System / Medium / Increased) i
  skalowanie tekstu w aplikacji Windows; ustawienia nie synchronizują się
  w całości między urządzeniami. [S4]
- **Ciemny motyw**: System / Light / Dark, niezależnie od akcentu i kontrastu. [S4]

## 2. Claude

- **Pierwszy ekran**: czat z composerem; projekty i artefakty jako osobne
  obszary (sidebar / panel obok rozmowy). [S8][S9]
- **Composer**: „+” w lewym dolnym rogu otwiera m.in. „Add files or photos”;
  `/` otwiera menu poleceń. [S7]
- **Model**: zmiana modelu, effort i thinking jest w ustawieniach osobistych;
  wybór jest widoczny w rozmowie (pozycja „Change the model, effort, and thinking
  settings”). [S10]
- **Streaming/stop**: nie potwierdzono w oficjalnej dokumentacji; znane jest
  zatrzymywanie w Claude Code (`Esc`), nie w claude.ai. [S10]
- **Cytaty**: nie potwierdzono w przywołanych źródłach.
- **Bloki kodu**: artefakty mają panel z podglądem kodu, kopiowaniem i
  pobieraniem (wersja legacy); w czacie kopiowanie całej odpowiedzi jest
  standardem, bloki kodu mają własną ikonę kopiowania (opis w zgłoszeniu
  w repozytorium Anthropic). [S8][S7]
- **Historia**: projekty grupują rozmowy; Free ma limit 5 projektów. [S9]
- **Błędy/limity**: limity planów opisane przy funkcjach; brak jednego
  publicznego opisu stanu błędu w czacie.
- **Mobile**: iOS/Android tworzą i edytują artefakty, ale udostępnianie wymaga
  web/desktop. [S8]
- **Dostępność**: udokumentowana nawigacja klawiaturą i czytnikiem po artefaktach
  (Tab/Shift+Tab, Escape, F6), `prefersReducedMotion`, motywy dla daltonistów
  w Claude Code; czcionki OpenDyslexic i Atkinson Hyperlegible Next w ustawieniach
  wyglądu. [S7][S6][S10]
- **Ciemny motyw**: System / Light / Dark + wybór fontu interfejsu i odpowiedzi. [S6]

## 3. Gemini

- **Pierwszy ekran**: `gemini.google.com`, pole promptu na dole; model i narzędzia
  w tym samym pasku (na webie picker u dołu, w aplikacji mobilnej „+” obok pola). [S11][S15]
- **Composer**: „Add files” obok pola; Canvas uruchamiany z paska narzędzi;
  upload plików i obrazów w tym samym composerze. [S13]
- **Model**: Auto domyślnie; ręczny wybór modelu i poziomu thinking (Low/Medium/
  High) z menu przy polu; wybór trzyma się w danej rozmowie. [S11]
- **Streaming/stop**: nie potwierdzono w przywołanych źródłach.
- **Cytaty**: „Sources” na dole odpowiedzi oraz cytowania w treści; panel boczny
  z linkami, także do plików użytkownika i Workspace. [S12]
- **Bloki kodu**: Canvas ma widok Code, konsolę i historię zmian; brak
  potwierdzenia przycisku kopiowania przy bloku w zwykłym czacie. [S13]
- **Historia**: lista rozmów i wyszukiwanie w aplikacji; brak szczegółów
  w przywołanych źródłach.
- **Błędy/limity**: po wyczerpaniu limitu rozmowa przechodzi na szybszy,
  lżejszy model; można dokupić AI credits. [S11]
- **Mobile**: aplikacje iOS/Android; motyw zależy od motywu systemu. [S14]
- **Dostępność**: nawigacja klawiaturą i czytnikiem po standardowych rolach;
  oficjalna dokumentacja nie opisuje skrótów czatu poza aplikacją Mac. [S15]
- **Ciemny motyw**: System / Light / Dark w ustawieniach web; mobile dziedziczy
  z systemu. [S14]

## 4. Microsoft Copilot

- **Pierwszy ekran**: Copilot Chat po zalogowaniu; „Home” ma stopniowo zastąpić
  dotychczasowy start (rollout). [S16]
- **Composer**: „Add and manage sources” / „Change data sources” w polu wiadomości;
  dyktowanie i Copilot Voice z ikony w composerze. [S16][S17]
- **Model**: brak publicznego pickera modeli w Copilot Chat — o odpowiedzi decyduje
  złożoność promptu (agenci Researcher/Analyst). [S19]
- **Streaming/stop**: łańcuch myśli pokazywany przy złożonych promptach
  („View more”); brak potwierdzenia przycisku stopu.
- **Cytaty**: cytowania w treści (hover → otwarcie źródła, „Ask Copilot”,
  „More actions”) oraz lista „Sources” na dole odpowiedzi. [S16]
- **Bloki kodu**: nie potwierdzono w przywołanych źródłach.
- **Historia**: wątki czatu; cytowania zapytań web są widoczne 24 h. [S19]
- **Błędy/limity**: limity zależą od licencji i regionu; funkcje voice wymagają
  kwalifikującej subskrypcji. [S17]
- **Mobile**: aplikacja mobilna ma „Speak”, transkrypcję i sterowanie głosem. [S18]
- **Dostępność**: dyktowanie i „Read aloud” opisane jako funkcje dostępności
  (TTS po stronie klienta). [S17]
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 5. Perplexity

- **Pierwszy ekran**: pole wyszukiwania z trybami (Search / Research) i menu
  modelu; brak osobnego przełącznika Pro Search — działa automatycznie. [S20]
- **Composer**: „+” w polu → m.in. Deep Research, „Use a plugin”; upload plików
  i zdjęć w planach płatnych. Focus mode i wybór źródeł zniknęły z paska —
  źródła dobiera klasyfikator zapytania. [S20][S21][S23]
- **Model**: menu modelu z opcją „Best” (automatyczny wybór) lub konkretny model;
  zmianę można zrobić w trakcie sesji. [S20][S21]
- **Streaming/stop**: nie potwierdzono w przywołanych źródłach.
- **Cytaty**: numerowane przypisy w każdej odpowiedzi; etykiety źródeł i
  „Understanding source labels”. [S20][S22]
- **Bloki kodu**: Research może uruchamiać kod i tworzyć wykresy (plany płatne). [S20]
- **Historia**: sesje z kontekstem follow-up; brak szczegółów listy w źródłach.
- **Błędy/limity**: po wyczerpaniu Pro Search odpowiedź spada do basic search;
  limity zależne od planu. [S20]
- **Mobile**: aplikacja iOS/Android używa Pro Search automatycznie. [S20]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 6. Mistral Le Chat (obecnie Vibe)

- **Pierwszy ekran**: czat z polem promptu; Le Chat został przemianowany na Vibe,
  a zakładka Chat jest wygaszana na rzecz Work. [S27][S26]
- **Composer**: „+” → Upload Files, drag & drop, folder; `+` lub `/` otwiera
  Canvas. [S25]
- **Model**: wybór modelu w rozmowie; brak publicznego opisu pickera w nowym
  Work (dokumentacja opisuje głównie tryby). [S24][S27]
- **Streaming/stop**: Research pokazuje postęp i „Cancel” w widgecie. [S26]
- **Cytaty**: web search z cytowaniami w treści; raport Research ma listę źródeł. [S24][S26]
- **Bloki kodu**: Canvas: edycja, wersje, podgląd, eksport, kopiowanie treści. [S25]
- **Historia**: rozmowy i projekty; brak szczegółów w przywołanych źródłach.
- **Błędy/limity**: limity planu; Research może poprosić o doprecyzowanie, gdy
  pytanie jest zbyt szerokie. [S25][S26]
- **Mobile**: Vibe działa na web, mobile, w edytorze i terminalu. [S27]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 7. DeepSeek

- **Pierwszy ekran**: `chat.deepseek.com` z polem promptu i przełącznikiem
  DeepThink (Think / Non-Think). [S31]
- **Composer**: upload obrazów i dokumentów (PDF, Word, PowerPoint) z
  wyodrębnieniem tekstu; przycisk web search. [S28][S29]
- **Model**: dwa modele w API (`deepseek-flash`, `deepseek-v4-pro`), a w czacie
  praktycznie jeden przełącznik trybu myślenia; poziom effort w API
  (low/high/max). [S30][S31]
- **Streaming/stop**: brak potwierdzenia przycisku stopu; demo pokazuje
  „continue generation” i „regenerate”. [S28]
- **Cytaty**: web search zwraca cytowania; odpowiedź ma bloki `text` z
  `citations` i karty wyników wyszukiwania. [S28]
- **Bloki kodu**: Markdown z Mermaid; brak potwierdzenia kopiowania per blok. [S28]
- **Historia**: tytuły rozmów, zmiana nazwy, usuwanie, import/eksport historii. [S28]
- **Błędy/limity**: thinking domyślnie włączone; przy tools trzeba odesłać
  `reasoning_content`, inaczej API zwraca 400. [S30]
- **Mobile**: aplikacja iOS/Android z sync historii i trybem głosowym. [S29]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: demo ma motyw jasny i ciemny; brak potwierdzenia dla
  produkcyjnego czatu. [S28]

## 8. Grok

- **Pierwszy ekran**: `grok.com` (nie `grok.x.ai` — część funkcji nie działa). [S33]
- **Composer**: upload PDF, obrazów, arkuszy, kodu i audio w czacie; voice chat
  z przycisku fali dźwiękowej, dyktowanie z mikrofonu. [S32][S34]
- **Model**: wybór modelu w czacie; brak publicznego opisu listy w źródłach.
- **Streaming/stop**: przycisk „Stop” zastępuje „Send” w trakcie pracy agenta. [S34]
- **Cytaty**: nie potwierdzono w przywołanych źródłach.
- **Bloki kodu**: nie potwierdzono w przywołanych źródłach.
- **Historia**: rozmowy i projekty; brak szczegółów w źródłach.
- **Błędy/limity**: jeden tygodniowy pool na wszystkie produkty; po limicie
  funkcje płatne pauzują, jest Usage z paskiem i datą resetu oraz Extra Usage
  Credits. [S33]
- **Mobile**: iOS/Android; Companions tylko iOS. [S32][S33]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 9. Meta AI

- **Pierwszy ekran**: „Ask Meta AI” na dole; tryb (Instant / Thinking / Shopping)
  w prawym dolnym rogu. [S35]
- **Composer**: „Select” → „Add media or files”; kamera i biblioteka zdjęć
  w aplikacji; voice przez „Voice” przed wysłaniem. [S35]
- **Model**: brak pickera modeli — wybiera się tryb odpowiedzi, nie model. [S35]
- **Streaming/stop**: brak potwierdzenia; voice ma „Mute” i „Stop”. [S36]
- **Cytaty**: nie potwierdzono w przywołanych źródłach.
- **Bloki kodu**: „coding assistance” wymienione, bez opisu bloków kodu. [S35]
- **Historia**: zapis historii po zalogowaniu; powrót przez sidebar (web) lub
  „History” (mobile). [S35]
- **Błędy/limity**: brak potwierdzenia; dokumentacja mówi o regionalnych
  ograniczeniach dostępności funkcji. [S35]
- **Mobile**: pełna ścieżka w aplikacji, w tym obraz i wideo („vibes”). [S35]
- **Edycja dokumentów**: Canvas w „Create” z wersjami i pływającym toolbaru
  (Ask Meta AI, Imagine); edycja w czacie jest wersjonowana automatycznie. [S37]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 10. Poe

- **Pierwszy ekran**: lista botów i „Explore”; domyślny bot ustawiany w Settings. [S38]
- **Composer**: załączanie plików i obrazów do czatu z botem; brak potwierdzenia
  dyktowania.
- **Model**: modelem jest bot; wybór bota = wybór modelu, a „Assistant” sam
  routuje zapytania (GPT dla ogólnych, Nano Banana dla obrazów). [S39]
- **Streaming/stop**: nie potwierdzono w przywołanych źródłach.
- **Cytaty**: Poe opisuje „AI-powered search”, ale nie format cytowań. [S38]
- **Bloki kodu**: boty mogą wykonywać kod (Canvas); brak opisu kopiowania bloków.
- **Historia**: czaty w sidebarze, usuwanie pojedynczych wiadomości i całej
  historii, tymczasowe czaty bez zapisu. [S38]
- **Błędy/limity**: system punktów — koszt widoczny przy botcie, budżet na
  wiadomość, historia punktów; przy przekroczeniu kontekstu Poe powiadamia. [S38]
- **Mobile**: iOS/Android, czaty grupowe do 200 osób. [S38]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: Dark / Light / System w Settings → Appearance. [S38]

## 11. HuggingChat (Chat UI)

- **Pierwszy ekran**: czat z wyborem modelu; modele wykrywane z
  `${OPENAI_BASE_URL}/models`. [S40]
- **Composer**: obraz na modelach multimodalnych, narzędzia MCP z menu „+”,
  transkrypcja głosu przez Whisper (`TRANSCRIPTION_MODEL`). [S40][S41]
- **Model**: lista modeli z ikoną providera i przełącznikiem providera per model;
  alias „Omni” routuje requesty (multimodal / agentic / default). [S41][S42]
- **Streaming/stop**: „immediate stop on abort”, haptyka przy pierwszym tokenie,
  streamowane reasoning w zwijanym widoku. [S42]
- **Cytaty**: źródła pod odpowiedzią z RAG (Open WebUI: źródła pod odpowiedzią);
  w Chat UI brak potwierdzenia formatu cytowań. [S40]
- **Bloki kodu**: przycisk kopiowania przy wiadomości użytkownika; brak
  potwierdzenia kopiowania per blok kodu. [S42]
- **Historia**: sidebar z edycją tytułu dwuklikiem, kebab z edycją/usuwaniem. [S42]
- **Błędy/limity**: brak potwierdzenia w źródłach.
- **Mobile**: duże cele dotykowe w nagłówku, brak kurczenia tekstu, haptyka. [S42]
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: wsparcie jasny/ciemny w Chat UI. [S40]

## 12. Kagi Assistant

- **Pierwszy ekran**: „znajomo wyglądający” landing z polem promptu, mikrofonem,
  dropdownem modelu i przełącznikiem web access pod polem. [S43]
- **Composer**: spinacz lub ⌘/Ctrl+U, limit 30 MB; wklejenie URL pobiera stronę. [S43]
- **Model**: lista modeli pod polem promptu, z rekomendacjami i filtrem planu;
  model można zmienić w środku wątku. [S43]
- **Streaming/stop**: brak potwierdzenia.
- **Cytaty**: web access przez Kagi Search; brak opisu formatu cytowań w źródłach.
- **Bloki kodu**: podświetlanie składni; brak potwierdzenia kopiowania. [S43]
- **Historia**: wątki z nazwą, pin, foldery, eksport MD/JSON, link do udostępnienia;
  domyślnie usuwane po 24 h bezczynności. [S43]
- **Błędy/limity**: limity planu (modele Ultimate vs All); brak opisu stanu błędu. [S43]
- **Mobile**: osobne ustawienie trybu asystenta dla mobile i desktop. [S43]
- **Tryby badań**: Kagi Research to „meta model” z ok. 15 rolami agentów
  (research, librarian, interpreter); Quick działa poniżej 5 s. [S44]
- **Dostępność**: skróty klawiaturowe; brak opisu czytnika ekranu.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 13. Open WebUI

- **Pierwszy ekran**: czat z pickerem modeli; można wybrać dwa modele i porównać
  odpowiedzi obok siebie. [S46]
- **Composer**: `+`/`#`/`@`/`$`/`:` otwierają menu kontekstu (pliki, wiedza, URL,
  YouTube, modele, skille, emoji); model controls (np. thinking) obok pickera. [S45][S46]
- **Model**: wyszukiwalny picker, tagi, `/model <id>`; wybór zapisany w czacie;
  model controls nadpisują parametry. [S46]
- **Streaming/stop**: brak potwierdzenia przycisku stopu w źródłach.
- **Cytaty**: źródła pod odpowiedzią, klik otwiera plik w nowej karcie na
  cytowanej stronie, hover na markerze pokazuje kartę źródła; numeracja stała
  w obrębie czatu. [S47]
- **Bloki kodu**: brak potwierdzenia w źródłach.
- **Historia**: foldery/projekty z domyślnym modelem i wiedzą; wyszukiwanie. [S45]
- **Błędy/limity**: przy błędzie pobrania linku komunikat nazywa link; limity
  kontekstu Ollamy opisane jawnie (4096 tokenów przy małym VRAM). [S47]
- **Mobile**: nie potwierdzono w przywołanych źródłach.
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 14. LibreChat

- **Pierwszy ekran**: czat z pickerem endpointów/modeli; „model specs” mogą
  zastąpić standardowy wybór i pokazać opis oraz 4 startery na landingu. [S49]
- **Composer**: opisany jako miejsce na tekst, załączniki, narzędzia i kolejkowanie
  follow-upów w trakcie odpowiedzi. [S48]
- **Model**: endpoint + model + preset; specyfikacje modeli mogą wymusić wybór
  (`enforce`) albo tylko go sugerować (`softDefault`). [S49]
- **Streaming/stop**: „Resumable Streams” — odpowiedź trwa po odświeżeniu;
  „Smooth Streaming” z licznikiem czasu. [S48]
- **Cytaty**: web search cytuje źródła w odpowiedzi. [S48]
- **Bloki kodu**: „Message Actions” obejmują kopiowanie i pobieranie bloków kodu
  (kopiowanie, edycja, rerun, fork, quote, ocena wiadomości). [S50]
- **Historia**: sidebar z pin/archive/folders, wyszukiwanie wiadomości, forking,
  linki do udostępnienia, import/eksport (MD, TXT, JSON, CSV, obraz). [S48]
- **Błędy/limity**: automated moderation z rate limitami i czasową blokadą kont/IP. [S48]
- **Mobile**: sidebar i nawigacja opisane dla desktopu i mobile. [S48]
- **Dostępność**: ustawienia osobiste obejmują motyw, rozmiar fontu, skróty. [S48]
- **Ciemny motyw**: tak, jako ustawienie osobiste (motyw). [S48]

## 15. LM Studio

- **Pierwszy ekran**: zakładka Chat po pobraniu modelu; loader modelu nad czatem. [S51]
- **Composer**: brak potwierdzenia załączników w źródłach; zarządzanie promptami
  i konfiguracją.
- **Model**: wybór załadowanego modelu; context length i GPU offload ustawiane
  przy ładowaniu (`lms load --context-length`). [S53]
- **Streaming/stop**: brak potwierdzenia.
- **Cytaty**: nie dotyczy (model lokalny, bez web search w źródłach).
- **Bloki kodu**: tryb Power User daje insert/edit/continue dla obu ról. [S52]
- **Historia**: wątki w folderach, drag & drop, duplikowanie czatu z plikami. [S51]
- **Błędy/limity**: przekroczenie context length → polityka overflow; brak opisu
  komunikatu w UI. [S53]
- **Mobile**: nie dotyczy (desktop).
- **Dostępność**: nie potwierdzono w przywołanych źródłach.
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

## 16. Jan

- **Pierwszy ekran**: czat od razu po instalacji; model domyślny pobierany
  automatycznie, bez konta. [S55]
- **Composer**: „+” → Add Images / Add Audio / Add documents or files; opcje
  ukryte, gdy model nie ma danej modality; drag & drop i wklejanie obrazów. [S56]
- **Model**: picker modeli w czacie; lokalne lub chmurowe (OpenAI, Anthropic,
  Google) oraz custom endpoints. [S55]
- **Streaming/stop**: brak potwierdzenia w źródłach.
- **Cytaty**: web search i fetch wbudowane; brak opisu formatu cytowań. [S55]
- **Bloki kodu**: brak potwierdzenia w źródłach.
- **Historia**: projekty z rozmowami, asystentem i plikami; folder danych
  w formacie uniwersalnym. [S57]
- **Błędy/limity**: błąd ładowania modelu na Intel Macach (llama.cpp) opisany
  wprost; brak stanu limitu (model lokalny). [S55]
- **Mobile**: nie dotyczy (desktop); jest wersja w przeglądarce. [S54]
- **Dostępność**: sprawdzanie pisowni; brak opisu czytnika ekranu.
- **Ciemny motyw**: konfigurowalny motyw i kolory bloków kodu. [S57]

## 17. Msty Studio

- **Pierwszy ekran**: sidebar z projektami, „New Conversation” i menu typów
  rozmowy (persona, crew, agent, canvas, media). [S58]
- **Composer**: kontrolki wokół composera dodają załączniki, system prompt,
  Knowledge Stacks i narzędzia; przycisk wysyłania pokazuje skrót i pozwala
  wybrać Enter vs modyfikator+Enter. [S58]
- **Model**: picker w czacie, gwiazdka ustawia domyślny model; split chat
  pozwala trzymać obok siebie dwa modele. [S58]
- **Streaming/stop**: „stop control” przerywa odpowiedź, potem można ją
  doprecyzować albo wygenerować ponownie. [S58]
- **Cytaty**: Knowledge Stacks pokazuje metryki zapytania i zwrócone fragmenty
  (Query Analysis, Returned Chunks). [S60]
- **Bloki kodu**: brak potwierdzenia w źródłach.
- **Historia**: rozmowy w projektach, rename/move/bookmark/archive/export,
  command palette i Mini Map do nawigacji w długim czacie. [S58][S59]
- **Błędy/limity**: PII scrubbing przed wysłaniem do dostawcy; brak opisu
  komunikatu limitu. [S60]
- **Mobile**: web na `msty.studio` pozostaje w 2.x; dokumentacja 3.x dotyczy
  desktopu. [S58]
- **Dostępność**: własne bindingi klawiszy w Settings → Keyboard Shortcuts. [S58]
- **Ciemny motyw**: nie potwierdzono w przywołanych źródłach.

---

## Macierz zbiorcza

| Produkt | Model widoczny w rozmowie | Stop | Cytaty | Kopiowanie bloku kodu | Stan limitu w UI | Motyw light/dark |
| --- | --- | --- | --- | --- | --- | --- |
| ChatGPT | tak (picker w composerze) | tak | ? | tak + etykieta języka | opisany | tak |
| Claude | tak (settings) | ? | ? | tak (artefakty) | opisany | tak |
| Gemini | tak | ? | tak (Sources) | ? | tak (spadek modelu) | tak |
| Copilot | nie (brak pickera) | ? | tak | ? | zależny od licencji | ? |
| Perplexity | tak (Best/model) | ? | tak (numerowane) | ? | tak (basic search) | ? |
| Mistral Vibe | ? | tak (Research) | tak | tak (Canvas) | opisany | ? |
| DeepSeek | tak (tryb) | ? | tak | ? | opisany (API) | tak (demo) |
| Grok | tak | tak | ? | ? | tak (usage) | ? |
| Meta AI | nie (tryby) | tak (voice) | ? | ? | ? | ? |
| Poe | tak (bot) | ? | ? | ? | tak (punkty) | tak |
| HuggingChat | tak | tak | ? | ? | ? | tak |
| Kagi | tak | ? | ? | ? | tak (plan) | ? |
| Open WebUI | tak | ? | tak | ? | tak (kontekst) | ? |
| LibreChat | tak | tak (resumable) | tak | tak | tak (moderation) | tak |
| LM Studio | tak | ? | — | ? | ? | ? |
| Jan | tak | ? | ? | ? | ? | tak |
| Msty | tak | tak | tak (stacks) | ? | ? | ? |

`?` = nie potwierdzono w oficjalnej dokumentacji sprawdzonej 2026-12-07.

## Wnioski dla Versus

1. **Wybór modelu należy do composera i musi być widoczny w odpowiedzi.**
   ChatGPT i Gemini pokazują model przy polu, ale w historii widać głównie treść.
   Versus ma przewagę: nagłówki `X-Versus-Model` i `X-Versus-Route`. Warto je
   pokazać jako etykiety przy każdej odpowiedzi, razem z czasem i tokenami. [S3][S11]
2. **Trasa routera to wyróżnik.** Tylko HuggingChat (Omni) i Poe (Assistant)
   jawnie komunikują routowanie, i robią to jednym aliasem. Versus powinien
   pokazać „router → model” i nie udawać, że to jeden model. [S39][S41]
3. **Stop musi być natychmiastowy i nie może gubić treści.** Msty i LibreChat
   opisują stop jako pierwszy obywatel; Versus zachowuje dotychczasową treść
   i dokłada ponowienie po błędzie. [S48][S58]
4. **Limit to nie błąd, tylko stan.** Grok pokazuje pasek zużycia i datę resetu,
   Perplexity informuje o zejściu do basic search. Versus powinien nazwać limit,
   podać czas oczekiwania i zostawić wpisany tekst. [S20][S33]
5. **Blok kodu potrzebuje etykiety języka i kopiowania.** Standard w ChatGPT,
   Claude i LibreChat. To tania zmiana o wysokiej wartości. [S5][S48]
6. **Cytaty: linki w treści + lista źródeł.** Perplexity, Gemini i Copilot
   pokazują numerowane przypisy i panel źródeł. Versus nie ma wyszukiwania,
   więc na razie wystarczą linki w markdownie i widoczna informacja, że model
   nie cytuje sieci. [S12][S16][S22]
7. **Historia: szukanie i zmiana nazwy to minimum.** Kagi i LibreChat dodają
   foldery, pin i eksport; Versus ma już wyszukiwanie, zmianę nazwy i eksport. [S43][S48]
8. **Mobile: 44 px i brak chowania composera.** HuggingChat opisuje duże cele
   dotykowe i brak kurczenia tekstu; aplikacje mobilne ChatGPT i Meta AI trzymają
   composer nad klawiaturą. Versus potrzebuje `safe-area` i `dvh`. [S2][S35][S42]
9. **Jasny motyw to wymóg, nie opcja.** Prawie każdy produkt ma System / Light /
   Dark. Versus ma tylko ciemny; dodajemy wariant jasny przez
   `prefers-color-scheme`, bez zmiany obecnego ciemnego wyglądu. [S4][S6][S14]
10. **Dostępność: kontrast, focus, czytnik.** Claude dokumentuje skróty i
    redukcję ruchu, ChatGPT kontrast i skalowanie tekstu. Versus ma już skip link
    i `:focus-visible`; dokładamy `aria-live` dla błędów i etykiety przycisków. [S4][S7]

## Źródła

| Nr | URL | Data sprawdzenia |
| --- | --- | --- |
| S1 | https://help.openai.com/en/articles/8555545-uploading-files-and-audio-to-chatgpt | 2026-12-07 |
| S2 | https://help.openai.com/en/articles/20001274-chatgpt-voice | 2026-12-07 |
| S3 | https://help.openai.com/en/articles/6825453-chatgpt-release-notes | 2026-12-07 |
| S4 | https://help.openai.com/en/articles/11958281-updating-your-visual-experience-on-chatgpt | 2026-12-07 |
| S5 | https://help.openai.com/en/articles/20001246-working-with-writing-blocks-and-code-blocks-in-chatgpt | 2026-12-07 |
| S6 | https://support.claude.com/en/articles/8887527-customizing-your-appearance-settings | 2026-12-07 |
| S7 | https://support.claude.com/en/articles/17457950-use-artifacts-with-a-keyboard-or-screen-reader | 2026-12-07 |
| S8 | https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them | 2026-12-07 |
| S9 | https://support.claude.com/en/articles/9519177-how-can-i-create-and-manage-projects | 2026-12-07 |
| S10 | https://code.claude.com/docs/en/accessibility | 2026-12-07 |
| S11 | https://support.google.com/gemini/answer/18648722 | 2026-12-07 |
| S12 | https://support.google.com/gemini/answer/14143489 | 2026-12-07 |
| S13 | https://support.google.com/gemini/answer/16047321 | 2026-12-07 |
| S14 | https://support.google.com/gemini/answer/13542227 | 2026-12-07 |
| S15 | https://support.google.com/gemini/answer/13275745 | 2026-12-07 |
| S16 | https://support.microsoft.com/en-us/microsoft-365-copilot/control-review-sources-copilot-chat | 2026-12-07 |
| S17 | https://support.microsoft.com/en-us/microsoft-365-copilot/get-started-with-voice-features-in-microsoft-365-copilot | 2026-12-07 |
| S18 | https://support.microsoft.com/en-us/microsoft-365-copilot/use-voice-to-chat-in-the-microsoft-365-copilot-app | 2026-12-07 |
| S19 | https://learn.microsoft.com/en-us/copilot/plan/privacy-and-protections | 2026-12-07 |
| S20 | https://www.perplexity.ai/help-center/en/articles/10352903-what-is-pro-search | 2026-12-07 |
| S21 | https://www.perplexity.ai/help-center/en/articles/10352901-what-is-perplexity-pro | 2026-12-07 |
| S22 | https://www.perplexity.ai/help-center/en/articles/10352895-how-does-perplexity-work | 2026-12-07 |
| S23 | https://www.perplexity.ai/help-center/en/articles/10354759-why-can-t-i-see-focus-mode-on-my-search-bar | 2026-12-07 |
| S24 | https://docs.mistral.ai/resources/release-notes/2024-11-18-le-chat-web-search-canvas-and-image-generation | 2026-12-07 |
| S25 | https://docs.mistral.ai/vibe/work/web/files-and-canvas | 2026-12-07 |
| S26 | https://docs.mistral.ai/vibe/chat-legacy/deep-research | 2026-12-07 |
| S27 | https://help.mistral.ai/en/articles/682992-le-chat-is-now-vibe | 2026-12-07 |
| S28 | https://api-docs.deepseek.com/guides/build_a_chatbot/ | 2026-12-07 |
| S29 | https://api-docs.deepseek.com/news/news250115/ | 2026-12-07 |
| S30 | https://api-docs.deepseek.com/api/create-chat-completion/ | 2026-12-07 |
| S31 | https://api-docs.deepseek.com/news/news250821/ | 2026-12-07 |
| S32 | https://docs.grok.com/grok/overview | 2026-12-07 |
| S33 | https://docs.grok.com/grok/faq | 2026-12-07 |
| S34 | https://docs.grok.com/build/agents-window/agent/voice-chat | 2026-12-07 |
| S35 | https://www.meta.com/help/artificial-intelligence/943942350800511/ | 2026-12-07 |
| S36 | https://www.meta.com/help/artificial-intelligence/590295364043611/ | 2026-12-07 |
| S37 | https://www.meta.com/help/artificial-intelligence/1319682792536795/ | 2026-12-07 |
| S38 | https://help.poe.com/hc/en-us/articles/19944206309524-Poe-FAQs | 2026-12-07 |
| S39 | https://poe.com/explore | 2026-12-07 |
| S40 | https://huggingface.co/docs/chat-ui/index | 2026-12-07 |
| S41 | https://github.com/huggingface/chat-ui | 2026-12-07 |
| S42 | https://github.com/huggingface/chat-ui/releases | 2026-12-07 |
| S43 | https://help.kagi.com/kagi/ai/assistant.html | 2026-12-07 |
| S44 | https://help.kagi.com/kagi/ai/kagi-research.html | 2026-12-07 |
| S45 | https://docs.openwebui.com/features/chat-conversations/chat-features/ | 2026-12-07 |
| S46 | https://docs.openwebui.com/features/workspace/models/ | 2026-12-07 |
| S47 | https://docs.openwebui.com/features/chat-conversations/rag/ | 2026-12-07 |
| S48 | https://www.librechat.ai/docs/features | 2026-12-07 |
| S49 | https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/model_specs | 2026-12-07 |
| S50 | https://www.librechat.ai/docs/features/message_actions | 2026-12-07 |
| S51 | https://lmstudio.ai/docs/app/basics | 2026-12-07 |
| S52 | https://lmstudio.ai/docs/app/advanced/per-model | 2026-12-07 |
| S53 | https://lmstudio.ai/docs/cli/local-models/load | 2026-12-07 |
| S54 | https://docs.jan.ai/desktop | 2026-12-07 |
| S55 | https://docs.jan.ai/desktop/quickstart | 2026-12-07 |
| S56 | https://docs.jan.ai/desktop/file-upload | 2026-12-07 |
| S57 | https://docs.jan.ai/desktop/settings | 2026-12-07 |
| S58 | https://docs.msty.ai/studio/v3/conversations | 2026-12-07 |
| S59 | https://docs.msty.ai/studio/v2/conversations/main-chat | 2026-12-07 |
| S60 | https://docs.msty.ai/studio/v2/knowledge-stacks/overview | 2026-12-07 |

## Ograniczenia tego porównania

- Wszystko pochodzi z dokumentacji, nie z sesji w produkcie. Nie klikaliśmy
  interfejsów, więc kolejność elementów i dokładne brzmienie etykiet mogą się
  różnić od opisu.
- Produkty zmieniają się szybko: Grok i Le Chat/Vibe opisują migracje,
  a ChatGPT kilka zmian pickera w 2026 roku. Data sprawdzenia jest w każdej
  sekcji taka sama.
- „Nie potwierdzono” oznacza brak opisu w oficjalnej dokumentacji, nie brak
  funkcji.
- Świadomie pominięto wygląd: kolory, logo, ikony i układ wizualny. Porównanie
  dotyczy zachowania, nie stylu.
