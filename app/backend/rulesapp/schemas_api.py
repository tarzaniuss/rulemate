"""API contract (SPEC section 9). Request/response schemas for every endpoint.

Real implementations must keep these schemas; stubs in api_stubs.py return fixtures.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

# ---------- shared enums ----------
GameStatus = Literal["new", "preparing", "ready", "failed"]
DocKind = Literal["standalone", "expansion", "appendix", "standalone_compatible", "unknown", "other_game"]
DocRole = Literal["base", "expansion", "appendix", "compatible", "unknown"]
DocStatus = Literal["new", "preparing", "ready", "failed", "unsupported_scan"]
JobType = Literal["prepare_game", "classify", "content"]
JobState = Literal["queued", "running", "done", "failed"]
ContentKind = Literal["overview", "checklist", "quiz", "profile"]
Lang = str  # ISO 639-1 (en, uk, pl, ...)


# ---------- status ----------
class StatusResponse(BaseModel):
    version: str
    llm_mode: str
    models: list[str]
    db: Literal["ok", "error"]
    qdrant: Literal["ok", "error"]
    # extension for the banner: fallback model in use / limits exhausted
    fallback_active: bool = False
    limits_exhausted: bool = False


# ---------- catalog ----------
class CatalogGame(BaseModel):
    """A game already in our DB."""
    game_id: int
    slug: str
    title: str
    status: GameStatus
    documents_count: int = 0


class CatalogApiResult(BaseModel):
    """A raw rule-book.org document (not necessarily classified)."""
    api_id: str
    title: str
    language: str | None = None
    status: GameStatus
    game_id: int | None = None
    prepare_estimate_min: float | None = Field(None, description="Estimated preparation time, minutes")


class CatalogSearchResponse(BaseModel):
    query: str
    games: list[CatalogGame]
    api_results: list[CatalogApiResult]
    cached: bool = False


# ---------- games ----------
class CreateGameRequest(BaseModel):
    api_id: str
    lang: Literal["uk", "en"] = "uk"  # language of the pre-generated content (UI language)


class CreateGameResponse(BaseModel):
    game_id: int
    job_id: str


class ExternalFacts(BaseModel):
    """BoardGameGeek cover + facts (game_external). All null unless the match is auto/confirmed."""
    cover_url: str | None = Field(None, description="Large BGG image (URL only)")
    cover_thumb_url: str | None = Field(None, description="BGG thumbnail for lists")
    min_players: int | None = None
    max_players: int | None = None
    playing_time: int | None = Field(None, description="Minutes")
    min_age: int | None = None
    bgg_url: str | None = None
    bgg_status: Literal["auto", "confirmed"] | None = None
    cover_source: Literal["bgg", "pdf", "upload"] | None = Field(
        None, description="Where the cover comes from: BGG, a page of the rule book, or an image the user uploaded")


class UnderstandingStatus(BaseModel):
    """State of the background understanding job (game model used by answers). Until 'ready' answers use the older path."""
    status: Literal["ready", "building", "missing", "failed"]
    progress: int | None = Field(None, ge=0, le=100, description="Percent of the running job (only while building)")


class GameListItem(ExternalFacts):
    game_id: int
    slug: str
    title: str
    status: GameStatus
    is_public: bool = True      # common library; False = a private game of the signed-in user (DECISIONS 35)
    documents_count: int
    pages_total: int
    created_at: datetime | None = None
    is_custom: bool  # uploaded by the user (base document source_url == "local:upload")
    understanding: UnderstandingStatus | None = None
    can_edit: bool = Field(False, description="The signed-in user may rename the game and change its cover")


class UploadGameResponse(BaseModel):
    game_id: int
    job_id: str


class GameDocument(BaseModel):
    id: str
    title: str
    kind: DocKind
    role: DocRole
    language: str | None = None
    pages: int | None = None
    status: DocStatus
    classified_by: str | None = None
    evidence_ok: bool | None = None
    evidence_quote: str | None = None
    base_document_id: str | None = None
    heavy: bool = False  # PDF file > 12 MB: the UI shows page images instead of pdf.js
    ocr: bool = False    # a scan whose text was recognised automatically (OCR): quotes may contain recognition errors


class DocumentGroups(BaseModel):
    base: list[GameDocument] = []
    expansion: list[GameDocument] = []
    appendix: list[GameDocument] = []
    compatible: list[GameDocument] = []
    unknown: list[GameDocument] = []


class Range(BaseModel):
    min: int | None = None
    max: int | None = None


class ProfileFieldSource(BaseModel):
    document_id: str
    page: int


class GameProfile(BaseModel):
    """SPEC 7 (F15). Missing fields are null and not shown."""
    players: Range | None = None
    duration_min: Range | None = None
    age_min: int | None = None
    modes: list[Literal["solo", "coop", "team", "competitive"]] | None = None
    difficulty_levels: list[str] | None = None
    scenarios: list[str] | None = None
    variants: list[str] | None = None
    sources: dict[str, ProfileFieldSource] = Field(default_factory=dict, description="field name -> source page")


class GameCard(ExternalFacts):
    id: int
    slug: str
    title: str
    status: GameStatus
    is_public: bool = True
    job_id: str | None = None
    documents: DocumentGroups
    profile: GameProfile | None = None
    players: Range | None = Field(None, description="Shortcut copy of profile.players")
    ask_ready: bool = Field(False, description="Fast stage finished: /ask is available")
    classification_pending: bool = Field(False, description="A classify job is queued/running or some non-scan document is not classified yet")
    understanding: UnderstandingStatus | None = None
    can_edit: bool = Field(False, description="The signed-in user may rename the game and change its cover")


class DocumentPatch(BaseModel):
    """PATCH /api/documents/{id} (F14). All fields optional."""
    kind: DocKind | None = None
    role: DocRole | None = None
    base_document_id: str | None = None
    game_id: int | None = Field(None, description="Game whose grouping is being corrected")


# ---------- jobs ----------
class JobStatus(BaseModel):
    id: str
    type: JobType
    status: JobState
    progress: int = Field(0, ge=0, le=100)
    step: str | None = None
    error: str | None = None
    game_id: int | None = None


# ---------- ask ----------
class AskSettings(BaseModel):
    players: int | None = None
    mode: Literal["solo", "coop", "team", "competitive"] | None = None
    extra: dict[str, str] = {}


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    document_ids: list[str] = []
    settings: AskSettings = AskSettings()
    conversation_id: int | None = None
    dispute: bool = Field(False, description="The question describes a disagreement between players: the answer gives a "
                          "verdict per position (AskResponse.dispute)")


class Citation(BaseModel):
    document_id: str
    page: int
    quote: str
    verified: bool | None = Field(None, description="null = not checked")
    page_match: bool | None = None
    expansion_title: str | None = None
    chunk_id: str | None = Field(None, description="Retrieved chunk that verified the quote; pass it to /highlight as chunk_id. "
                                 "null = unverified or old message")
    quote_translation: str | None = Field(None, description="Machine translation of `quote` into the user's language; "
                                          "absent/null if the document is in that language or the code check failed")
    translation_checked: bool | None = Field(None, description="true = translation passed the code check; "
                                             "false = it was produced but rejected (quote_translation is null)")
    kind: Literal["figure"] | None = Field(None, description="'figure' = the citation is a stored description of a figure on `page` "
                                           "(index-time model text, not a verbatim quote of the rulebook; /highlight shows the figure's box); "
                                           "null = ordinary text quote")
    quote_display: str | None = Field(None, description="`quote` with line-break hyphenation removed ('две- рей' -> 'дверей'), for display only; "
                                      "verification and highlighting use `quote`. null = same as `quote`")


class Hint(BaseModel):
    document_id: str
    title: str
    section: str | None = None


class TokenUsage(BaseModel):
    prompt: int = 0
    completion: int = 0


class Timings(BaseModel):
    total_s: float
    rewrite_s: float | None = None
    retrieval_s: float | None = None
    generation_s: float | None = None


# ---------- web fallback (unofficial answers from the web; OFF by default) ----------
class WebAskRequest(BaseModel):
    question: str = Field(min_length=1)
    document_ids: list[str] = []
    conversation_id: int | None = None
    message_id: int | None = Field(None, description="The refusal message (from /ask) this web search follows")


class WebSource(BaseModel):
    title: str
    url: str
    domain: str
    kind: Literal["bgg", "se", "web"]
    verified: bool = Field(description="The quote from this source was found in the page text (technical)")
    quote_found: bool = Field(False, description="Same meaning as `verified`: the quote was found in the page text")
    quote: str | None = Field(None, description="Verbatim quote that confirmed the answer (the complete supporting passage; can be several hundred words)")
    source_type: Literal["forum_bgg", "qa_se", "publisher", "reddit", "video", "other"] = Field(
        "other", description="Type by domain only; 'publisher' is NOT a guarantee that the source is official")


class WebAnswerResponse(BaseModel):
    answer: str
    lang: Lang
    refusal: bool
    sources: list[WebSource]
    label: Literal["unofficial"] = "unofficial"
    notice: str = Field(description="Code-made user notice that the answer is unofficial (localized)")
    reason: Literal["off_topic", "not_found"] | None = Field(
        None, description="Set when refusal=true: off_topic = question is not about this game (no credits spent); "
                          "not_found = nothing on the web answers this question")
    weak: bool = Field(False, description="Partial answer or no verified quote: show 'check the source'")
    cached: bool = False
    credits_used: int = Field(0, description="Tavily credits spent by THIS request (0 for a cached answer)")
    model: str
    provider: str
    fallback_used: bool
    timings: Timings | None = None
    tokens: TokenUsage = TokenUsage()
    message_id: int
    conversation_id: int


class WebFallbackStatus(BaseModel):
    enabled: bool
    mode: Literal["button", "auto"]
    credits_left_month: int | None = None
    per_client_left: int | None = None


class Continues(BaseModel):
    """The answer covers only the first part of a section (sequence / general questions); the rest is in the PDF."""
    pages: str = Field(description='Pages of the part that was not shown, e.g. "4–6" or "7"')
    document_id: str
    page: int = Field(description="First page of that part (for a future 'open the rules' button)")
    section_title: str = Field("", description="Title of the section that goes on (original casing)")
    kind: Literal["setup", "turn", "other"] = "other"
    label: str = Field("", description="Neutral link label in the answer language, e.g. 'Далі в правилах: «Setup», с. 4–5'")


class AutoDocument(BaseModel):
    document_id: str
    title: str


class ExternalSource(BaseModel):
    """A non-rulebook source the answer relies on (never a citation): BoardGameGeek facts given to the model."""
    kind: Literal["bgg"] = "bgg"
    label: str = "BoardGameGeek"
    url: str | None = Field(None, description="The game's BoardGameGeek page, if known")
    fields_used: list[str] = Field(default_factory=list, description="Which BGG fields appear in the answer: "
                                   "playing_time, players, min_age")


class CitationSpan(BaseModel):
    start: int = Field(description="Character offset in `answer` (start of the sentence / list item)")
    end: int = Field(description="Character offset in `answer` (end of the sentence; the marker goes after it)")
    citation_indexes: list[int] = Field(description="0-based indexes into `citations`")


class DisputePosition(BaseModel):
    who: str
    claim: str
    verdict: Literal["right", "partly", "wrong", "unclear"]


class DisputeVerdict(BaseModel):
    positions: list[DisputePosition] = Field(default_factory=list, description="The positions the asker described, each "
                                             "with the verdict of the rules; [] when the model gave none")


class TermNote(BaseModel):
    original: str = Field(description="The term as the rules write it")
    translation: str = Field(description="The term as the answer writes it")
    start: int = Field(description="Offset of the term in `answer` (the (i) mark goes after `end`)")
    end: int
    sentence: str | None = Field(None, description="A rules sentence that uses the term (picked by code, not generated)")
    document_id: str | None = None
    page: int | None = None
    chunk_id: str | None = None
    role: str | None = Field(None, description="What the term is for in the game (key concept of the game model)")
    sentence_translation: str | None = Field(None, description="`sentence` translated into the answer language (checked "
                                             "like quote translations); null when the rules are in that language")


class AskResponse(BaseModel):
    answer: str
    lang: Lang
    refusal: bool
    citations: list[Citation]
    understood_as: str | None = None
    hint: Hint | None = None
    continues: Continues | None = Field(None, description="Set when the section continues beyond the shown fragments "
                                        "(a link `label`; nothing is appended to `answer`)")
    term_notes: list[TermNote] = Field(default_factory=list, description="Translated game terms of the answer with a "
                                       "short note each (experiments/term_notes.yaml); [] when the answer is in the rules' language")
    citation_spans: list[CitationSpan] = Field(default_factory=list, description="Which sentence of `answer` is supported "
                                               "by which citation; offsets match `answer` exactly; [] on any error")
    auto_documents: list[AutoDocument] = Field(default_factory=list, description="Documents named in the question that "
                                               "were added to the search scope for this answer only")
    sources_external: list[ExternalSource] = Field(default_factory=list, description="Non-rulebook sources the answer "
                                                   "uses (BoardGameGeek); [] when none. Not citations")
    simplified: bool = Field(False, description="True when the plain-language rewrite (two-stage answer) was used")
    mode: Literal["general", "term", "dispute"] | None = None   # general: anchor fragments added; term: "what is X" question
    dispute: DisputeVerdict | None = Field(None, description="Dispute mode only: who is right by the rules")
    model: str
    provider: str
    fallback_used: bool
    latency_s: float            # = timings.total_s
    timings: Timings | None = None
    tokens: TokenUsage
    message_id: int
    conversation_id: int
    # present ONLY when the web fallback switch is on (otherwise the keys are absent from the JSON)
    web_fallback_available: bool | None = Field(None, description="Refusal and the web search can be offered")
    web: WebAnswerResponse | None = Field(None, description="mode=auto: the web answer that followed the refusal")


class FeedbackRequest(BaseModel):
    value: Literal[1, -1]
    comment: str | None = None


class VoiceStatus(BaseModel):
    asr: bool = Field(description="Questions by voice are available (speech recogniser installed and enabled)")
    tts: list[str] = Field(default_factory=list, description="Languages answers can be read aloud in")


class TranscribeResponse(BaseModel):
    text: str = Field(description="Recognised question; empty if nothing was said")
    seconds: float = Field(description="Length of the recording")
    hinted: bool = Field(description="The game's terms were given to the recogniser")
    lang: str = Field("uk", description="Language the recording was recognised in (detected between uk and en unless "
                      "the request fixed it)")


class FollowupsResponse(BaseModel):
    message_id: int
    questions: list[str] = Field(default_factory=list, description="Up to 3 follow-up questions for chips under the "
                                 "answer; [] for refusals or when the suggestion call failed")


class FeedbackResponse(BaseModel):
    ok: bool = True
    message_id: int


# ---------- content (SPEC 7) ----------
class SourceRef(BaseModel):
    document_id: str
    page: int


class ExtraQuote(BaseModel):
    """Additional citation attached by the support check (content/support.py) to a sentence that the original quote
    did not cover: a verbatim passage of the rules (document language)."""
    document_id: str
    page: int
    quote: str
    quote_translation: str | None = None


class ContentSupport(BaseModel):
    """Per-card result of the sentence-support check (content/support.py); optional, absent in older rows."""
    threshold: float
    sentences: int                  # sentences before the check
    unchecked: int = 0              # too short / section without a verified quote: not judged
    unsupported_before: int = 0     # below threshold against the section's citations
    repaired_retrieval: int = 0     # fixed by attaching a retrieved passage as an extra citation
    repaired_rewrite: int = 0       # fixed by the one model rewrite of the section
    dropped: int = 0                # removed from the card
    unsupported_share_before: float = 0.0
    dropped_share: float = 0.0      # dropped / sentences: the unsupported share that remains (the gate uses it)
    rewrite_calls: int = 0


class OverviewParagraph(BaseModel):
    heading: str | None = None
    text: str
    sources: list[SourceRef] = []
    # verbatim phrase (document language) for highlighting in the rules; null if it could not be verified
    quote: str | None = None
    quote_translation: str | None = Field(None, description="Machine translation of `quote` into the content language "
                                          "(null if the document is in that language or the check failed)")
    translation_checked: bool | None = None
    extra_quotes: list[ExtraQuote] = []
    term_notes: list[TermNote] = Field(default_factory=list, description="(i) notes for the game terms of `text` "
                                       "(offsets into `text`; content/term_marks.py)")


class OverviewContent(BaseModel):
    kind: Literal["overview"] = "overview"
    paragraphs: list[OverviewParagraph]
    # S4.2 extension: only if stated literally in the rules text, else null
    players: str | None = None
    duration: str | None = None
    age: str | None = None
    support: ContentSupport | None = None


class ChecklistItem(BaseModel):
    text: str
    document_id: str | None = None
    page: int | None = None
    has_source: bool = True
    quote: str | None = None   # verified verbatim phrase for highlighting, else null
    quote_translation: str | None = Field(None, description="Machine translation of `quote` into the content language "
                                          "(null if the document is in that language or the check failed)")
    translation_checked: bool | None = None
    extra_quotes: list[ExtraQuote] = []
    term_notes: list[TermNote] = Field(default_factory=list, description="(i) notes for the game terms of `text` "
                                       "(offsets into `text`; content/term_marks.py)")


class ChecklistContent(BaseModel):
    kind: Literal["checklist"] = "checklist"
    players: int | None = None
    document_ids: list[str] = []
    items: list[ChecklistItem]
    support: ContentSupport | None = None


class QuizQuestion(BaseModel):
    question: str
    options: list[str] = Field(min_length=2)
    correct_index: int
    explanation: str | None = None
    document_id: str
    page: int
    quote: str
    quote_translation: str | None = Field(None, description="Machine translation of `quote` into the quiz language "
                                          "(null if the document is in that language or the check failed)")
    translation_checked: bool | None = None


class QuizContent(BaseModel):
    kind: Literal["quiz"] = "quiz"
    questions: list[QuizQuestion]
    support: ContentSupport | None = None    # per-question support check (content/support.check_quiz); absent in older rows
    level: Literal["basic", "standard", "expert"] | None = None   # difficulty (quiz.LEVELS); absent before app-quiz-v7


class ProfileContent(BaseModel):
    kind: Literal["profile"] = "profile"
    profile: GameProfile


ContentBody = Annotated[
    Union[OverviewContent, ChecklistContent, QuizContent, ProfileContent], Field(discriminator="kind")
]


class ContentResponse(BaseModel):
    """200 with content, or 202 with job_id and content=null."""
    kind: ContentKind
    status: Literal["ready", "pending"]
    lang: Lang
    content: ContentBody | None = None
    job_id: str | None = None
    model: str | None = None
    provider: str | None = None
    prompt_version: str | None = None


# ---------- pdf highlight ----------
class Rect(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float


class HighlightResponse(BaseModel):
    rects: list[Rect]
    page: int
    page_size: tuple[float, float] = Field(description="(width, height) in PDF points")
    kind: Literal["exact", "approx", "chunk", "none"] = Field(
        "exact", description="how the rects were found: exact quote, best-matching text block(s), the retrieved chunk's region, or nothing (show the whole page)")
    requested_page: int | None = Field(None, description="page asked for; differs from `page` when the quote was found on a neighbouring page (defaults to `page`)")
    page_corrected: bool = Field(False, description="true when `page` is a neighbour (+1/-1) of the requested page")
    coverage: float | None = Field(None, description="approx only: share (0..1) of the quote's content words found in the rects")


# ---------- conversation history (anonymous, per X-Client-Id) ----------
class ConversationSummary(BaseModel):
    id: int
    title: str | None = None
    updated_at: datetime
    message_count: int
    last_question: str | None = None


class RecentConversation(BaseModel):
    id: int
    game_id: int
    game_title: str
    title: str | None = None
    last_question: str | None = None
    updated_at: datetime


class ConversationMessage(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    text: str
    lang: Lang | None = None
    created_at: datetime
    answer: AskResponse | None = Field(None, description="Assistant messages from /ask, rebuilt from the stored "
                                       "payload (old rows may lack newer fields -> defaults)")
    web_answer: WebAnswerResponse | None = Field(None, description="Assistant messages from /ask-web")
    web_for: int | None = Field(None, description="For web answers: id of the refusal message they follow")
    understood_as: str | None = Field(None, description="User messages: how the follow-up was understood")


class ConversationDetail(BaseModel):
    id: int
    game_id: int
    title: str | None = None
    messages: list[ConversationMessage]


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=120)


# ---------------------------------------------------------------- accounts (DECISIONS 35)
class Me(BaseModel):
    id: int
    email: str
    name: str
    is_admin: bool = False


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    name: str | None = Field(None, max_length=80)


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PublishRequest(BaseModel):
    public: bool = True


class GameListItemVisibility(BaseModel):
    game_id: int
    is_public: bool


class CoverPageRequest(BaseModel):
    page: int = Field(ge=1, description="Page of the game's base PDF to use as the cover")


class CoverInfo(BaseModel):
    game_id: int
    cover_url: str | None = None
    cover_source: Literal["bgg", "pdf", "upload"] | None = None


class RenameRequest(BaseModel):
    title: str = Field(max_length=1000, description="New name; trimmed, 1-120 characters")


class RenameResponse(BaseModel):
    game_id: int
    title: str

