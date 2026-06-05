from __future__ import annotations

from dataclasses import asdict
from uuid import UUID

from sqlalchemy import desc, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Answer, Conversation, Document, DocumentChunk, SourceCollection, UserQuery
from app.assistant.types import AskRequest, Citation, ConversationTurn, RoutePlan, SourcePassage


class PostgresKnowledgeStore:
    """Database adapter hiding schema details from the assistant workflow."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def record_question(self, request: AskRequest, route: RoutePlan | None = None) -> UUID:
        conversation_id = None
        if request.conversation_id:
            conversation_id = await self.ensure_conversation(
                request.conversation_id, request.user_id
            )

        result = await self.session.execute(
            insert(UserQuery)
            .values(
                user_id=request.user_id,
                conversation_id=conversation_id,
                query_text=request.question,
                detected_intent=route.intent if route else None,
                risk_level=route.risk_level if route else "normal",
                route=asdict(route) if route else {},
            )
            .returning(UserQuery.id)
        )
        await self.session.commit()
        return result.scalar_one()

    async def ensure_conversation(self, conversation_id: str, user_id: str | None = None) -> UUID:
        conv_uuid = UUID(conversation_id)
        existing = await self.session.execute(
            select(Conversation.id).where(Conversation.id == conv_uuid)
        )
        if existing.scalar_one_or_none():
            return conv_uuid

        await self.session.execute(
            insert(Conversation).values(id=conv_uuid, user_id=user_id)
        )
        await self.session.commit()
        return conv_uuid

    async def get_conversation_history(
        self, conversation_id: UUID, limit: int = 5
    ) -> tuple[ConversationTurn, ...]:
        stmt = (
            select(UserQuery.query_text, Answer.final_answer, Answer.doctrinal_status)
            .join(Answer, Answer.query_id == UserQuery.id)
            .where(UserQuery.conversation_id == conversation_id)
            .order_by(desc(UserQuery.created_at))
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return tuple(
            ConversationTurn(
                question=row.query_text,
                answer=row.final_answer,
                doctrinal_status=row.doctrinal_status,
            )
            for row in reversed(rows)  # oldest first
        )

    async def find_passages(
        self,
        question: str,
        domains: tuple[str, ...],
        limit: int = 8,
    ) -> tuple[SourcePassage, ...]:
        # MVP: domain-filtered retrieval. The adapter owns the implementation, so
        # replacing this with hybrid pgvector + full-text search will not ripple
        # through the workflow.
        search_text = _expand_retrieval_query(question, domains)
        relevance = func.greatest(
            func.similarity(DocumentChunk.content, search_text),
            func.similarity(DocumentChunk.section_ref, search_text),
            func.similarity(Document.title, search_text),
        )
        stmt = (
            select(DocumentChunk, Document, SourceCollection)
            .join(Document, Document.id == DocumentChunk.document_id)
            .join(SourceCollection, SourceCollection.id == Document.collection_id)
            .where(SourceCollection.domain.in_(domains))
            .order_by(desc(relevance), DocumentChunk.chunk_index)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return tuple(
            SourcePassage(
                id=chunk.id,
                source_title=doc.title,
                section_ref=chunk.section_ref or doc.canonical_ref or doc.title,
                content=chunk.content,
                domain=collection.domain,
                score=None,
                url=doc.url,
            )
            for chunk, doc, collection in rows
        )

    async def record_answer(
        self,
        query_id: UUID,
        answer: str,
        citations: tuple[Citation, ...],
        confidence_level: str,
        doctrinal_status: str,
    ) -> UUID:
        result = await self.session.execute(
            insert(Answer)
            .values(
                query_id=query_id,
                final_answer=answer,
                citations=[asdict(c) for c in citations],
                confidence_level=confidence_level,
                doctrinal_status=doctrinal_status,
            )
            .returning(Answer.id)
        )
        await self.session.commit()
        return result.scalar_one()


def _expand_retrieval_query(question: str, domains: tuple[str, ...]) -> str:
    q = question.lower()
    additions: list[str] = []

    # ── Prayer composition expansions ──
    # When the user asks for help praying, expand to the theological terms that
    # will retrieve relevant Scripture and Catechism passages for the composer.
    if any(term in q for term in ("sick", "illness", "healing", "hospital", "cancer", "recover")):
        additions.extend(("heal", "healing", "sick", "infirm", "anointing",
                          "health", "physician", "wholeness", "restore"))
    if any(term in q for term in ("grief", "died", "death", "mourn", "loss", "passed away", "funeral")):
        additions.extend(("grief", "mourn", "death", "resurrection", "consolation",
                          "comfort", "afflicted", "eternal rest", "hope"))
    if any(term in q for term in ("anxious", "anxiety", "worry", "afraid", "fear", "stress")):
        additions.extend(("fear not", "do not be afraid", "peace", "trust", "anxiety",
                          "cast your cares", "worry", "calm", "storm"))
    if any(term in q for term in ("guidance", "decision", "discernment", "direction", "lost", "confused")):
        additions.extend(("wisdom", "discernment", "guide", "light", "path",
                          "way truth life", "counsel", "spirit of wisdom"))
    if any(term in q for term in ("gratitude", "grateful", "thankful", "thanks", "bless")):
        additions.extend(("thanks", "thanksgiving", "praise", "glorify", "magnify",
                          "bless", "gratitude", "gift"))
    if any(term in q for term in ("forgiveness", "forgive", "sin", "guilt", "shame", "sorry", "regret")):
        additions.extend(("forgive", "mercy", "sin", "reconciliation", "absolution",
                          "contrite", "penitent", "pardon", "compassion"))
    if any(term in q for term in ("family", "children", "spouse", "husband", "wife", "parent", "mother", "father", "son", "daughter")):
        additions.extend(("family", "children", "spouse", "love", "household",
                          "holy family", "nazareth", "covenant"))
    if any(term in q for term in ("work", "job", "career", "school", "exam", "study", "business")):
        additions.extend(("work", "labour", "vocation", "calling", "diligence",
                          "toil", "blessing", "fruitful", "joseph"))
    if any(term in q for term in ("protection", "danger", "safe", "safety", "travel", "journey")):
        additions.extend(("protect", "guardian", "angel", "refuge", "fortress",
                          "shield", "michael", "safe", "deliver"))
    if any(term in q for term in ("lonely", "loneliness", "alone", "isolated")):
        additions.extend(("alone", "lonely", "forsaken", "presence", "emmanuel",
                          "comfort", "community", "nearness"))
    if any(term in q for term in ("strength", "courage", "difficult", "struggle", "suffering", "cross")):
        additions.extend(("strength", "strong", "courage", "endure", "cross",
                          "suffering", "weakness", "power", "grace sufficient"))
    if any(term in q for term in ("peace", "calm", "rest", "sleep", "peace of mind")):
        additions.extend(("peace", "rest", "calm", "still", "quiet", "tranquil",
                          "my peace i give", "do not let your hearts"))

    # ── Cross-domain topic expansions ──
    # These fire regardless of which domains are routed, ensuring that
    # every specialist has a chance to find relevant passages.
    if any(term in q for term in ("pentecost", "holy spirit", "spirit", "tongues of fire")):
        additions.extend(("pentecost", "holy spirit", "spirit", "tongues", "fire",
                          "acts 2", "paraclete", "comforter", "advocate", "gifts"))
    if any(term in q for term in ("resurrection", "risen", "rise again", "easter")):
        additions.extend(("resurrection", "risen", "rise", "tomb", "third day",
                          "death", "life", "easter"))
    if any(term in q for term in ("creation", "genesis", "made the world")):
        additions.extend(("creation", "genesis", "beginning", "heaven and earth",
                          "creator", "made"))
    if any(term in q for term in ("incarnation", "became man", "word made flesh")):
        additions.extend(("incarnation", "flesh", "born", "virgin", "word",
                          "became man"))
    if any(term in q for term in ("heaven", "hell", "purgatory", "afterlife", "judgment")):
        additions.extend(("heaven", "hell", "purgatory", "judgment", "eternal life",
                          "death", "salvation", "damnation"))
    if any(term in q for term in ("grace", "free will", "predestination")):
        additions.extend(("grace", "free will", "merit", "justification",
                          "predestination", "election"))
    if any(term in q for term in ("original sin", "fall", "adam", "eve")):
        additions.extend(("original sin", "fall", "adam", "eve", "concupiscence",
                          "paradise", "disobedience"))
    if any(term in q for term in ("suffering", "evil", "theodicy", "problem of evil")):
        additions.extend(("suffering", "evil", "cross", "redemption", "pain",
                          "trials"))
    if any(term in q for term in ("priest", "priesthood", "ordination", "holy orders")):
        additions.extend(("priest", "priesthood", "ordination", "holy orders",
                          "bishop", "deacon", "ministry", "sacrament"))
    if any(term in q for term in ("marriage", "matrimony", "wedding", "spouse")):
        additions.extend(("marriage", "matrimony", "covenant", "spouse",
                          "husband", "wife", "sacrament"))

    # ── Domain-specific expansions ──
    if "catechism" in domains:
        if any(term in q for term in ("eucharist", "communion", "real presence")):
            additions.extend(("source and summit", "sacrament", "sacrifice", "presence"))
        if any(term in q for term in ("mary", "blessed mother", "mother of god")):
            additions.extend(("mother of god", "immaculate", "assumption", "blessed virgin"))
        if any(term in q for term in ("confession", "reconciliation", "forgive sins")):
            additions.extend(("penance", "reconciliation", "confession", "forgiveness"))
        if any(term in q for term in ("baptism", "confirmation", "sacrament")):
            additions.extend(("sacrament", "grace", "character", "christian initiation"))
        if any(term in q for term in ("trinity", "father", "son", "holy spirit")):
            additions.extend(("trinity", "father", "son", "holy spirit", "consubstantial"))
        if any(term in q for term in ("sin", "mortal", "venial", "conscience")):
            additions.extend(("mortal sin", "venial sin", "conscience", "grave matter"))

    if "scripture" in domains:
        if any(term in q for term in ("eucharist", "communion", "bread of life")):
            additions.extend(("flesh", "blood", "eat", "drink", "meat indeed", "drink indeed"))
        if any(term in q for term in ("mary", "blessed mother", "hail mary", "mother of god")):
            additions.extend(("hail", "full of grace", "blessed", "mother of my lord"))
        if any(term in q for term in ("church", "peter", "pope", "keys", "bind", "loose")):
            additions.extend(("peter", "rock", "church", "keys", "bind", "loose"))
        if any(term in q for term in ("faith", "works", "justification")):
            additions.extend(("faith", "works", "justified", "not by faith only"))
        if any(term in q for term in ("confession", "forgive sins", "absolution")):
            additions.extend(("whose sins", "forgive", "retained"))

    if "church_fathers" in domains:
        if any(term in q for term in ("eucharist", "communion", "real presence")):
            additions.extend(("eucharist", "flesh", "blood", "altar", "sacrifice", "sacrament"))
        if any(term in q for term in ("bishop", "church", "authority", "apostolic")):
            additions.extend(("bishop", "presbyters", "deacons", "apostles", "catholic church"))
        if any(term in q for term in ("martyr", "persecution", "smyrna")):
            additions.extend(("martyr", "smyrna", "polycarp", "suffering", "persecution"))
        if any(term in q for term in ("ignatius", "clement", "polycarp", "didache", "hermas")):
            additions.extend(("ignatius", "clement", "polycarp", "didache", "hermas"))
        if any(term in q for term in ("augustine", "confessions", "city of god")):
            additions.extend(("augustine", "confessions", "city of god", "grace", "predestination"))
        if any(term in q for term in ("chrysostom", "homily", "homilies")):
            additions.extend(("chrysostom", "homily", "liturgy", "preaching", "sermon"))
        if any(term in q for term in ("ambrose", "milan")):
            additions.extend(("ambrose", "milan", "clergy", "duties", "virtue"))
        if any(term in q for term in ("hippolytus", "heresy", "heresies")):
            additions.extend(("hippolytus", "heresy", "refutation", "gnostic"))
        if any(term in q for term in ("trinity", "god", "nature", "person")):
            additions.extend(("trinity", "substance", "person", "nature", "godhead"))
        if any(term in q for term in ("grace", "free will", "predestination", "salvation")):
            additions.extend(("grace", "free will", "predestination", "election", "merit"))
        if any(term in q for term in ("baptism", "sacrament")):
            additions.extend(("baptism", "regeneration", "washing", "initiation"))

    if "canon_law" in domains:
        if any(term in q for term in ("marriage", "annul", "annulment", "wedding")):
            additions.extend(("marriage", "matrimony", "impediment", "nullity", "convalidation"))
        if any(term in q for term in ("tribunal", "trial", "judge", "judicial")):
            additions.extend(("tribunal", "judicial", "advocate", "procurator", "sentence"))
        if any(term in q for term in ("bishop", "pastor", "parish", "diocese")):
            additions.extend(("bishop", "pastor", "parish", "diocese", "ordinary", "jurisdiction"))
        if any(term in q for term in ("sacrament", "baptism", "eucharist", "confirmation")):
            additions.extend(("sacrament", "minister", "licit", "valid", "form", "matter"))
        if any(term in q for term in ("penalty", "excommunication", "sanction")):
            additions.extend(("penalty", "delict", "excommunication", "interdict", "censure"))
        if any(term in q for term in ("obligation", "precept", "law")):
            additions.extend(("obligation", "precept", "dispensation", "custom", "legislator"))

    if "councils" in domains:
        if any(term in q for term in ("trinity", "god", "nature", "person")):
            additions.extend(("consubstantial", "hypostasis", "nature", "person", "homoousios"))
        if any(term in q for term in ("christ", "incarnation", "two natures")):
            additions.extend(("incarnation", "hypostatic union", "theotokos", "nature", "person"))
        if any(term in q for term in ("eucharist", "communion", "real presence")):
            additions.extend(("transubstantiation", "sacrifice", "mass", "species", "presence"))
        if any(term in q for term in ("pope", "infallibility", "primacy")):
            additions.extend(("infallibility", "primacy", "jurisdiction", "peter", "magisterium"))
        if any(term in q for term in ("justification", "grace", "faith", "works")):
            additions.extend(("justification", "grace", "merit", "faith", "charity"))
        if any(term in q for term in ("nicaea", "creed", "symbol")):
            additions.extend(("creed", "symbol", "anathema", "definition", "profession"))

    if not additions:
        return question
    return f"{question} {' '.join(additions)}"
