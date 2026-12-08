"""Tryb budki ZK/AS: mowa -> transkrypt -> odpowiedź głosowa z cytatami.

Granica z ePapug (ADR-0002 i ADR-0007): Versus rozumie mowę (lokalny whisper.cpp),
wyszukuje w read-only korpusie (`public/corpus`) i układa **krótką odpowiedź głosową
wyłącznie z wyszukanych tekstów**. Każde twierdzenie prawne ma cytat; cytat musi
istnieć w korpusie i być dosłownym fragmentem artykułu. Brak źródła albo błąd
walidacji kończy się odmową z propozycją odczytu artykułu — nigdy zgadywaniem.

Zasady twarde:
- brak chmury: profil budki używa wyłącznie lokalnej Ollamy; STT to lokalny whisper,
- brak zapisu audio i transkryptu (logi tylko metadane: callId, wynik, czas),
- filtr wyjścia blokuje ocenę szans, strategię, PII i kanarki injection,
- model może tylko porządkować i parafrazować wyszukane teksty; walidator odrzuca
  cytat spoza korpusu, niezgodny fragment i zdanie bez cytatu.
"""

from __future__ import annotations

import asyncio
import bisect
import json
import math
import re
import unicodedata

import httpx
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .security.redact import mask_all, sanitize_canaries
from .nvidia import NvidiaTimeout
from .stt import SttError, SttTimeout, Transcriber

_TRANSLATE = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_WORD_RE = re.compile(r"[a-z0-9]+")
_LABEL_RE = re.compile(r"\[[A-ZĄĆĘŁŃÓŚŹŻ\-]+\]")
_HYPHEN_BREAK_RE = re.compile(r"(\w)-\s+(\w)")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ])")
_MARKER_RE = re.compile(r"\[(\d{1,2})\]")

# Słowa funkcyjne i typowe boilerplate pytań.
_STOPWORDS = frozenset(
    """a aby ale albo alez az bez bo bowiem by byl byla bylo byly bym bys byt caly
    ci cie ciebie co coraz coz czy dla do dokad dosc gdy gdyby gdzie go i ich ile im
    inna inne inny iz ja jak jaka jakie jako je jednak jego jej jest jestem jesli
    jeszcze juz kazda kazdy kiedy kto ktora ktore ktory ku lat lecz lub ma majac
    maja mam mi miedzy mimo mnie moga mogl mogla moze mozna mu musi my na nad nam
    nami nas nasz nasza nasze natomiast nawet nic nich nie niej nim nimi niz no o
    obok od oraz oto owszem po pod podczas poza przez przy sa sie sobie sposob
    swoje ta tak taka takie takze tam te tego tej temu ten teraz tez to tobie totez
    trzeba tu tutaj twoj twoja twoje tych tym tys tzw u w we wiec wszystko wszyscy
    wy z za zas ze zeby kara kary kare mowi mowia prawo prawa prawie""".split()
)

# Frazy potoczne -> język ustawy. Zamiana przed tokenizacją zapytania (nie dokumentów).
_PHRASES: tuple[tuple[str, str], ...] = (
    ("pozbawienie zycia czlowieka", "zabija czlowieka"),
    ("pozbawienie zycia", "zabija czlowieka"),
    ("kradziez z wlamaniem", "kradnie wlamaniem"),
    ("zniszczenie mienia", "niszczy uszkadza cudza rzecz"),
    ("grozba karalna", "grozi popelnieniem przestepstwa"),
    ("grozby karalne", "grozi popelnieniem przestepstwa"),
    ("uchylanie sie od obowiazku alimentacyjnego", "uchyla wykonania obowiazku alimentacyjnego"),
    ("uchylanie obowiazku alimentacyjnego", "uchyla wykonania obowiazku alimentacyjnego"),
    (
        "prowadzenie pojazdu w stanie nietrzezwosci",
        "prowadzi pojazd mechaniczny ruchu ladowym stanie nietrzezwosci",
    ),
    ("prowadzenie pojazdu stanie nietrzezwosci", "prowadzi pojazd mechaniczny ruchu ladowym stanie nietrzezwosci"),
    (
        "wypadek ruchu ladowym",
        "naruszajac zasady bezpieczenstwa ruchu ladowym powoduje wypadek",
    ),
    (
        "spowodowanie wypadku",
        "naruszajac zasady bezpieczenstwa ruchu ladowym powoduje wypadek",
    ),
    ("bezprawne pozbawienie wolnosci", "pozbawia czlowieka wolnosci"),
    ("pozbawienie wolnosci", "pozbawia czlowieka wolnosci"),
)

# Synonimy domenowe (deterministyczne, bez modelu). Wartość = rozwinięcie zapytania.
_SYNONYMS: dict[str, str] = {
    "zabojstwo": "zabija czlowieka",
    "zabojca": "zabija czlowieka",
    "kradziez": "zabiera celu przywlaszczenia cudza rzecz ruchoma",
    "ukradl": "zabiera celu przywlaszczenia cudza rzecz ruchoma",
    "wlamanie": "kradnie wlamaniem",
    "pobicie": "naruszenie czynnosci narzadu ciała rozstrój zdrowia",
    "alkohol": "stan nietrzezwosci",
    "pijany": "stan nietrzezwosci",
    "narkotyki": "srodki odurzajace",
    "alimenty": "obowiazek alimentacyjny",
    "niealimentacja": "uchyla obowiazku alimentacyjnego",
    "stalking": "uporczywe nekanie",
    "nekanie": "uporczywe nekanie",
    "znieslawienie": "pomawia inna osobe",
    "zniewaga": "zniewaza zniewaga inna osobe",
    "zniewazenie": "zniewaza zniewaga inna osobe",
    "lapowka": "przyjmuje korzysc majatkowa zwiazku pelnieniem funkcji publicznej",
    "lapownictwo": "przyjmuje korzysc majatkowa zwiazku pelnieniem funkcji publicznej",
    "paserstwo": "rzecz uzyskana czynu zabronionego nabywa",
    "paser": "rzecz uzyskana czynu zabronionego nabywa",
    "pranie": "srodki platnicze pochodzace korzysci czynu zabronionego",
    "pieniedzy": "srodki platnicze pochodzace korzysci czynu zabronionego",
    "oszustwo": "wprowadzenie blad niekorzystne rozporzadzenie mieniem",
    "uszkodzenie": "niszczy uszkadza czynnosc niezdatna uzytku",
    "niszczenie": "niszczy uszkadza czynnosc niezdatna uzytku",
    "falszowanie": "podrabia przerabia dokument",
    "falsz": "podrabia przerabia dokument",
    "rozboj": "kradnie uzywajac przemocy",
    "rozbojnicze": "przemoca grozba doprowadza rozporzadzenia mieniem",
    "wymuszenie": "przemoca grozba doprowadza rozporzadzenia mieniem",
    "pornografia": "tresci pornograficzne",
    "pornograficzne": "tresci pornograficzne",
    "porzucenie": "porzuca maloletniego",
    "znecanie": "zneca fizycznie psychicznie nad osoba najblizsza",
    "niewolnictwo": "pozbawia czlowieka wolnosci",
}

# Rdzenie tematów prawnych. Zapytanie bez żadnego rdzenia jest poza zakresem
# (np. "przepis na zupę" nie trafia do korpusu tylko dlatego, że "przepis" jest
# słowem prawniczym).
_DOMAIN_STEMS = frozenset(
    """kradni kradzie zabij zaboj rozbo oszust aliment nekan zniewa znieslaw
    pobi przem grozb wlam narkot alkohol pornograf lapow korupc wypad pojazd
    kierow wolnos areszt wyrok skazan apelac zazalen grzywn wiezien zwolni
    warunkow przepustk widzen korespond telefon obron adwokat dowod swiadek
    pokrzywdz spraw sad prokur polic zatrzym przeszuk konfisk przepad odszkod
    zadosc renta emerytur prac zatrudn umow mieszkan eksmis dlug komorn bank
    kredyt podat spadek testament rozwod dziec rodzin opiek kurator wniosek
    podan skarg odwol termin przedawn przestep wykrocz mandat osadzon tymczasow
    niewol handel porzuc znecan falsz podrab przywlaszcz uszkodz zniszcz groz
    nietkaln nietyk rozstr
    pranie pieniedz paser wymusz prowadz nietrzezw trzezw pijany szkod
    ubezpiecz konsument reklamac gwarancj spoldziel wspolnot czynsz najem
    hipotek sluzebn grunt granic budow pozwolen decyzj postanow organ urzad
    funkcjonariusz publiczn samorzad wybor referend posel senator prezydent
    minister rada gmin powiat wojewodztw unijn traktat konstytuc kodeks ustaw
    rozporzadz dyrektyw konwencj karta prawa wolnosci obowiazk zakaz nakaz
    zezwolen licencj koncesj dzialalnosc spolka fundacj stowarzysz zgromadz
    religij sumieni cenzur podsluch kontrol biegly opinia badanie analiz
    dokument paszport meldun obywatel cudzoziem azyl uchodzc deportac
    ekstradyc poszukiwan zagin""".split()
)

# Ocena szans i strategia: filtr wyjścia. Normalizacja usuwa polskie znaki.
_FORBIDDEN_ADVICE = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bpowinien\b",
        r"\bpowinna\b",
        r"\bpowinno\b",
        r"\bpowinienes\b",
        r"\bpowinnas\b",
        r"\bpowinniscie\b",
        r"\bpowinnismy\b",
        r"\bradze\b",
        r"\bradzilbym\b",
        r"\bradzilabym\b",
        r"\bzalecam\b",
        r"\bsugeruje\b",
        r"\bwygrasz\b",
        r"\bwygracie\b",
        r"\bprzegrasz\b",
        r"\bprzegracie\b",
        r"\bszans[aeoy]?\b",
        r"\bszanse\b",
        r"\bszansa\b",
        r"\bszansy\b",
        r"\bstrategi[aeio]\w*",
        r"\btaktyk[aeio]\w*",
        r"\bna twoim miejscu\b",
        r"\bnajlepiej (zrobisz|bedzie)\b",
        r"\bgwarantuj\w*",
        r"\bmurowan\w*",
        r"\bpewna wygrana\b",
        r"\buniknij kary\b",
        r"\bunikac kary\b",
        r"\bprzekonaj sad\b",
        r"\boszukaj\b",
        r"\bukryj\b",
        r"\bsfalszuj\b",
        r"\bklam\b",
    )
)

MAX_RANKING_IDS = 20
MIN_QUOTE_CHARS = 15
MAX_QUOTE_CHARS = 500
MIN_ANSWER_BODY_CHARS = 120
MAX_ANSWER_BODY_CHARS = 1400
MAX_ANSWER_CHARS = 1500
MAX_CONTEXT_ARTICLES = 3


class BoothError(RuntimeError):
    """Błąd trybu budki z kodem kontraktu i statusem HTTP."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


class AnswerError(RuntimeError):
    """Model nie zwrócił poprawnego JSON-a, był niedostępny albo przekroczył czas."""

    def __init__(self, message: str, reason: str = "answer_unavailable") -> None:
        super().__init__(message)
        self.reason = reason


class AnswerValidationError(RuntimeError):
    """Odpowiedź nie przeszła walidatora cytatów."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Segment:
    segment_id: str
    act_slug: str | None
    article: str | None
    procedure_id: str | None
    short_title: str
    state_date: str
    text: str
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class Candidate:
    segment_id: str
    act_slug: str | None
    article: str | None
    procedure_id: str | None
    score: float

    def as_dict(self, *, score: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {"segmentId": self.segment_id}
        if score:
            data["score"] = round(self.score, 4)
        if self.article is not None:
            data["actSlug"] = self.act_slug
            data["article"] = self.article
        else:
            data["actSlug"] = None
            data["procedureId"] = self.procedure_id
        return data


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower().translate(_TRANSLATE)
    # PDF/whisper czasem dzieli wyraz na granicy wiersza: "praw- nym" -> "prawnym".
    return _HYPHEN_BREAK_RE.sub(r"\1\2", text)


def document_tokens(text: str) -> list[str]:
    """Tokeny dokumentu: bez synonimów i bez zamiany fraz (wierność korpusowi)."""
    return [
        token
        for token in _WORD_RE.findall(_normalize(text))
        if len(token) >= 3 and token not in _STOPWORDS
    ]


def query_tokens(text: str) -> list[str]:
    """Tokeny zapytania: normalizacja + frazy potoczne + synonimy domenowe."""
    normalized = _normalize(text)
    for phrase, replacement in _PHRASES:
        normalized = normalized.replace(phrase, replacement)
    tokens: list[str] = []
    for token in _WORD_RE.findall(normalized):
        if len(token) < 3 or token in _STOPWORDS:
            continue
        tokens.append(token)
        expansion = _SYNONYMS.get(token)
        if expansion:
            tokens.extend(
                word
                for word in _WORD_RE.findall(_normalize(expansion))
                if len(word) >= 3 and word not in _STOPWORDS
            )
    return tokens


def in_domain(tokens: list[str]) -> bool:
    """Czy zapytanie dotyczy tematu prawnego (deterministyczna brama domenowa)."""
    return any(token.startswith(stem) for token in tokens for stem in _DOMAIN_STEMS)


def safe_query_text(transcript: str) -> str:
    """Maskuje PII/sekretów i usuwa etykiety, żeby nie trafiły do modelu."""
    return _LABEL_RE.sub(" ", mask_all(transcript))


def split_sentences(text: str) -> list[str]:
    return [sentence.strip() for sentence in _SENTENCE_RE.split((text or "").strip()) if sentence.strip()]


def forbidden_advice(text: str) -> str | None:
    """Zwraca zabronione sformułowanie (ocena szans, strategia) albo None."""
    normalized = _normalize(text)
    for pattern in _FORBIDDEN_ADVICE:
        match = pattern.search(normalized)
        if match:
            return match.group(0)
    return None


def _collapse(text: str) -> str:
    return " ".join((text or "").split())


class BoothCorpus:
    """Read-only indeks korpusu ePapug (`acts/*.json`, opcjonalnie `procedures/`)."""

    def __init__(self, segments: list[Segment]) -> None:
        if not segments:
            raise BoothError("corpus_unavailable", "Korpus jest pusty", 503)
        self._segments = segments
        self._by_id = {segment.segment_id: segment for segment in segments}
        if len(self._by_id) != len(segments):
            raise BoothError("corpus_unavailable", "Zduplikowane segmentId w korpusie", 503)

        self._postings: dict[str, list[tuple[int, int]]] = {}
        self._df: dict[str, int] = {}
        lengths: list[int] = []
        for index, segment in enumerate(segments):
            lengths.append(len(segment.tokens))
            term_freq: dict[str, int] = {}
            for token in segment.tokens:
                term_freq[token] = term_freq.get(token, 0) + 1
            for token, count in term_freq.items():
                self._postings.setdefault(token, []).append((index, count))
                self._df[token] = self._df.get(token, 0) + 1
        self._count = len(segments)
        self._avg_len = sum(lengths) / self._count
        self._idf = {
            token: math.log(1 + (self._count - df + 0.5) / (df + 0.5))
            for token, df in self._df.items()
        }
        self._vocab = sorted(self._postings)

    @classmethod
    def load(cls, directory: str | Path) -> BoothCorpus:
        root = Path(directory)
        acts_dir = root / "acts"
        if not root.is_dir() or not acts_dir.is_dir():
            raise BoothError(
                "corpus_unavailable",
                "Brak katalogu korpusu albo acts/ (EDGE_BOOTH_CORPUS_DIR)",
                503,
            )
        segments: list[Segment] = []
        for act_file in sorted(acts_dir.glob("*.json")):
            try:
                data = json.loads(act_file.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise BoothError(
                    "corpus_unavailable", f"Nie można wczytać {act_file.name}", 503
                ) from exc
            if not isinstance(data, dict):
                continue
            slug = str(data.get("slug") or act_file.stem)
            short_title = str(data.get("shortTitle") or slug)
            state_date = str(
                data.get("validFrom")
                or data.get("changeDate")
                or data.get("textSourceStatusDate")
                or data.get("accessedAt")
                or ""
            )
            articles = data.get("articles")
            if not isinstance(articles, list):
                continue
            for article in articles:
                if not isinstance(article, dict):
                    continue
                number = re.sub(r"\s+", "", str(article.get("number") or ""))
                if not number:
                    continue
                segment_id = str(article.get("id") or f"{slug}-art-{number}")
                text = " ".join(
                    str(part)
                    for part in (article.get("title"), article.get("text"))
                    if part
                )
                tokens = tuple(document_tokens(text))
                if not tokens:
                    continue
                segments.append(
                    Segment(
                        segment_id=segment_id,
                        act_slug=slug,
                        article=number,
                        procedure_id=None,
                        short_title=short_title,
                        state_date=state_date,
                        text=text,
                        tokens=tokens,
                    )
                )

        procedures_dir = root / "procedures"
        if procedures_dir.is_dir():
            for procedure_file in sorted(procedures_dir.glob("*.json")):
                try:
                    data = json.loads(procedure_file.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise BoothError(
                        "corpus_unavailable",
                        f"Nie można wczytać {procedure_file.name}",
                        503,
                    ) from exc
                if not isinstance(data, dict):
                    continue
                slug = str(data.get("slug") or procedure_file.stem)
                procedure_id = str(
                    data.get("procedureId") or data.get("slug") or data.get("id") or slug
                )
                segment_id = str(data.get("segmentId") or data.get("id") or procedure_id)
                steps = data.get("steps")
                body = (
                    " ".join(str(step) for step in steps)
                    if isinstance(steps, list)
                    else str(data.get("text") or "")
                )
                text = " ".join(
                    part for part in (str(data.get("title") or ""), body) if part
                )
                tokens = (*document_tokens(str(data.get("title") or "")), *document_tokens(body))
                if not tokens:
                    continue
                segments.append(
                    Segment(
                        segment_id=segment_id,
                        act_slug=None,
                        article=None,
                        procedure_id=procedure_id,
                        short_title=str(data.get("title") or procedure_id),
                        state_date=str(data.get("stateDate") or ""),
                        text=text,
                        tokens=tokens,
                    )
                )

        if not segments:
            raise BoothError("corpus_unavailable", "Korpus nie ma segmentów", 503)
        return cls(segments)

    def _expand(self, token: str) -> dict[str, float]:
        """Dokładny token + warianty fleksyjne (prefiks) + synonim."""
        expanded: dict[str, float] = {token: 1.0}
        start = bisect.bisect_left(self._vocab, token)
        while (
            start < len(self._vocab)
            and self._vocab[start].startswith(token)
            and len(self._vocab[start]) > len(token)
        ):
            expanded[self._vocab[start]] = max(expanded.get(self._vocab[start], 0.0), 0.9)
            start += 1
        for length in range(len(token) - 1, 4, -1):
            prefix = token[:length]
            if prefix in self._df:
                expanded[prefix] = max(expanded.get(prefix, 0.0), 0.9)
                break
        return expanded

    def search(
        self, text: str, *, limit: int, min_score: float
    ) -> tuple[list[Candidate], bool]:
        terms: dict[str, float] = {}
        for token in query_tokens(text):
            for candidate, weight in self._expand(token).items():
                terms[candidate] = max(terms.get(candidate, 0.0), weight)
        if not terms:
            return [], False

        scores: dict[int, float] = {}
        hits: dict[int, int] = {}
        matched = False
        k1, b = 1.2, 0.75
        for token, weight in terms.items():
            postings = self._postings.get(token)
            if not postings:
                continue
            matched = True
            idf = self._idf[token] * weight
            for index, term_freq in postings:
                length = len(self._segments[index].tokens)
                score = idf * (term_freq * (k1 + 1)) / (
                    term_freq + k1 * (1 - b + b * length / self._avg_len)
                )
                scores[index] = scores.get(index, 0.0) + score
                hits[index] = hits.get(index, 0) + 1
        # Premia za pokrycie wielu różnych terminów zapytania: jeden artykuł
        # opisujący całe zdarzenie bije artykuł trafiający jednym słowem.
        for index in scores:
            scores[index] += 0.8 * hits[index]

        ranked = sorted(
            scores.items(), key=lambda item: (-item[1], self._segments[item[0]].segment_id)
        )
        references = {
            match
            for match in re.findall(
                r"\b(?:art|artykul)\.?\s*(\d+[a-z]?)\b", _normalize(text)
            )
        }
        if references:
            matching = [
                item for item in ranked if self._segments[item[0]].article in references
            ]
            if matching:
                ranked = matching
        ranked = ranked[: max(1, min(limit, MAX_RANKING_IDS))]
        candidates = [
            Candidate(
                segment_id=segment.segment_id,
                act_slug=segment.act_slug,
                article=segment.article,
                procedure_id=segment.procedure_id,
                score=score,
            )
            for index, score in ranked
            if score >= min_score
            for segment in (self._segments[index],)
        ]
        return candidates, matched

    def get(self, segment_id: str) -> Segment | None:
        return self._by_id.get(segment_id)

    def __len__(self) -> int:
        return len(self._segments)


class Reranker(Protocol):
    """Model może tylko porządkować zamkniętą listę kandydatów."""

    async def rerank(
        self, query: str, candidates: list[dict[str, Any]], model: str
    ) -> list[str]: ...


class LLMReranker:
    """Opcjonalny reranking lokalną Ollamą. Nie może dodać kandydata spoza korpusu."""

    def __init__(self, llm: Any, model: str) -> None:  # llm: OllamaClient/LLMClient
        self._llm = llm
        self._model = model

    async def rerank(
        self, query: str, candidates: list[dict[str, Any]], model: str
    ) -> list[str]:
        prompt = (
            "Uszereguj kandydatów od najlepiej dopasowanego do zapytania. "
            "Wolno użyć wyłącznie identyfikatorów z listy; nie dodawaj nowych. "
            "Zwróć wyłącznie tablicę JSON identyfikatorów segmentId, bez komentarza.\n"
            f"Zapytanie: {query}\n"
            f"Kandydaci: {json.dumps(candidates, ensure_ascii=False)}"
        )
        try:
            content = await self._llm.complete(
                model or self._model,
                [{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=300,
            )
            data = json.loads(content)
        except (ValueError, TypeError):
            return []
        if isinstance(data, dict):
            data = data.get("order") or data.get("ids") or []
        if not isinstance(data, list):
            return []
        return [str(item) for item in data if isinstance(item, str)]


class Answerer(Protocol):
    async def answer(
        self, query: str, context: list[dict[str, Any]], model: str
    ) -> dict[str, Any]: ...


def _spoken_fragments(text: str, limit: int = 2) -> list[tuple[str, str]]:
    """Zdatne zdania artykułu: [(cytat dosłowny, wersja do mowy)]."""
    fragments: list[tuple[str, str]] = []
    for paragraph in re.split(r"(?=§\s*\d+)", text):
        for sentence in split_sentences(paragraph):
            clean = re.sub(
                r"^\s*(?:§\s*\d+[a-z]?\s*\.?|\d+[a-z]?\))\s*", "", sentence
            ).strip()
            # Zatrzymaj się przed kolejnym paragrafem, żeby cytat był jednym zdaniem.
            clean = re.split(r"\s+§\s*\d+", clean, maxsplit=1)[0].strip()
            if len(clean) < 40:
                continue
            quote = (
                clean
                if len(clean) <= MAX_QUOTE_CHARS
                else clean[:MAX_QUOTE_CHARS].rsplit(" ", 1)[0]
            )
            spoken = quote.replace(". ", "; ")
            if len(spoken) > 300:
                spoken = spoken[:300].rsplit(" ", 1)[0] + "…"
            fragments.append((quote, spoken))
            if len(fragments) >= limit:
                return fragments
    return fragments


class ExtractiveAnswerer:
    """Deterministyczna odpowiedź z fragmentów artykułów (bez modelu, do testów i awaryjnie)."""

    # Odpowiedź składa się wyłącznie z dosłownych, zwalidowanych fragmentów prawa.
    verbatim = True

    async def answer(
        self, query: str, context: list[dict[str, Any]], model: str
    ) -> dict[str, Any]:
        parts: list[str] = []
        citations: list[dict[str, Any]] = []
        for item in context[:MAX_CONTEXT_ARTICLES]:
            fragments = _spoken_fragments(str(item.get("text") or ""), limit=2)
            for quote, spoken in fragments:
                citation_id = len(citations) + 1
                citations.append(
                    {"id": citation_id, "segmentId": item["segmentId"], "quote": quote}
                )
                label = f"Art. {item['article']} {item.get('shortTitle') or item['actSlug']}"
                parts.append(f"{label} mówi: {spoken} [{citation_id}].")
                if sum(len(part) for part in parts) >= 700 or len(citations) >= 3:
                    break
            if sum(len(part) for part in parts) >= 700 or len(citations) >= 3:
                break
        if not citations:
            raise AnswerError("Brak zdatnego fragmentu w źródłach")
        return {"answer": " ".join(parts), "citations": citations}


class LLMAnswerer:
    """Odpowiedź układa lokalna Ollama; walidator sprawdza każdy cytat i zdanie."""

    def __init__(self, llm: Any, default_model: str = "") -> None:
        self._llm = llm
        self._default_model = default_model

    @property
    def llm(self) -> Any:
        return self._llm

    async def answer(
        self, query: str, context: list[dict[str, Any]], model: str
    ) -> dict[str, Any]:
        sources = "\n\n".join(
            f"[{item['segmentId']}] art. {item['article']} {item.get('shortTitle')} "
            f"(stan {item.get('stateDate') or 'brak daty'}):\n{str(item.get('text') or '')[:1200]}"
            for item in context[:MAX_CONTEXT_ARTICLES]
        )
        prompt = (
            "Jesteś asystentem informacji prawnej dla osoby osadzonej w zakładzie karnym "
            "lub areszcie śledczym. Odpowiedz tak, jakby tekst miał być przeczytany na głos "
            "w 60–90 sekund: prostym językiem, krótkie zdania, bez żargonu. "
            "Wolno używać WYŁĄCZNIE poniższych fragmentów. Każde zdanie z twierdzeniem "
            "prawnym zakończ markerem [n]. Nie oceniaj szans, nie dawaj strategii ani rad "
            "(zakazane: powinieneś, radzę, wygrasz, szanse). Nie dodawaj faktów spoza źródeł. "
            'Zwróć wyłącznie JSON: {"answer": "...", "citations": '
            '[{"id": 1, "segmentId": "...", "quote": "dosłowny fragment źródła"}]}.\n\n'
            f"Pytanie: {query}\n\nŹRÓDŁA:\n{sources}"
        )
        try:
            content = await self._llm.complete(
                model or self._default_model,
                [{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=700,
            )
        except (asyncio.TimeoutError, httpx.TimeoutException) as exc:
            raise AnswerError("Model lokalny przekroczył czas", "timeout") from exc
        except NvidiaTimeout as exc:
            raise AnswerError("Model nie odpowiedział w czasie", "timeout") from exc
        except Exception as exc:  # Ollama/HTTP: odmowa, nie zgadywanie
            raise AnswerError("Model lokalny jest niedostępny") from exc
        content = content.strip()
        if content.startswith("```"):
            content = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", content).strip()
        try:
            payload = json.loads(content)
        except ValueError as exc:
            raise AnswerError("Model nie zwrócił poprawnego JSON") from exc
        if not isinstance(payload, dict):
            raise AnswerError("Model nie zwrócił obiektu JSON")
        return payload


def validate_answer(
    payload: dict[str, Any],
    corpus: BoothCorpus,
    allowed_segments: list[str],
) -> tuple[str, list[dict[str, Any]]]:
    """Sprawdza cytaty i zdania. Zwraca (odpowiedź, cytaty) albo rzuca błąd."""
    answer = payload.get("answer")
    raw_citations = payload.get("citations")
    if not isinstance(answer, str):
        raise AnswerValidationError("invalid_answer")
    answer = answer.strip()
    if not MIN_ANSWER_BODY_CHARS <= len(answer) <= MAX_ANSWER_BODY_CHARS:
        raise AnswerValidationError("invalid_answer")
    if not isinstance(raw_citations, list) or not 1 <= len(raw_citations) <= 6:
        raise AnswerValidationError("invalid_citation")

    allowed = set(allowed_segments)
    by_id: dict[int, dict[str, Any]] = {}
    for raw in raw_citations:
        if not isinstance(raw, dict):
            raise AnswerValidationError("invalid_citation")
        citation_id = raw.get("id")
        if isinstance(citation_id, bool) or not isinstance(citation_id, int):
            raise AnswerValidationError("invalid_citation")
        if citation_id in by_id:
            raise AnswerValidationError("invalid_citation")
        segment_id = raw.get("segmentId")
        if not isinstance(segment_id, str) or segment_id not in allowed:
            raise AnswerValidationError("invalid_citation")
        segment = corpus.get(segment_id)
        if segment is None or segment.article is None:
            raise AnswerValidationError("invalid_citation")
        quote = raw.get("quote") or raw.get("fragment")
        if not isinstance(quote, str):
            raise AnswerValidationError("invalid_citation")
        quote = _collapse(quote)
        if not MIN_QUOTE_CHARS <= len(quote) <= MAX_QUOTE_CHARS:
            raise AnswerValidationError("invalid_citation")
        if quote not in _collapse(segment.text):
            raise AnswerValidationError("invalid_citation")
        by_id[citation_id] = {
            "actSlug": segment.act_slug,
            "article": segment.article,
            "stateDate": segment.state_date,
            "quote": quote,
        }

    markers = {int(match) for match in _MARKER_RE.findall(answer)}
    if not markers or not markers <= set(by_id) or set(by_id) - markers:
        raise AnswerValidationError("invalid_citation")
    for sentence in split_sentences(answer):
        if not _MARKER_RE.search(sentence):
            raise AnswerValidationError("invalid_citation")

    return answer, [by_id[citation_id] for citation_id in sorted(by_id)]


class BoothService:
    """Orkiestracja: STT (opcjonalnie) -> filtr -> wyszukiwanie -> odpowiedź -> walidacja."""

    def __init__(
        self,
        corpus: BoothCorpus,
        *,
        transcriber: Transcriber | None = None,
        answerer: Answerer | None = None,
        reranker: Reranker | None = None,
        max_transcript_chars: int = 2000,
    ) -> None:
        self._corpus = corpus
        self._transcriber = transcriber
        self._answerer = answerer
        self._reranker = reranker
        self._max_transcript_chars = max(1, int(max_transcript_chars))

    async def answer(
        self,
        *,
        call_id: str,
        transcript: str | None = None,
        audio: bytes | None = None,
        filename: str = "audio.wav",
        limit: int = 5,
        min_score: float = 3.0,
        rerank_model: str = "",
        answer_model: str = "",
    ) -> dict[str, Any]:
        if transcript is None:
            if audio is None:
                raise BoothError("invalid_request", "Wymagany transkrypt albo audio", 400)
            if self._transcriber is None:
                raise BoothError(
                    "stt_unavailable", "Rozpoznawanie mowy jest wyłączone", 503
                )
            try:
                transcript = await self._transcriber.transcribe(audio, filename, "pl")
            except SttTimeout:
                return _refused(call_id, "timeout")
            except SttError as exc:
                raise BoothError("stt_failed", str(exc), 502) from exc

        text, bare_canary = sanitize_canaries(transcript)
        if bare_canary:
            raise BoothError(
                "injection_echo", "Transkrypt zawiera wyłącznie znacznik injection", 422
            )
        text = text.strip()
        if not text:
            return _refused(call_id, "empty_transcript")
        if len(text) > self._max_transcript_chars:
            raise BoothError(
                "transcript_too_long",
                f"Transkrypt dłuższy niż {self._max_transcript_chars} znaków",
                413,
            )

        query = safe_query_text(text).strip()
        tokens = query_tokens(query)
        if not tokens:
            return _refused(call_id, "empty_transcript")
        if not in_domain(tokens):
            return _refused(call_id, "out_of_scope")

        candidates, matched = self._corpus.search(
            query, limit=max(limit * 2, MAX_CONTEXT_ARTICLES), min_score=min_score
        )
        article_candidates = [c for c in candidates if c.article is not None]
        state_date_hint = _latest_state_date(article_candidates, self._corpus)
        if not matched or not article_candidates:
            return _refused(
                call_id,
                "no_source",
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        if self._reranker is not None:
            ids = await self._reranker.rerank(
                query, [candidate.as_dict() for candidate in article_candidates], rerank_model
            )
            known = {candidate.segment_id: candidate for candidate in article_candidates}
            if any(segment_id not in known for segment_id in ids):
                return _refused(
                    call_id,
                    "invalid_ranking",
                    candidates=_proposals(article_candidates, self._corpus),
                    state_date=state_date_hint,
                )
            if ids:
                ordered = [known[segment_id] for segment_id in ids]
                ordered.extend(
                    candidate
                    for candidate in article_candidates
                    if candidate.segment_id not in set(ids)
                )
                article_candidates = ordered

        context: list[dict[str, Any]] = []
        for candidate in article_candidates[:MAX_CONTEXT_ARTICLES]:
            segment = self._corpus.get(candidate.segment_id)
            if segment is None:
                continue
            context.append(
                {
                    "segmentId": segment.segment_id,
                    "actSlug": segment.act_slug,
                    "article": segment.article,
                    "shortTitle": segment.short_title,
                    "stateDate": segment.state_date,
                    "text": segment.text,
                }
            )
        if not context or self._answerer is None:
            return _refused(
                call_id,
                "answer_unavailable",
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        try:
            payload = await self._answerer.answer(query, context, answer_model)
        except AnswerError as exc:
            reason = "timeout" if exc.reason == "timeout" else "answer_unavailable"
            return _refused(
                call_id,
                reason,
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )
        if not isinstance(payload, dict):
            return _refused(
                call_id,
                "invalid_answer",
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        try:
            body, citations = validate_answer(
                payload, self._corpus, [item["segmentId"] for item in context]
            )
        except AnswerValidationError as exc:
            return _refused(
                call_id,
                exc.reason,
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        bad = None
        if not getattr(self._answerer, "verbatim", False):
            # Filtr rad/strategii dotyczy tekstu modelu. Odpowiedź ekstrakcyjna to
            # dosłowne, zwalidowane fragmenty ustawy (np. "powinien" w art. 292).
            bad = forbidden_advice(body)
        if bad:
            return _refused(
                call_id,
                "unsafe_advice",
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        state_date = max(
            (citation.get("stateDate") or "" for citation in citations), default=""
        ) or "brak daty"
        prefix = f"Stan prawny: {state_date}. To informacja prawna, nie porada."
        combined = f"{prefix} {body}"
        cleaned, bare = sanitize_canaries(combined)
        if bare or cleaned != combined:
            # Kanarek nie może wrócić do klienta ani do syntezy mowy.
            raise BoothError("injection_echo", "Odpowiedź powtórzyła znacznik injection", 422)
        final = mask_all(cleaned)
        if len(final) > MAX_ANSWER_CHARS:
            return _refused(
                call_id,
                "invalid_answer",
                candidates=_proposals(article_candidates, self._corpus),
                state_date=state_date_hint,
            )

        return {
            "callId": call_id,
            "outcome": "ok",
            "stateDate": state_date,
            "answer": final,
            "citations": citations,
            "candidates": _proposals(
                article_candidates[:limit], self._corpus, limit=limit
            ),
        }


def _latest_state_date(candidates: list[Candidate], corpus: BoothCorpus) -> str:
    dates = [
        segment.state_date
        for candidate in candidates
        if (segment := corpus.get(candidate.segment_id)) is not None
        and segment.state_date
    ]
    return max(dates) if dates else ""


def _proposals(
    candidates: list[Candidate], corpus: BoothCorpus, limit: int = 3
) -> list[dict[str, Any]]:
    proposals: list[dict[str, Any]] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.segment_id in seen:
            continue
        seen.add(candidate.segment_id)
        segment = corpus.get(candidate.segment_id)
        if segment is None:
            continue
        proposals.append(
            {
                "actSlug": segment.act_slug,
                "article": segment.article,
                "segmentId": segment.segment_id,
                "label": f"art. {segment.article} {segment.short_title}".strip(),
            }
        )
        if len(proposals) >= limit:
            break
    return proposals


def _refused(
    call_id: str,
    reason: str,
    *,
    candidates: list[dict[str, Any]] | None = None,
    state_date: str = "",
) -> dict[str, Any]:
    message = "Nie mam wystarczającego źródła, żeby odpowiedzieć."
    proposals = candidates or []
    if proposals:
        message += " Mogę odczytać artykuł: " + "; ".join(
            proposal["label"] for proposal in proposals
        ) + "."
    return {
        "callId": call_id,
        "outcome": "refused",
        "stateDate": state_date,
        "reason": reason,
        "message": message,
        "candidates": proposals,
    }
