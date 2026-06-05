from __future__ import annotations

from dataclasses import dataclass

from app.assistant.types import AskRequest, Citation, ConversationTurn, SourcePassage, SpecialistDraft


@dataclass(frozen=True)
class SynthesisResult:
    """Structured output from the pastoral synthesizer.

    explanation  — clean narrative prose with no raw source dumps; suitable
                   for display as the primary answer text.
    full_answer  — explanation + inline source excerpt block; kept for
                   backwards-compatible single-string consumers.
    source_block — the formatted source-excerpt section on its own, so
                   clients that render citations separately can omit it.
    """
    explanation: str
    full_answer: str
    source_block: str


class PastoralSpecialistSLM:
    """Rewrites grounded specialist drafts into warm, accessible language.

    Unlike the Bible or Catechism specialists, this does not retrieve its own
    passages. It takes source-grounded evidence from sibling specialists and
    produces an answer that an everyday Catholic (or curious non-Catholic)
    can understand without a theology degree.
    """

    name = "pastoral"

    async def synthesize(
        self,
        request: AskRequest,
        drafts: tuple[SpecialistDraft, ...],
        citations: tuple[Citation, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> SynthesisResult:
        q = request.question.lower()

        # Check if the user is asking for a specific prayer text
        prayer = _match_prayer(q)
        if prayer is not None:
            text = _prayer_response(prayer, drafts)
            return SynthesisResult(explanation=text, full_answer=text, source_block="")

        completed = tuple(d for d in drafts if d.status == "completed")

        if not completed:
            text = _fallback(request)
            return SynthesisResult(explanation=text, full_answer=text, source_block="")

        topic = _detect_topic(q)

        if history and _is_follow_up(q):
            text = _follow_up_response(request, completed, citations, history, topic)
            return SynthesisResult(explanation=text, full_answer=text, source_block="")

        opening = _opening(request, topic)
        source_block = _source_block(completed)
        bridge = _bridge(topic)
        encouragement = _encouragement(topic)

        # Explanation: narrative only — opening context, synthesis bridge, and
        # an invitation to go deeper. No raw source excerpts.
        explanation_parts = [opening]
        if bridge:
            explanation_parts.append(bridge)
        explanation_parts.append(encouragement)
        explanation = "\n\n".join(explanation_parts)

        # Full answer: explanation + the source excerpts block for clients
        # that consume a single string.
        if source_block:
            full_answer = f"{explanation}\n\n{source_block}"
        else:
            full_answer = explanation

        return SynthesisResult(
            explanation=explanation,
            full_answer=full_answer,
            source_block=source_block,
        )

    async def draft(
        self,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
    ) -> SpecialistDraft:
        pastoral = tuple(p for p in passages if p.domain == "pastoral")
        if not pastoral:
            return SpecialistDraft(
                specialist=self.name,
                content=_fallback(request),
                status="no_context",
            )

        citations = tuple(
            Citation(
                source_title=p.source_title,
                section_ref=p.section_ref,
                quote=p.content[:300],
                url=p.url,
            )
            for p in pastoral[:2]
        )
        context = "\n".join(f"- {p.content[:200]}" for p in pastoral[:3])
        return SpecialistDraft(
            specialist=self.name,
            content=(
                f"Pastoral guidance for: {request.question}\n\n"
                f"{context}"
            ),
            citations=citations,
        )


def _detect_topic(question: str) -> str:
    if any(t in question for t in ("eucharist", "communion", "body and blood", "bread of life", "real presence")):
        return "eucharist"
    if any(t in question for t in ("pentecost", "holy spirit", "spirit", "tongues of fire", "paraclete")):
        return "holy_spirit"
    if any(t in question for t in ("mary", "blessed mother", "hail mary", "our lady", "mother of god")):
        return "mary"
    if any(t in question for t in ("confess", "confession", "reconciliation", "forgive", "penance", "absolution")):
        return "confession"
    if any(t in question for t in ("baptism", "baptize", "christening")):
        return "baptism"
    if any(t in question for t in ("church", "peter", "pope", "authority", "keys")):
        return "church_authority"
    if any(t in question for t in ("faith", "works", "justification", "saved", "salvation")):
        return "faith_works"
    if any(t in question for t in ("resurrection", "risen", "rise again", "easter")):
        return "resurrection"
    if any(t in question for t in ("trinity", "three persons", "father son holy spirit")):
        return "trinity"
    if any(t in question for t in ("saint", "saints", "intercession", "pray to")):
        return "saints"
    if any(t in question for t in ("sin", "mortal", "venial", "conscience")):
        return "sin"
    if any(t in question for t in ("prayer", "pray", "rosary", "how to pray")):
        return "prayer"
    if any(t in question for t in ("canon", "annul", "annulment", "marriage", "tribunal", "impediment", "dispensation", "ecclesiastical")):
        return "canon_law"
    if any(t in question for t in ("council", "nicaea", "trent", "vatican ii", "vatican i", "chalcedon", "constantinople", "lateran", "ephesus", "ecumenical council", "conciliar", "decree")):
        return "councils"
    return "general"


def _opening(request: AskRequest, topic: str) -> str:
    openers = {
        "eucharist": (
            "Great question! The Eucharist is at the very heart of Catholic life. "
            "Catholics believe that during Mass, the bread and wine truly become "
            "the Body and Blood of Jesus Christ."
        ),
        "mary": (
            "This is a beautiful topic. Catholics have a deep love for Mary, the Mother "
            "of Jesus. She holds a special place in the faith - not as someone we worship, "
            "but as someone we honor and ask to pray for us."
        ),
        "confession": (
            "Confession (also called Reconciliation) is one of the most personal "
            "and healing parts of Catholic life. It's where Catholics bring their "
            "sins to God through a priest and receive forgiveness."
        ),
        "baptism": (
            "Baptism is the first sacrament - the doorway into the Christian life. "
            "It's the moment a person is welcomed into the family of God and the Church."
        ),
        "holy_spirit": (
            "Pentecost is one of the most important events in Christian history. "
            "Fifty days after Easter, the Holy Spirit descended upon the Apostles "
            "in tongues of fire, empowering them to go out and preach the Gospel "
            "to all nations. Catholics consider it the birthday of the Church."
        ),
        "resurrection": (
            "The Resurrection of Jesus is the very heart of the Christian faith. "
            "On the third day after his crucifixion, Jesus rose from the dead, "
            "conquering sin and death forever. Without the Resurrection, as "
            "St. Paul says, our faith would be in vain."
        ),
        "church_authority": (
            "The Catholic Church traces its authority all the way back to Jesus himself, "
            "who gave special leadership to the Apostle Peter."
        ),
        "faith_works": (
            "This is one of the most important questions in Christian life. "
            "Catholics believe that faith and works go hand in hand - you can't "
            "really have one without the other."
        ),
        "trinity": (
            "The Trinity is one of the deepest mysteries of the Christian faith. "
            "Catholics believe in one God who exists as three Persons: the Father, "
            "the Son, and the Holy Spirit."
        ),
        "saints": (
            "The saints are men and women who lived extraordinary lives of faith. "
            "Catholics look to them as role models and ask for their prayers, "
            "much like asking a friend to pray for you."
        ),
        "sin": (
            "The Church teaches that sin is a real part of human life, but so is "
            "God's mercy. Understanding the difference between types of sin helps "
            "us grow closer to God."
        ),
        "prayer": (
            "Prayer is simply talking with God - and listening, too. The Catholic "
            "tradition has a rich variety of ways to pray, from simple conversations "
            "with God to ancient, time-tested practices."
        ),
        "canon_law": (
            "Canon Law is the legal framework that governs the life of the Catholic Church. "
            "The current Code (1983) covers everything from the sacraments to tribunals, "
            "and it's designed to protect the rights of the faithful and maintain order "
            "in the Church's mission."
        ),
        "councils": (
            "The ecumenical councils are among the most authoritative voices in the Catholic "
            "tradition. When the bishops of the world gather together with the Pope, their "
            "teachings carry the highest weight in defining doctrine and guiding the faith."
        ),
    }
    return openers.get(topic, f"That's a wonderful question. Here's what the Catholic faith teaches.")


def _source_block(drafts: tuple[SpecialistDraft, ...]) -> str:
    """Format source excerpts from all contributing specialists.

    Returns a string the client can render as a 'Sources' section, or an
    empty string if no passages were retrieved. No bridge or narrative here —
    this is purely source material.
    """
    source_sections: list[str] = []
    for draft in drafts:
        passages = _extract_source_passages(draft.content, draft.specialist)
        if not passages:
            continue
        label = _source_label(draft.specialist)
        trimmed: list[str] = []
        for p in passages[:3]:
            if ": " in p[2:]:
                ref_end = p.index(": ", 2) + 2
                ref = p[2:ref_end - 2].strip()
                excerpt = p[ref_end:ref_end + 150].rstrip()
                if len(p) > ref_end + 150:
                    excerpt += "..."
                trimmed.append(f"  • {ref} — {excerpt}")
            else:
                trimmed.append(f"  {p[:160]}")
        formatted = "\n".join(trimmed)
        source_sections.append(f"From {label}:\n{formatted}")

    return "\n\n".join(source_sections)


def _body(drafts: tuple[SpecialistDraft, ...], topic: str) -> str:
    # Collect meaningful content from every specialist that contributed.
    # Each specialist's passages are presented under a source heading so
    # the user can see how different parts of the tradition speak to the
    # question — e.g. Scripture grounds a teaching, the Catechism explains
    # its meaning, a council defines it authoritatively, and canon law
    # governs its practice.
    source_sections: list[str] = []

    for draft in drafts:
        passages = _extract_source_passages(draft.content, draft.specialist)
        if not passages:
            continue
        label = _source_label(draft.specialist)
        # Trim each passage to keep the response readable:
        # show the section reference and a brief excerpt (up to ~150 chars of content)
        trimmed: list[str] = []
        for p in passages[:3]:
            # p looks like "- Acts 2:1-4: And when the day of Pentecost..."
            if ": " in p[2:]:  # skip the leading "- "
                ref_end = p.index(": ", 2) + 2
                ref = p[2:ref_end - 2].strip()
                excerpt = p[ref_end:ref_end + 150].rstrip()
                if len(p) > ref_end + 150:
                    excerpt += "..."
                trimmed.append(f"  • {ref} — {excerpt}")
            else:
                trimmed.append(f"  {p[:160]}")
        formatted = "\n".join(trimmed)
        source_sections.append(f"From {label}:\n{formatted}")

    if not source_sections:
        return "The sources we have don't directly address this yet, but the Church has much to say on this topic."

    combined = "\n\n".join(source_sections)
    bridge = _bridge(topic)
    if bridge:
        return f"{combined}\n\n{bridge}"
    return combined


def _extract_source_passages(content: str, specialist: str) -> list[str]:
    """Pull the actual retrieved passage lines from a specialist draft.

    Specialist drafts follow this format:
        {Label} specialist draft for: {question}

        The strongest retrieved {label} grounding is: {refs}.

        Retrieved {Label}:
        - Section Ref: passage content...
        - Section Ref: passage content...

    We want just the '- Section Ref: ...' lines, which contain the real
    source material each specialist found.
    """
    passages: list[str] = []
    in_retrieved = False

    for line in content.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        # Detect the start of the retrieved passages block
        lower = stripped.lower()
        if lower.startswith("retrieved ") and lower.endswith(":"):
            in_retrieved = True
            continue

        # The passage lines start with "- "
        if in_retrieved and stripped.startswith("- "):
            passages.append(stripped)
            continue

        # If we were in retrieved mode and hit a non-passage line, stop
        if in_retrieved and not stripped.startswith("- "):
            in_retrieved = False

    return passages


def _source_label(specialist: str) -> str:
    return {
        "scripture": "Scripture",
        "bible": "Scripture",
        "catechism": "the Catechism",
        "church_fathers": "the Church Fathers",
        "canon_law": "Canon Law",
        "councils": "the Ecumenical Councils",
    }.get(specialist, specialist.replace("_", " ").title())


def _bridge(topic: str) -> str:
    """A brief synthesis paragraph that ties the sources together."""
    bridges = {
        "eucharist": (
            "Taken together, these sources show how Scripture, Tradition, and the "
            "Church's teaching authority all converge on the same truth: the Eucharist "
            "is the real Body and Blood of Christ, not merely a symbol."
        ),
        "mary": (
            "These sources show how Scripture, the Church's teaching, and early "
            "Christian tradition all honour Mary's unique role - not as someone to "
            "worship, but as a mother to turn to in prayer."
        ),
        "confession": (
            "Together these sources show that Confession is not a human invention - "
            "it flows from Christ's own words to the Apostles and has been practiced "
            "since the earliest days of the Church."
        ),
        "faith_works": (
            "Reading these sources together, the Catholic position becomes clear: "
            "faith and works are inseparable. Genuine faith bears fruit in action, "
            "and good works flow from a living relationship with God."
        ),
        "church_authority": (
            "These sources converge on one picture: Jesus established a visible "
            "Church with real authority, entrusted to Peter and the Apostles, and "
            "passed down in an unbroken line to today."
        ),
        "canon_law": (
            "In practical terms, Canon Law translates theology into governance - "
            "protecting the sacraments, safeguarding the faithful's rights, and "
            "ensuring the Church can carry out its mission in an orderly way."
        ),
        "councils": (
            "These conciliar decrees carry the highest teaching authority in the "
            "Church. When an ecumenical council defines something, it reflects the "
            "collective discernment of the bishops in union with the Pope, guided "
            "by the Holy Spirit."
        ),
        "holy_spirit": (
            "Taken together, these sources show that the Holy Spirit is not just "
            "a historical event at Pentecost but an ongoing, living presence in the "
            "Church — guiding, sanctifying, and empowering believers to this day."
        ),
        "resurrection": (
            "These sources converge on the most fundamental Christian claim: "
            "that Jesus truly rose from the dead, bodily, and that this event "
            "transforms everything — our understanding of death, our hope for "
            "eternal life, and the meaning of every sacrament."
        ),
    }
    return bridges.get(topic, "")


def _encouragement(topic: str) -> str:
    encouragements = {
        "eucharist": (
            "If you'd like to learn more, attending Mass and watching how the community "
            "receives the Eucharist can be a powerful experience, even as an observer."
        ),
        "confession": (
            "If you're thinking about going to Confession, know that priests hear "
            "everything and judge nothing. It's meant to be a place of healing."
        ),
        "mary": (
            "If you'd like to start, the Hail Mary is a simple, beautiful prayer "
            "that Catholics have prayed for centuries."
        ),
        "prayer": (
            "If you're not sure where to start, even a simple \"God, help me today\" "
            "counts. There's no wrong way to begin."
        ),
        "canon_law": (
            "If you're navigating a specific canonical question - like marriage, "
            "annulment, or parish governance - speaking with your diocesan tribunal "
            "or a canon lawyer is always a good step."
        ),
        "councils": (
            "If you'd like to go deeper, reading the documents of the councils "
            "themselves can be powerful. The early creeds especially are prayed "
            "at every Sunday Mass to this day."
        ),
        "holy_spirit": (
            "If you'd like to experience Pentecost more deeply, the Church celebrates "
            "it as a feast fifty days after Easter. The Confirmation sacrament is "
            "sometimes called a 'personal Pentecost' — a new outpouring of the Spirit "
            "in your own life."
        ),
        "resurrection": (
            "If you want to go deeper, reading the Resurrection accounts side by side "
            "(Matthew 28, Mark 16, Luke 24, John 20-21) is incredibly rich. "
            "Each Gospel tells the story from a different angle, yet they all agree "
            "on the central fact: the tomb was empty and Jesus appeared alive."
        ),
    }
    default = (
        "If you have more questions, don't hesitate to ask. The Catholic faith "
        "is rich and deep, and every question is a good one."
    )
    return encouragements.get(topic, default)


def _is_follow_up(question: str) -> bool:
    follow_up_signals = (
        "what do you mean",
        "can you explain",
        "tell me more",
        "more about",
        "what about",
        "how does",
        "how do",
        "why is",
        "why do",
        "why does",
        "what is",
        "what are",
        "could you",
        "can you",
        "elaborate",
        "clarify",
        "expand",
        "specifically",
        "in more detail",
        "give me an example",
        "for example",
        "like what",
        "such as",
        "meaning",
        "how so",
        "go on",
        "continue",
        "and what",
        "but what",
        "but why",
        "but how",
        "so what",
        "so does",
        "so is",
        "that mean",
        "does that",
        "is that",
        "really",
        "seriously",
        "actually",
    )
    return any(signal in question for signal in follow_up_signals)


def _detect_follow_up_intent(question: str) -> str:
    q = question.lower()
    if any(t in q for t in ("what do you mean", "clarify", "meaning", "does that mean", "is that", "explain")):
        return "clarify"
    if any(t in q for t in ("tell me more", "more about", "elaborate", "expand", "in more detail", "go on", "continue")):
        return "deepen"
    if any(t in q for t in ("example", "like what", "such as", "how does that work", "in practice")):
        return "example"
    if any(t in q for t in ("why", "how come", "reason", "but why", "but how")):
        return "why"
    if any(t in q for t in ("what about", "and what", "but what", "so what", "so does")):
        return "related"
    return "deepen"


def _follow_up_response(
    request: AskRequest,
    drafts: tuple[SpecialistDraft, ...],
    citations: tuple[Citation, ...],
    history: tuple[ConversationTurn, ...],
    topic: str,
) -> str:
    intent = _detect_follow_up_intent(request.question.lower())
    last_answer = history[-1].answer if history else ""
    last_question = history[-1].question if history else ""

    # Use the topic from the original question if the follow-up is generic
    if topic == "general" and history:
        topic = _detect_topic(last_question.lower())

    body = _body(drafts, topic)
    connector = _follow_up_connector(intent, last_answer, topic)

    return f"{connector}\n\n{body}"


def _follow_up_connector(intent: str, last_answer: str, topic: str) -> str:
    if intent == "clarify":
        connectors = {
            "eucharist": (
                "Let me put it another way. When the Church says the bread and wine "
                "\"become\" the Body and Blood of Christ, it means a real change happens - "
                "not just a symbolic one. The appearances of bread and wine remain, "
                "but what it truly *is* changes completely. The Church calls this "
                "\"transubstantiation.\""
            ),
            "mary": (
                "To clarify - Catholics don't pray to Mary the way they pray to God. "
                "When Catholics \"pray to\" Mary, they're asking her to intercede - "
                "to bring their prayers to God. Think of it like asking your mom "
                "to put in a good word for you."
            ),
            "confession": (
                "To be clearer about this - the priest doesn't forgive sins on his own "
                "authority. He acts \"in persona Christi\" (in the person of Christ). "
                "Jesus gave this power to the Apostles in John 20:23, and it has been "
                "passed down through ordination ever since."
            ),
            "faith_works": (
                "Let me clarify. Catholics don't believe you can \"earn\" your way to heaven "
                "by doing good things. Rather, genuine faith transforms you from the inside, "
                "and that transformation naturally shows up in how you live."
            ),
            "church_authority": (
                "To clarify - when Catholics talk about papal authority, they don't mean "
                "the Pope can say whatever he wants and it becomes doctrine. Papal infallibility "
                "is very narrowly defined and has only been formally invoked a handful of times "
                "in 2,000 years."
            ),
            "canon_law": (
                "To clarify - Canon Law isn't just arbitrary rules. Each canon is rooted in "
                "theology and pastoral concern. For example, the marriage canons exist to protect "
                "the dignity and permanence of the sacrament, not to create red tape."
            ),
            "councils": (
                "To clarify - not every statement from a council carries the same weight. "
                "Dogmatic definitions (like the Nicene Creed) are infallible. Disciplinary "
                "decrees (like liturgical rules) can be changed by a later council or pope."
            ),
        }
        return connectors.get(topic, "Let me explain that a bit more clearly.")

    if intent == "deepen":
        connectors = {
            "eucharist": (
                "Going deeper on this - the Eucharist isn't just one teaching among many. "
                "The Church calls it the \"source and summit\" of the entire Christian life. "
                "Everything in the faith points toward it and flows from it."
            ),
            "mary": (
                "There's more to this. The Church has four major teachings about Mary: "
                "her Immaculate Conception (conceived without original sin), her perpetual "
                "virginity, her role as Mother of God, and her Assumption into heaven."
            ),
            "confession": (
                "There's more depth here. The sacrament isn't just about listing sins - "
                "it involves genuine contrition (being truly sorry), confessing to the priest, "
                "receiving absolution, and doing a penance (usually a prayer or act of service) "
                "as a sign of your desire to change."
            ),
            "faith_works": (
                "To go deeper - the Catholic view is that faith and works are like two sides "
                "of the same coin. St. James wrote, \"Faith without works is dead.\" It's not "
                "that works save you, but that a truly living faith can't help but produce them."
            ),
            "church_authority": (
                "Going deeper - the Catholic understanding of Church authority is rooted in "
                "\"apostolic succession.\" The bishops today are considered the direct successors "
                "of the original twelve Apostles, with the Pope as the successor of Peter."
            ),
            "canon_law": (
                "Going deeper - the 1983 Code of Canon Law has 1,752 canons organized into "
                "seven books covering everything from the rights of the laity to penal sanctions. "
                "It replaced the 1917 Code and was shaped heavily by the reforms of Vatican II."
            ),
            "councils": (
                "Going deeper - there have been 21 ecumenical councils in Church history. "
                "The early ones (like Nicaea and Chalcedon) defined core beliefs about Christ "
                "and the Trinity. Later councils like Trent and Vatican II shaped how the Church "
                "worships and engages with the modern world."
            ),
        }
        return connectors.get(topic, "Building on what I said before, here's more.")

    if intent == "example":
        connectors = {
            "eucharist": (
                "Here's how it works in practice. During Mass, when the priest says the "
                "words of consecration (\"This is my body... this is my blood\"), Catholics "
                "believe the bread and wine undergo a real change. Afterward, the host is "
                "treated with deep reverence - genuflecting, a tabernacle lamp, Eucharistic "
                "adoration - because it truly is Christ."
            ),
            "confession": (
                "Here's what it actually looks like. You enter a confessional (a small room "
                "or a face-to-face setting), say \"Bless me, Father, for I have sinned,\" "
                "share what's on your heart, the priest offers guidance, gives you a penance, "
                "and then says the prayer of absolution. The whole thing usually takes "
                "5-10 minutes."
            ),
            "mary": (
                "Here's a practical example. The Rosary is the most well-known Marian prayer. "
                "It involves meditating on events in the lives of Jesus and Mary while "
                "repeating the Hail Mary prayer. Many Catholics find it a peaceful, meditative "
                "way to pray."
            ),
            "canon_law": (
                "Here's a practical example. If a Catholic wants to marry a non-Catholic, "
                "Canon Law requires a \"dispensation from disparity of cult\" or \"mixed religion.\" "
                "This isn't to discourage the marriage - it's to make sure both parties understand "
                "the Catholic commitment to raising children in the faith."
            ),
            "councils": (
                "Here's a concrete example. At the Council of Nicaea in 325, the bishops "
                "debated whether Jesus was truly God or a created being. They settled it by "
                "defining that the Son is \"consubstantial with the Father\" - the same word "
                "Catholics still say in the Creed every Sunday."
            ),
        }
        return connectors.get(topic, "Here's a concrete example of what that looks like.")

    if intent == "why":
        connectors = {
            "eucharist": (
                "The reason Catholics believe this goes back to Jesus' own words. "
                "In John chapter 6, when many disciples left because his teaching was too hard, "
                "Jesus didn't soften it or say he was speaking metaphorically. He doubled down. "
                "The early Christians took him literally, and the Church has held that teaching ever since."
            ),
            "mary": (
                "The reason the Church honors Mary so deeply comes from Scripture itself. "
                "The angel called her \"full of grace.\" Elizabeth called her \"the mother of my Lord.\" "
                "And Jesus, from the cross, gave her to all of us when he said to John, "
                "\"Behold, your mother.\""
            ),
            "confession": (
                "The reason confession involves a priest goes back to John 20:23, where Jesus "
                "told the Apostles, \"Whose sins you shall forgive, they are forgiven them.\" "
                "The Church sees this as Jesus establishing a real sacrament, not just a general "
                "statement about forgiveness."
            ),
            "faith_works": (
                "The reason Catholics hold both faith and works together is because Scripture "
                "teaches both. Paul says we're saved by grace through faith. But James says "
                "faith without works is dead. The Church reads these together rather than "
                "picking one over the other."
            ),
            "canon_law": (
                "The reason Canon Law exists is that the Church, as a visible community, "
                "needs an ordered way to govern itself. Jesus didn't just found a spiritual "
                "movement - he established a Church with structure, leadership, and sacraments "
                "that require clear guidelines to administer properly."
            ),
            "councils": (
                "The reason councils carry such authority is that Jesus promised the Holy Spirit "
                "would guide the Church into all truth. When the bishops gather together in union "
                "with the Pope, Catholics believe the Spirit protects them from defining error "
                "in matters of faith and morals."
            ),
        }
        return connectors.get(topic, "Here's the reason behind this teaching.")

    # "related" or unknown
    return "Building on what we've been discussing, here's another angle."


# ── Prayer texts ─────────────────────────────────────────────


_PRAYERS: dict[str, tuple[str, str, str]] = {
    # key: (title, prayer_text, brief_context)
    "apostles_creed": (
        "The Apostles' Creed",
        (
            "I believe in God,\n"
            "the Father almighty,\n"
            "Creator of heaven and earth,\n"
            "and in Jesus Christ, His only Son, our Lord,\n"
            "who was conceived by the Holy Spirit,\n"
            "born of the Virgin Mary,\n"
            "suffered under Pontius Pilate,\n"
            "was crucified, died and was buried;\n"
            "He descended into hell;\n"
            "on the third day He rose again from the dead;\n"
            "He ascended into heaven,\n"
            "and is seated at the right hand of God the Father almighty;\n"
            "from there He will come to judge the living and the dead.\n"
            "I believe in the Holy Spirit,\n"
            "the holy catholic Church,\n"
            "the communion of saints,\n"
            "the forgiveness of sins,\n"
            "the resurrection of the body,\n"
            "and life everlasting. Amen."
        ),
        (
            "The Apostles' Creed is one of the oldest summaries of Christian faith, "
            "traditionally attributed to the twelve Apostles. It is prayed at the "
            "beginning of the Rosary and used in the Sacrament of Baptism. The Catechism "
            "of the Catholic Church (CCC 194) calls it \"a faithful summary of the "
            "Apostles' faith.\""
        ),
    ),
    "nicene_creed": (
        "The Nicene Creed",
        (
            "I believe in one God,\n"
            "the Father almighty,\n"
            "maker of heaven and earth,\n"
            "of all things visible and invisible.\n"
            "I believe in one Lord Jesus Christ,\n"
            "the Only Begotten Son of God,\n"
            "born of the Father before all ages.\n"
            "God from God, Light from Light,\n"
            "true God from true God,\n"
            "begotten, not made, consubstantial with the Father;\n"
            "through him all things were made.\n"
            "For us men and for our salvation\n"
            "he came down from heaven,\n"
            "and by the Holy Spirit was incarnate of the Virgin Mary,\n"
            "and became man.\n"
            "For our sake he was crucified under Pontius Pilate,\n"
            "he suffered death and was buried,\n"
            "and rose again on the third day\n"
            "in accordance with the Scriptures.\n"
            "He ascended into heaven\n"
            "and is seated at the right hand of the Father.\n"
            "He will come again in glory\n"
            "to judge the living and the dead\n"
            "and his kingdom will have no end.\n"
            "I believe in the Holy Spirit, the Lord, the giver of life,\n"
            "who proceeds from the Father and the Son,\n"
            "who with the Father and the Son is adored and glorified,\n"
            "who has spoken through the prophets.\n"
            "I believe in one, holy, catholic and apostolic Church.\n"
            "I confess one Baptism for the forgiveness of sins\n"
            "and I look forward to the resurrection of the dead\n"
            "and the life of the world to come. Amen."
        ),
        (
            "The Nicene Creed was originally defined at the First Council of Nicaea "
            "in 325 and expanded at the Council of Constantinople in 381. It is "
            "professed at every Sunday Mass and solemnity. Unlike the Apostles' Creed, "
            "it explicitly addresses heresies about Christ's divine nature with the "
            "word \"consubstantial\" (homoousios)."
        ),
    ),
    "hail_mary": (
        "The Hail Mary",
        (
            "Hail Mary, full of grace,\n"
            "the Lord is with thee.\n"
            "Blessed art thou amongst women,\n"
            "and blessed is the fruit of thy womb, Jesus.\n"
            "Holy Mary, Mother of God,\n"
            "pray for us sinners,\n"
            "now and at the hour of our death. Amen."
        ),
        (
            "The first half of the Hail Mary comes directly from Scripture - the "
            "Angel Gabriel's greeting (Luke 1:28) and Elizabeth's exclamation "
            "(Luke 1:42). The second half is the Church's own petition, asking "
            "Mary's intercession. It is the central prayer of the Rosary."
        ),
    ),
    "our_father": (
        "The Our Father (Lord's Prayer)",
        (
            "Our Father, who art in heaven,\n"
            "hallowed be Thy name;\n"
            "Thy kingdom come,\n"
            "Thy will be done\n"
            "on earth as it is in heaven.\n"
            "Give us this day our daily bread,\n"
            "and forgive us our trespasses,\n"
            "as we forgive those who trespass against us;\n"
            "and lead us not into temptation,\n"
            "but deliver us from evil. Amen."
        ),
        (
            "The Our Father is the prayer Jesus himself taught his disciples "
            "(Matthew 6:9-13, Luke 11:2-4). The Catechism calls it \"the summary "
            "of the whole Gospel\" (CCC 2761). It is prayed at every Mass and is "
            "the most fundamental Christian prayer."
        ),
    ),
    "glory_be": (
        "The Glory Be (Doxology)",
        (
            "Glory be to the Father,\n"
            "and to the Son,\n"
            "and to the Holy Spirit,\n"
            "as it was in the beginning,\n"
            "is now, and ever shall be,\n"
            "world without end. Amen."
        ),
        (
            "The Glory Be is a short hymn of praise to the Holy Trinity. It is "
            "prayed after each decade of the Rosary and frequently throughout "
            "the Liturgy of the Hours."
        ),
    ),
    "act_of_contrition": (
        "Act of Contrition",
        (
            "O my God, I am heartily sorry\n"
            "for having offended Thee,\n"
            "and I detest all my sins\n"
            "because of Thy just punishments,\n"
            "but most of all because they offend Thee, my God,\n"
            "who art all good and deserving of all my love.\n"
            "I firmly resolve, with the help of Thy grace,\n"
            "to sin no more and to avoid the near occasions of sin. Amen."
        ),
        (
            "The Act of Contrition is prayed during the Sacrament of Reconciliation "
            "(Confession). Several versions exist; this is the traditional form. "
            "It expresses both sorrow for sin and a firm resolve to amend one's life."
        ),
    ),
    "hail_holy_queen": (
        "Hail, Holy Queen (Salve Regina)",
        (
            "Hail, holy Queen, Mother of mercy,\n"
            "our life, our sweetness and our hope.\n"
            "To thee do we cry, poor banished children of Eve;\n"
            "to thee do we send up our sighs,\n"
            "mourning and weeping in this valley of tears.\n"
            "Turn then, most gracious Advocate,\n"
            "thine eyes of mercy toward us,\n"
            "and after this our exile,\n"
            "show unto us the blessed fruit of thy womb, Jesus.\n"
            "O clement, O loving, O sweet Virgin Mary.\n"
            "Pray for us, O holy Mother of God,\n"
            "that we may be made worthy of the promises of Christ. Amen."
        ),
        (
            "The Salve Regina is one of the four Marian antiphons of the Church, "
            "traditionally prayed at the end of the Rosary and at Compline (Night "
            "Prayer). It dates to at least the 11th century."
        ),
    ),
    "memorare": (
        "The Memorare",
        (
            "Remember, O most gracious Virgin Mary,\n"
            "that never was it known\n"
            "that anyone who fled to thy protection,\n"
            "implored thy help, or sought thy intercession\n"
            "was left unaided.\n"
            "Inspired with this confidence,\n"
            "I fly to thee, O Virgin of virgins, my Mother;\n"
            "to thee do I come; before thee I stand,\n"
            "sinful and sorrowful.\n"
            "O Mother of the Word Incarnate,\n"
            "despise not my petitions,\n"
            "but in thy mercy hear and answer me. Amen."
        ),
        (
            "The Memorare is attributed to St. Bernard of Clairvaux, though its "
            "exact origin is uncertain. It was popularized by Fr. Claude Bernard "
            "in the 17th century. It is a beloved prayer of confidence in Mary's "
            "intercession."
        ),
    ),
    "angelus": (
        "The Angelus",
        (
            "V. The Angel of the Lord declared unto Mary,\n"
            "R. And she conceived of the Holy Spirit.\n"
            "Hail Mary...\n\n"
            "V. Behold the handmaid of the Lord,\n"
            "R. Be it done unto me according to thy word.\n"
            "Hail Mary...\n\n"
            "V. And the Word was made flesh,\n"
            "R. And dwelt among us.\n"
            "Hail Mary...\n\n"
            "V. Pray for us, O holy Mother of God,\n"
            "R. That we may be made worthy of the promises of Christ.\n\n"
            "Let us pray: Pour forth, we beseech Thee, O Lord,\n"
            "Thy grace into our hearts;\n"
            "that we, to whom the Incarnation of Christ Thy Son\n"
            "was made known by the message of an angel,\n"
            "may by His Passion and Cross\n"
            "be brought to the glory of His Resurrection.\n"
            "Through the same Christ our Lord. Amen."
        ),
        (
            "The Angelus is traditionally prayed three times daily - at 6 AM, noon, "
            "and 6 PM - when church bells ring. It commemorates the Incarnation, "
            "recalling the Angel Gabriel's announcement to Mary (Luke 1:26-38)."
        ),
    ),
    "st_michael": (
        "Prayer to St. Michael the Archangel",
        (
            "Saint Michael the Archangel,\n"
            "defend us in battle.\n"
            "Be our protection against the wickedness\n"
            "and snares of the devil;\n"
            "may God rebuke him, we humbly pray;\n"
            "and do thou, O Prince of the heavenly host,\n"
            "by the power of God,\n"
            "thrust into hell Satan and all evil spirits\n"
            "who prowl about the world\n"
            "seeking the ruin of souls. Amen."
        ),
        (
            "This prayer was composed by Pope Leo XIII in 1886 and was once prayed "
            "after every Low Mass. Many parishes have revived the practice. It asks "
            "St. Michael's protection against spiritual evil."
        ),
    ),
    "fatima_prayer": (
        "The Fatima Prayer",
        (
            "O my Jesus,\n"
            "forgive us our sins,\n"
            "save us from the fires of hell;\n"
            "lead all souls to heaven,\n"
            "especially those in most need of Thy mercy. Amen."
        ),
        (
            "This prayer was taught by Our Lady of Fatima to the three shepherd "
            "children in 1917. It is traditionally prayed after each decade of "
            "the Rosary."
        ),
    ),
    "sign_of_the_cross": (
        "The Sign of the Cross",
        (
            "In the name of the Father,\n"
            "and of the Son,\n"
            "and of the Holy Spirit. Amen."
        ),
        (
            "The Sign of the Cross is the most basic Catholic gesture and prayer. "
            "It begins and ends nearly every prayer, sacrament, and liturgy. While "
            "making the sign, Catholics touch their forehead, chest, left shoulder, "
            "then right shoulder, professing faith in the Holy Trinity."
        ),
    ),
    "grace_before_meals": (
        "Grace Before Meals",
        (
            "Bless us, O Lord,\n"
            "and these Thy gifts,\n"
            "which we are about to receive\n"
            "from Thy bounty,\n"
            "through Christ our Lord. Amen."
        ),
        (
            "This short blessing is the most common Catholic table prayer. "
            "Giving thanks before meals follows the example of Jesus, who "
            "blessed bread before breaking it (Matthew 14:19, Luke 24:30)."
        ),
    ),
    "grace_after_meals": (
        "Grace After Meals",
        (
            "We give Thee thanks, Almighty God,\n"
            "for all Thy benefits,\n"
            "who livest and reignest\n"
            "world without end. Amen.\n\n"
            "May the souls of the faithful departed,\n"
            "through the mercy of God, rest in peace. Amen."
        ),
        (
            "Grace after meals is a traditional practice of giving thanks to God "
            "after eating. The closing line remembering the faithful departed "
            "reflects the Catholic belief in praying for the dead."
        ),
    ),
    "guardian_angel": (
        "Prayer to One's Guardian Angel",
        (
            "Angel of God, my guardian dear,\n"
            "to whom God's love commits me here,\n"
            "ever this day be at my side,\n"
            "to light and guard, to rule and guide. Amen."
        ),
        (
            "This beloved children's prayer reflects the Catholic teaching that "
            "God assigns a guardian angel to every person (CCC 336, Matthew 18:10). "
            "Many Catholics learn it as their first prayer."
        ),
    ),
    "morning_offering": (
        "The Morning Offering",
        (
            "O Jesus, through the Immaculate Heart of Mary,\n"
            "I offer You my prayers, works, joys,\n"
            "and sufferings of this day\n"
            "for all the intentions of Your Sacred Heart,\n"
            "in union with the Holy Sacrifice of the Mass\n"
            "throughout the world,\n"
            "for the salvation of souls,\n"
            "in reparation for sins,\n"
            "and for the intentions of all our associates. Amen."
        ),
        (
            "The Morning Offering consecrates the entire day to God. It is the "
            "foundation of the Apostleship of Prayer, founded in 1844. By offering "
            "the day's ordinary activities, even mundane tasks become prayer."
        ),
    ),
    "eternal_rest": (
        "Eternal Rest (Requiem Aeternam)",
        (
            "Eternal rest grant unto them, O Lord,\n"
            "and let perpetual light shine upon them.\n"
            "May they rest in peace. Amen.\n\n"
            "May their souls and the souls of all the faithful departed,\n"
            "through the mercy of God, rest in peace. Amen."
        ),
        (
            "This prayer for the dead is one of the most commonly prayed Catholic "
            "prayers. It is based on the Church's belief in Purgatory and the "
            "communion of saints — that the living can help the dead through prayer."
        ),
    ),
    "anima_christi": (
        "Anima Christi (Soul of Christ)",
        (
            "Soul of Christ, sanctify me.\n"
            "Body of Christ, save me.\n"
            "Blood of Christ, inebriate me.\n"
            "Water from the side of Christ, wash me.\n"
            "Passion of Christ, strengthen me.\n"
            "O good Jesus, hear me.\n"
            "Within Thy wounds hide me.\n"
            "Permit me not to be separated from Thee.\n"
            "From the wicked foe defend me.\n"
            "At the hour of my death call me,\n"
            "and bid me come to Thee,\n"
            "that with Thy saints I may praise Thee\n"
            "forever and ever. Amen."
        ),
        (
            "The Anima Christi dates to the early 14th century and is often "
            "prayed after receiving Holy Communion. St. Ignatius of Loyola placed "
            "it at the beginning of his Spiritual Exercises."
        ),
    ),
    "divine_mercy_chaplet": (
        "The Chaplet of Divine Mercy",
        (
            "Using rosary beads:\n\n"
            "Opening: Our Father, Hail Mary, Apostles' Creed.\n\n"
            "On the large beads (5 times):\n"
            "Eternal Father, I offer You the Body and Blood,\n"
            "Soul and Divinity of Your dearly beloved Son,\n"
            "Our Lord Jesus Christ,\n"
            "in atonement for our sins\n"
            "and those of the whole world.\n\n"
            "On the small beads (10 times each decade):\n"
            "For the sake of His sorrowful Passion,\n"
            "have mercy on us and on the whole world.\n\n"
            "Closing (3 times):\n"
            "Holy God, Holy Mighty One, Holy Immortal One,\n"
            "have mercy on us and on the whole world."
        ),
        (
            "The Chaplet of Divine Mercy was given by Jesus to St. Faustina "
            "Kowalska in the 1930s. It is prayed on ordinary rosary beads, "
            "typically at 3:00 PM (the Hour of Mercy). Pope John Paul II "
            "established Divine Mercy Sunday as a universal feast in 2000."
        ),
    ),
    "te_deum": (
        "Te Deum",
        (
            "We praise Thee, O God;\n"
            "we acknowledge Thee to be the Lord.\n"
            "All the earth doth worship Thee,\n"
            "the Father everlasting.\n"
            "To Thee all Angels cry aloud,\n"
            "the Heavens and all the Powers therein.\n"
            "To Thee Cherubim and Seraphim\n"
            "continually do cry:\n"
            "Holy, Holy, Holy, Lord God of hosts;\n"
            "heaven and earth are full of the majesty of Thy glory.\n"
            "The glorious company of the Apostles praise Thee.\n"
            "The goodly fellowship of the Prophets praise Thee.\n"
            "The noble army of Martyrs praise Thee.\n"
            "The holy Church throughout all the world\n"
            "doth acknowledge Thee:\n"
            "the Father of an infinite majesty;\n"
            "Thine adorable, true, and only Son;\n"
            "also the Holy Ghost, the Comforter."
        ),
        (
            "The Te Deum is one of the great hymns of the Church, dating to the "
            "4th century. It is traditionally attributed to Saints Ambrose and "
            "Augustine. It is sung on occasions of thanksgiving and at the end "
            "of the Office of Readings on Sundays and solemnities."
        ),
    ),
    "magnificat": (
        "The Magnificat (Canticle of Mary)",
        (
            "My soul magnifies the Lord,\n"
            "and my spirit rejoices in God my Savior,\n"
            "for He has looked with favor\n"
            "on the lowliness of His servant.\n"
            "Surely, from now on all generations\n"
            "will call me blessed;\n"
            "for the Mighty One has done great things for me,\n"
            "and holy is His name.\n"
            "His mercy is for those who fear Him\n"
            "from generation to generation.\n"
            "He has shown strength with His arm;\n"
            "He has scattered the proud\n"
            "in the thoughts of their hearts.\n"
            "He has brought down the powerful from their thrones,\n"
            "and lifted up the lowly;\n"
            "He has filled the hungry with good things,\n"
            "and sent the rich away empty.\n"
            "He has helped His servant Israel,\n"
            "in remembrance of His mercy,\n"
            "according to the promise He made to our ancestors,\n"
            "to Abraham and to his descendants forever."
        ),
        (
            "The Magnificat is Mary's song of praise from Luke 1:46-55, spoken "
            "when she visited her cousin Elizabeth. It is prayed every evening "
            "in the Liturgy of the Hours at Vespers (Evening Prayer). It is one "
            "of the most frequently sung canticles in Christian history."
        ),
    ),
    "benedictus": (
        "The Benedictus (Canticle of Zechariah)",
        (
            "Blessed be the Lord, the God of Israel;\n"
            "He has come to His people and set them free.\n"
            "He has raised up for us a mighty savior,\n"
            "born of the house of His servant David.\n"
            "Through His holy prophets He promised of old\n"
            "that He would save us from our enemies,\n"
            "from the hands of all who hate us.\n"
            "He promised to show mercy to our fathers\n"
            "and to remember His holy covenant.\n"
            "This was the oath He swore to our father Abraham:\n"
            "to set us free from the hands of our enemies,\n"
            "free to worship Him without fear,\n"
            "holy and righteous in His sight\n"
            "all the days of our life.\n"
            "You, my child, shall be called the prophet of the Most High;\n"
            "for you will go before the Lord to prepare His way,\n"
            "to give His people knowledge of salvation\n"
            "by the forgiveness of their sins.\n"
            "In the tender compassion of our God\n"
            "the dawn from on high shall break upon us,\n"
            "to shine on those who dwell in darkness\n"
            "and the shadow of death,\n"
            "and to guide our feet into the way of peace."
        ),
        (
            "The Benedictus is Zechariah's prophecy from Luke 1:68-79, spoken "
            "at the birth of his son John the Baptist. It is prayed every morning "
            "in the Liturgy of the Hours at Lauds (Morning Prayer)."
        ),
    ),
    "nunc_dimittis": (
        "The Nunc Dimittis (Canticle of Simeon)",
        (
            "Lord, now You let Your servant go in peace;\n"
            "Your word has been fulfilled.\n"
            "My own eyes have seen the salvation\n"
            "which You have prepared\n"
            "in the sight of every people:\n"
            "a light to reveal You to the nations\n"
            "and the glory of Your people Israel."
        ),
        (
            "The Nunc Dimittis is Simeon's prayer from Luke 2:29-32, spoken "
            "when he held the infant Jesus in the Temple. It is prayed every "
            "night in the Liturgy of the Hours at Compline (Night Prayer)."
        ),
    ),
    "come_holy_spirit": (
        "Come, Holy Spirit",
        (
            "Come, Holy Spirit, fill the hearts of Thy faithful\n"
            "and enkindle in them the fire of Thy love.\n\n"
            "V. Send forth Thy Spirit and they shall be created.\n"
            "R. And Thou shalt renew the face of the earth.\n\n"
            "Let us pray: O God, who didst instruct the hearts\n"
            "of the faithful by the light of the Holy Spirit,\n"
            "grant us in the same Spirit to be truly wise,\n"
            "and ever to rejoice in His consolation.\n"
            "Through Christ our Lord. Amen."
        ),
        (
            "This invocation of the Holy Spirit is prayed before important "
            "decisions, meetings, and studies. It is especially associated with "
            "Pentecost and Confirmation. The longer hymn Veni Creator Spiritus "
            "dates to the 9th century."
        ),
    ),
    "act_of_faith": (
        "Act of Faith",
        (
            "O my God, I firmly believe\n"
            "that Thou art one God in three Divine Persons:\n"
            "Father, Son, and Holy Spirit.\n"
            "I believe that Thy divine Son became man\n"
            "and died for our sins,\n"
            "and that He will come to judge the living and the dead.\n"
            "I believe these and all the truths\n"
            "which the holy Catholic Church teaches,\n"
            "because Thou hast revealed them,\n"
            "who canst neither deceive nor be deceived. Amen."
        ),
        (
            "The Act of Faith is one of the three theological virtue prayers "
            "(Faith, Hope, and Charity). These are traditionally prayed together "
            "as part of morning and evening devotions."
        ),
    ),
    "act_of_hope": (
        "Act of Hope",
        (
            "O my God, relying on Thy infinite goodness and promises,\n"
            "I hope to obtain pardon of my sins,\n"
            "the help of Thy grace,\n"
            "and life everlasting,\n"
            "through the merits of Jesus Christ,\n"
            "my Lord and Redeemer. Amen."
        ),
        (
            "The Act of Hope expresses trust in God's promises and mercy. "
            "Along with the Acts of Faith and Charity, it is one of the three "
            "traditional prayers of the theological virtues."
        ),
    ),
    "act_of_charity": (
        "Act of Charity (Act of Love)",
        (
            "O my God, I love Thee above all things\n"
            "with my whole heart and soul,\n"
            "because Thou art all good\n"
            "and worthy of all my love.\n"
            "I love my neighbor as myself\n"
            "for the love of Thee.\n"
            "I forgive all who have injured me,\n"
            "and I ask pardon of those whom I have injured. Amen."
        ),
        (
            "The Act of Charity completes the three theological virtue prayers. "
            "It echoes the Great Commandment (Matthew 22:37-39) — love of God "
            "above all things, and love of neighbor as oneself."
        ),
    ),
    "prayer_of_st_francis": (
        "Prayer of St. Francis",
        (
            "Lord, make me an instrument of Your peace:\n"
            "where there is hatred, let me sow love;\n"
            "where there is injury, pardon;\n"
            "where there is doubt, faith;\n"
            "where there is despair, hope;\n"
            "where there is darkness, light;\n"
            "where there is sadness, joy.\n\n"
            "O divine Master, grant that I may not so much seek\n"
            "to be consoled as to console,\n"
            "to be understood as to understand,\n"
            "to be loved as to love.\n"
            "For it is in giving that we receive,\n"
            "it is in pardoning that we are pardoned,\n"
            "and it is in dying that we are born to eternal life. Amen."
        ),
        (
            "Though commonly attributed to St. Francis of Assisi, this prayer "
            "actually dates to 1912 and was first published in a French magazine. "
            "It captures the Franciscan spirit of humility and service and has "
            "become one of the most widely known Christian prayers."
        ),
    ),
    "rosary": (
        "How to Pray the Rosary",
        (
            "The Rosary is a meditative prayer centered on events in the lives "
            "of Jesus and Mary, organized into four sets of mysteries.\n\n"
            "── Structure ──\n\n"
            "1. Make the Sign of the Cross and pray the Apostles' Creed\n"
            "   (on the crucifix).\n"
            "2. Pray one Our Father (first large bead).\n"
            "3. Pray three Hail Marys for faith, hope, and charity\n"
            "   (three small beads).\n"
            "4. Pray one Glory Be.\n"
            "5. Announce the first mystery, then pray one Our Father\n"
            "   (large bead).\n"
            "6. Pray ten Hail Marys while meditating on the mystery\n"
            "   (ten small beads = one decade).\n"
            "7. Pray one Glory Be and the Fatima Prayer after each decade.\n"
            "8. Repeat steps 5-7 for each of the five mysteries.\n"
            "9. After the fifth decade, pray the Hail Holy Queen.\n"
            "10. Close with the Sign of the Cross.\n\n"
            "── The Mysteries ──\n\n"
            "Joyful Mysteries (Monday, Saturday):\n"
            "  1. The Annunciation\n"
            "  2. The Visitation\n"
            "  3. The Nativity of Jesus\n"
            "  4. The Presentation in the Temple\n"
            "  5. The Finding of Jesus in the Temple\n\n"
            "Sorrowful Mysteries (Tuesday, Friday):\n"
            "  1. The Agony in the Garden\n"
            "  2. The Scourging at the Pillar\n"
            "  3. The Crowning with Thorns\n"
            "  4. The Carrying of the Cross\n"
            "  5. The Crucifixion and Death of Jesus\n\n"
            "Glorious Mysteries (Wednesday, Sunday):\n"
            "  1. The Resurrection\n"
            "  2. The Ascension\n"
            "  3. The Descent of the Holy Spirit\n"
            "  4. The Assumption of Mary\n"
            "  5. The Coronation of Mary as Queen of Heaven\n\n"
            "Luminous Mysteries (Thursday):\n"
            "  1. The Baptism of Jesus in the Jordan\n"
            "  2. The Wedding Feast at Cana\n"
            "  3. The Proclamation of the Kingdom of God\n"
            "  4. The Transfiguration\n"
            "  5. The Institution of the Eucharist"
        ),
        (
            "The Rosary developed gradually over centuries. The 150 Hail Marys "
            "mirror the 150 Psalms. The Luminous Mysteries were added by Pope "
            "John Paul II in 2002. The Rosary is the most popular Catholic "
            "devotion; Mary herself has asked for its recitation at Lourdes "
            "and Fatima. A full Rosary (all 20 mysteries) takes about an hour; "
            "most people pray five decades (one set of mysteries) in about "
            "15-20 minutes."
        ),
    ),
    "stations_of_the_cross": (
        "The Stations of the Cross",
        (
            "The Stations of the Cross follow Jesus' journey from His "
            "condemnation to His burial. At each station, pause to reflect "
            "on Christ's suffering.\n\n"
            "At each station, pray:\n"
            "V. We adore Thee, O Christ, and we bless Thee.\n"
            "R. Because by Thy holy Cross Thou hast redeemed the world.\n\n"
            "The Fourteen Stations:\n"
            "  I.    Jesus is condemned to death\n"
            "  II.   Jesus carries His Cross\n"
            "  III.  Jesus falls the first time\n"
            "  IV.   Jesus meets His Mother\n"
            "  V.    Simon of Cyrene helps Jesus carry the Cross\n"
            "  VI.   Veronica wipes the face of Jesus\n"
            "  VII.  Jesus falls the second time\n"
            "  VIII. Jesus meets the women of Jerusalem\n"
            "  IX.   Jesus falls the third time\n"
            "  X.    Jesus is stripped of His garments\n"
            "  XI.   Jesus is nailed to the Cross\n"
            "  XII.  Jesus dies on the Cross\n"
            "  XIII. Jesus is taken down from the Cross\n"
            "  XIV.  Jesus is laid in the tomb\n\n"
            "After the final station, it is customary to add a reflection "
            "on the Resurrection."
        ),
        (
            "The Stations of the Cross (Via Crucis) originated with pilgrims "
            "walking the route of Jesus' Passion in Jerusalem. By the Middle "
            "Ages, the practice was adapted for churches everywhere, with "
            "14 stations depicted around the walls. It is especially prayed "
            "on Fridays during Lent. Pope John Paul II introduced a Scriptural "
            "version of the Stations in 1991."
        ),
    ),
}

# Mapping of search phrases to prayer keys
_PRAYER_PATTERNS: list[tuple[tuple[str, ...], str]] = [
    # Creeds
    (("apostles creed", "apostle's creed", "apostles' creed"), "apostles_creed"),
    (("nicene creed", "nicean creed"), "nicene_creed"),
    # Core prayers
    (("hail mary", "the hail mary"), "hail_mary"),
    (("our father", "lord's prayer", "lords prayer", "the our father"), "our_father"),
    (("glory be", "doxology", "the glory be"), "glory_be"),
    (("sign of the cross",), "sign_of_the_cross"),
    # Mealtime
    (("grace before meals", "grace before eating", "blessing before meals", "meal prayer"), "grace_before_meals"),
    (("grace after meals", "grace after eating", "thanksgiving after meals"), "grace_after_meals"),
    # Marian
    (("hail holy queen", "salve regina"), "hail_holy_queen"),
    (("memorare", "the memorare"), "memorare"),
    (("angelus", "the angelus"), "angelus"),
    (("magnificat", "canticle of mary", "mary's canticle"), "magnificat"),
    # Sacramental & penitential
    (("act of contrition",), "act_of_contrition"),
    (("act of faith",), "act_of_faith"),
    (("act of hope",), "act_of_hope"),
    (("act of charity", "act of love"), "act_of_charity"),
    # Devotional
    (("st michael", "saint michael", "st. michael", "prayer to saint michael"), "st_michael"),
    (("fatima prayer", "o my jesus"), "fatima_prayer"),
    (("guardian angel", "angel of god"), "guardian_angel"),
    (("morning offering",), "morning_offering"),
    (("eternal rest", "requiem aeternam", "prayer for the dead"), "eternal_rest"),
    (("anima christi", "soul of christ"), "anima_christi"),
    (("divine mercy chaplet", "chaplet of divine mercy", "divine mercy"), "divine_mercy_chaplet"),
    (("come holy spirit", "veni creator", "come, holy spirit"), "come_holy_spirit"),
    (("prayer of st francis", "prayer of saint francis", "st francis prayer", "make me an instrument"), "prayer_of_st_francis"),
    (("te deum",), "te_deum"),
    # Canticles
    (("benedictus", "canticle of zechariah"), "benedictus"),
    (("nunc dimittis", "canticle of simeon"), "nunc_dimittis"),
    # Devotional practices (multi-part)
    (("rosary", "pray the rosary", "how to pray the rosary", "how to say the rosary"), "rosary"),
    (("stations of the cross", "way of the cross", "via crucis"), "stations_of_the_cross"),
]


def _match_prayer(question: str) -> tuple[str, str, str] | None:
    """Return (title, text, context) if the question asks for a known prayer."""
    q = question.lower()
    # Only match if the question is actually asking for the prayer
    # (not just mentioning it in a doctrinal question)
    # Only match if the question is directly asking for the prayer text.
    # Exclude "why" / "when" / "where" questions that merely mention a prayer.
    if any(q.startswith(w) for w in ("why ", "when ", "where ", "who ")):
        return None

    asking = any(
        signal in q
        for signal in (
            "what is",
            "what's",
            "what are",
            "recite",
            "text of",
            "words of",
            "how does the",
            "how do you pray the",
            "how do you say the",
            "tell me the",
            "give me the",
            "show me the",
            "what are the words",
        )
    )
    if not asking:
        return None

    for patterns, key in _PRAYER_PATTERNS:
        if any(p in q for p in patterns):
            return _PRAYERS[key]
    return None


def _prayer_response(
    prayer: tuple[str, str, str],
    drafts: tuple[SpecialistDraft, ...],
) -> str:
    title, text, context = prayer

    # Include any source context from specialists if available
    completed = tuple(d for d in drafts if d.status == "completed")
    source_body = _body(completed, "prayer") if completed else ""

    parts = [title, "", text, "", context]

    if source_body and "sources we have don't" not in source_body:
        parts.extend(["", "From the sources:", "", source_body])

    return "\n".join(parts)


def _fallback(request: AskRequest) -> str:
    return (
        "That's a thoughtful question. While I don't have specific source passages "
        "to draw from right now, the Catholic Church has a long and rich tradition "
        "of teaching on this topic. A parish priest or RCIA instructor would be "
        "a great person to talk to for a deeper conversation."
    )
