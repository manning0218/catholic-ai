from __future__ import annotations

from app.assistant.types import AskRequest, Citation, SourcePassage, SpecialistDraft


# ── Intent detection ──────────────────────────────────────────────────────────

_COMPOSE_SIGNALS = (
    "help me pray",
    "help me say a prayer",
    "write a prayer",
    "compose a prayer",
    "create a prayer",
    "make a prayer",
    "give me a prayer",
    "i need a prayer",
    "prayer for",
    "pray for",
    "i don't know what to say",
    "i don't know how to pray",
    "i don't know what to pray",
    "what should i say to god",
    "what do i say to god",
    "how do i talk to god",
    "how do i pray about",
    "words to pray",
    "words for a prayer",
    "help me talk to god",
    "help me talk to jesus",
    "i want to pray but",
    "can you write a prayer",
    "can you help me pray",
    "a prayer for",
    "short prayer for",
    "morning prayer for",
    "evening prayer for",
    "bedtime prayer",
    "prayer before",
    "prayer after",
    "prayer of",
    "prayer to",
)


def is_prayer_composition_request(question: str) -> bool:
    q = question.lower()
    return any(signal in q for signal in _COMPOSE_SIGNALS)


# ── Intention / topic extraction ──────────────────────────────────────────────

def _detect_intention(question: str) -> str:
    """Pull out what the user is specifically praying about."""
    q = question.lower()
    for signal in sorted(_COMPOSE_SIGNALS, key=len, reverse=True):
        if signal in q:
            idx = q.index(signal) + len(signal)
            remainder = question[idx:].strip().lstrip("., ").strip()
            if len(remainder) > 3:
                return remainder
            break
    return question.strip()


def _detect_prayer_topic(question: str) -> str:
    q = question.lower()
    if any(t in q for t in ("patience", "patient", "waiting", "slow to anger", "endure", "long-suffering")):
        return "patience"
    if any(t in q for t in ("sick", "illness", "healing", "health", "hospital", "recover", "cancer", "disease")):
        return "healing"
    if any(t in q for t in ("grief", "loss", "died", "death", "mourn", "mourning", "passed away", "funeral")):
        return "grief"
    if any(t in q for t in ("anxiety", "anxious", "worry", "worried", "fear", "afraid", "stress", "overwhelm")):
        return "anxiety"
    if any(t in q for t in ("guidance", "decision", "direction", "discernment", "don't know what to do", "lost", "confused")):
        return "guidance"
    if any(t in q for t in ("gratitude", "grateful", "thankful", "thanks", "bless", "blessed")):
        return "gratitude"
    if any(t in q for t in ("forgiveness", "forgive", "sin", "confess", "sorry", "guilt", "shame", "regret")):
        return "forgiveness"
    if any(t in q for t in ("anger", "angry", "rage", "temper", "wrath", "irritat")):
        return "anger"
    if any(t in q for t in ("humility", "humble", "pride", "arrogance", "ego")):
        return "humility"
    if any(t in q for t in ("trust", "doubt", "faith", "believe", "uncertain")):
        return "trust"
    if any(t in q for t in ("family", "children", "child", "spouse", "husband", "wife", "parent", "mother", "father", "son", "daughter")):
        return "family"
    if any(t in q for t in ("work", "job", "career", "school", "exam", "study", "business")):
        return "vocation"
    if any(t in q for t in ("protection", "danger", "safe", "safety", "travel", "journey")):
        return "protection"
    if any(t in q for t in ("lonely", "loneliness", "alone", "isolated", "friend", "relationship")):
        return "loneliness"
    if any(t in q for t in ("strength", "courage", "difficult", "hard time", "struggle", "suffering", "cross")):
        return "strength"
    if any(t in q for t in ("peace", "peace of mind", "calm", "rest", "sleep")):
        return "peace"
    if any(t in q for t in ("morning", "start of day", "beginning of day", "wake up")):
        return "morning"
    if any(t in q for t in ("evening", "night", "bedtime", "end of day", "before sleep")):
        return "evening"
    if any(t in q for t in ("mass", "eucharist", "communion", "before mass", "after mass", "before communion")):
        return "eucharist"
    if any(t in q for t in ("confession", "reconciliation", "before confession")):
        return "confession"
    return "general"


# ── Source material ───────────────────────────────────────────────────────────

class _SourceMaterial:
    def __init__(self, passages: tuple[SourcePassage, ...]):
        self.scripture: list[SourcePassage] = []
        self.catechism: list[SourcePassage] = []
        self.fathers: list[SourcePassage] = []

        for p in passages:
            if p.domain in {"scripture", "bible"}:
                self.scripture.append(p)
            elif p.domain == "catechism":
                self.catechism.append(p)
            elif p.domain == "church_fathers":
                self.fathers.append(p)

    def has_content(self) -> bool:
        return bool(self.scripture or self.catechism or self.fathers)

    def all_content(self) -> list[str]:
        """Return all passage content as a flat list for theme extraction."""
        texts = []
        for p in self.scripture[:4]:
            texts.append(p.content)
        for p in self.catechism[:2]:
            texts.append(p.content)
        for p in self.fathers[:2]:
            texts.append(p.content)
        return texts


# ── Theme extraction ──────────────────────────────────────────────────────────
# These functions read the *content* of retrieved passages and extract the
# theological ideas expressed — not as quotes to embed, but as truths to pray.

def _extract_themes(topic: str, sources: _SourceMaterial) -> list[str]:
    """Extract theological themes from retrieved passages.

    Returns a list of theme keys that the prayer composer can use to
    select the right prayer body paragraphs. Themes come from what the
    passages actually say, not from a fixed lookup.
    """
    combined = " ".join(sources.all_content()).lower()
    themes: list[str] = []

    # God's nature and attributes
    if any(w in combined for w in ("eternal", "everlasting", "from everlasting", "age to age", "forever")):
        themes.append("god_eternal")
    if any(w in combined for w in ("mercy", "merciful", "compassion", "lovingkindness", "steadfast love")):
        themes.append("god_merciful")
    if any(w in combined for w in ("wisdom", "wise", "all-knowing", "omniscient", "knows all")):
        themes.append("god_wise")
    if any(w in combined for w in ("creator", "creation", "made all", "created", "in the beginning")):
        themes.append("god_creator")
    if any(w in combined for w in ("father", "son", "spirit", "trinity", "three persons")):
        themes.append("trinity")
    if any(w in combined for w in ("incarnat", "became man", "born of", "word made flesh", "virgin", "bethlehem")):
        themes.append("incarnation")
    if any(w in combined for w in ("cross", "passion", "crucif", "death", "suffer", "redeem", "sacrifice")):
        themes.append("redemptive_suffering")
    if any(w in combined for w in ("resurrect", "risen", "rose from", "alive", "conquered death")):
        themes.append("resurrection")

    # Human experience
    if any(w in combined for w in ("patient", "patience", "long-suffer", "wait", "endure", "persever")):
        themes.append("patience")
    if any(w in combined for w in ("weak", "weakness", "strength", "power made perfect", "grace sufficient")):
        themes.append("strength_in_weakness")
    if any(w in combined for w in ("humble", "humility", "lowly", "meek", "servant", "last shall be")):
        themes.append("humility")
    if any(w in combined for w in ("trust", "faith", "believe", "hope", "confidence", "rely")):
        themes.append("trust")
    if any(w in combined for w in ("forgiv", "pardon", "mercy", "sin", "repent", "contrite")):
        themes.append("forgiveness")
    if any(w in combined for w in ("fear", "afraid", "anxious", "worry", "peace", "calm")):
        themes.append("peace_over_fear")
    if any(w in combined for w in ("mourn", "grief", "sorrow", "comfort", "console", "afflict")):
        themes.append("grief_comfort")
    if any(w in combined for w in ("love", "charity", "neighbor", "commandment", "greatest")):
        themes.append("love")
    if any(w in combined for w in ("prayer", "ask", "seek", "knock", "petition", "intercede")):
        themes.append("prayer_confidence")
    if any(w in combined for w in ("will of god", "thy will", "your will", "plan", "purpose", "trust his")):
        themes.append("gods_will")

    return themes


# ── Prayer generation ─────────────────────────────────────────────────────────
# The prayer is assembled from natural-language paragraphs that express
# theological truths in first-person prayer voice. The retrieved passages
# inform *which* truths get expressed — but the prayer reads as genuine
# conversation with God, not a citation list.

def _compose_prayer(topic: str, intention: str, sources: _SourceMaterial) -> str:
    themes = _extract_themes(topic, sources)
    clean = _clean_intention(intention)

    paragraphs: list[str] = []

    # Opening address — sets the tone
    paragraphs.append(_opening_address(topic))

    # Personal acknowledgement — the user names their own struggle honestly
    paragraphs.append(_honest_acknowledgement(topic, clean))

    # Theological heart — 1–3 paragraphs drawn from what the tradition says
    # about this situation, expressed as prayer not citation
    theological_paragraphs = _theological_body(topic, themes, clean)
    paragraphs.extend(theological_paragraphs)

    # Personal surrender — brings it back to trust and submission
    paragraphs.append(_surrender(topic, themes))

    paragraphs.append("Amen.")

    return "\n\n".join(paragraphs)


def _opening_address(topic: str) -> str:
    addresses = {
        "patience":   "Lord Jesus,",
        "healing":    "Lord Jesus, Divine Physician,",
        "grief":      "Lord God,",
        "anxiety":    "Lord Jesus,",
        "guidance":   "Lord God,",
        "gratitude":  "Lord God,",
        "forgiveness":"Lord Jesus,",
        "anger":      "Lord Jesus,",
        "humility":   "Lord God,",
        "trust":      "Lord Jesus,",
        "family":     "Lord God,",
        "vocation":   "Lord,",
        "protection": "Lord God,",
        "loneliness": "Lord Jesus,",
        "strength":   "Lord God,",
        "peace":      "Lord Jesus,",
        "morning":    "Lord God,",
        "evening":    "Lord God,",
        "eucharist":  "Lord Jesus,",
        "confession": "Lord Jesus,",
    }
    return addresses.get(topic, "Lord God,")


def _honest_acknowledgement(topic: str, clean_intention: str) -> str:
    """The prayer opens by honestly naming the struggle. No spiritual pretense."""
    acks = {
        "patience": (
            f"I come to You struggling with {clean_intention}. "
            "I find it hard to wait — to wait for answers, to wait for things to change, "
            "to wait for You to act. I reach for quick fixes when You are asking me to trust. "
            "I want to be in control when You are asking me to let go."
        ),
        "healing": (
            f"I bring before You {clean_intention}. "
            "I feel the weight of this — the fear, the uncertainty, the helplessness "
            "that comes when the body fails and medicine can only do so much. "
            "I do not always know how to pray in moments like this."
        ),
        "grief": (
            f"I come to You carrying {clean_intention}. "
            "The grief is real and I am not going to pretend otherwise. "
            "There are moments when I do not know how to keep going, "
            "and other moments when I feel guilty for how much it hurts."
        ),
        "anxiety": (
            f"I come to You anxious about {clean_intention}. "
            "My mind races and I cannot seem to quiet it. "
            "I know I should not worry — and yet I do. "
            "The fear feels bigger than my faith right now, and I am not sure what to do with that."
        ),
        "guidance": (
            f"I am at a crossroads, Lord, and I need Your help with {clean_intention}. "
            "I have prayed and thought and asked people I trust, "
            "and I still do not feel certain which way to go. "
            "I am afraid of making the wrong choice."
        ),
        "gratitude": (
            f"My heart is full today because of {clean_intention}. "
            "I do not want to let this moment pass without stopping to say thank You. "
            "It is too easy to move on to the next thing without sitting in the gift."
        ),
        "forgiveness": (
            f"I come to You burdened by {clean_intention}. "
            "I know what I have done — or left undone — and the weight of it is real. "
            "I have tried to move past it on my own and I cannot. "
            "I need more than willpower. I need You."
        ),
        "anger": (
            f"I come to You struggling with anger over {clean_intention}. "
            "The anger feels justified — and maybe some of it is — "
            "but I can feel it doing damage, to me and to others. "
            "I do not want to be controlled by it. I want to be free."
        ),
        "humility": (
            f"I come to You with the uncomfortable truth about {clean_intention}. "
            "There is something in me that wants to be seen, to be right, to be first. "
            "I know that is not who You are calling me to be, "
            "but I struggle to let go of it."
        ),
        "trust": (
            f"Lord, I am struggling to trust You about {clean_intention}. "
            "I believe in You — and yet when things are uncertain, "
            "I find myself trying to manage and control rather than rest in You. "
            "My faith and my fear are at war right now."
        ),
        "family": (
            f"I lift up to You {clean_intention}. "
            "I love them so deeply that the love itself feels like vulnerability — "
            "because I cannot protect them from everything, "
            "and I cannot fix everything that is broken."
        ),
        "strength": (
            f"Lord, I am struggling. {clean_intention.capitalize() if clean_intention else 'This burden'} is heavier than I expected. "
            "I have been trying to push through on my own strength "
            "and I am running out."
        ),
        "loneliness": (
            f"Lord, I feel alone — {clean_intention}. "
            "It is not just being by myself. It is the deeper ache "
            "of feeling unseen, unknown, unimportant to anyone. "
            "I know I should not feel this way — but I do."
        ),
        "peace": (
            f"Lord, I cannot seem to find peace about {clean_intention}. "
            "Something keeps pulling at me, unsettling me, keeping me from rest. "
            "I have tried to let it go and I keep picking it back up."
        ),
    }
    default = (
        f"I come to You today with {clean_intention}. "
        "You know my heart better than I do. "
        "You know what I need even before I ask, "
        "and You know the parts of this I have not yet been able to name."
    )
    return acks.get(topic, default)


def _theological_body(topic: str, themes: list[str], clean_intention: str) -> list[str]:
    """The theological heart of the prayer.

    Selects 2–3 paragraphs that express what the tradition believes
    about this situation — drawn from the detected themes — but written
    as natural prayer language, not as doctrinal statements or citations.
    """
    paragraphs: list[str] = []

    # ── What God has shown / who He is in relation to this need ──
    if "patience" in topics_for(topic) and ("god_eternal" in themes or "patience" in themes):
        paragraphs.append(
            "You have shown me what patience looks like. "
            "You waited — for centuries — as Your people wandered, as they turned to other gods, "
            "as they forgot You and came back and forgot You again. "
            "And still You did not abandon them. Still You sent prophets. "
            "Still You kept the promise alive. And when the time was right — not our time, Your time — "
            "You sent Your own Son. That is not the patience of someone running out of it. "
            "That is the patience of someone who knows the end of the story."
        )
    elif "patience" in topics_for(topic):
        paragraphs.append(
            "You know what it is to wait. You who are outside of time chose to enter it, "
            "to grow slowly from infant to child to man, to spend thirty years in obscurity "
            "before three years of ministry. You did not rush. "
            "You trusted the Father's timing even when the crowds wanted a king right now, "
            "even when Your disciples wanted action. "
            "You have shown me that patience is not passivity — "
            "it is deep trust that the Father's plan is better than my impatience."
        )

    if "incarnation" in themes and topic in ("patience", "trust", "guidance", "strength"):
        paragraphs.append(
            "You became one of us. You entered into the waiting, the uncertainty, the not-yet. "
            "You know what it feels like to live in a body that gets tired, "
            "to love people who do not understand, to pray in a garden and feel the silence. "
            "You did not ask for an easier road — You asked for the Father's will. "
            "That is the prayer I want to learn to pray."
        )

    if "redemptive_suffering" in themes and topic in ("strength", "grief", "healing", "patience"):
        paragraphs.append(
            "You did not eliminate suffering — You entered it. "
            "You took the worst that could happen to a person "
            "and walked through it with open arms, trusting that the Father could bring life from it. "
            "I do not fully understand that. But I am beginning to believe "
            "that nothing I go through is wasted in Your hands."
        )

    if "god_merciful" in themes and topic in ("forgiveness", "grief", "anxiety", "anger"):
        paragraphs.append(
            "I have seen Your mercy — in how You treated the woman caught in sin, "
            "in how You ran to meet the prodigal son before he finished his speech, "
            "in how You looked at Peter after the denial and did not say a word of condemnation. "
            "That is the God I am bringing this to. "
            "Not a judge waiting to catch me out, but a Father running toward me."
        )

    if "trust" in themes or "gods_will" in themes:
        paragraphs.append(
            "I know that You are not absent from this. "
            "I know that You have not forgotten me or the people I love. "
            "I know that Your plans are not derailed by the things that derail mine. "
            "Help me to live from that knowledge rather than from my fear."
        )

    if "strength_in_weakness" in themes and topic in ("strength", "anxiety", "healing", "trust"):
        paragraphs.append(
            "You have told me that Your grace is enough — "
            "that Your strength is made perfect in weakness. "
            "I have not always believed that. I have tried to be strong enough on my own. "
            "But I am learning that my weakness is not a problem to be solved. "
            "It is the very place where You have room to work."
        )

    if "humility" in themes and topic in ("humility", "patience", "anger", "guidance"):
        paragraphs.append(
            "You chose the lowest place. The manger, not the palace. "
            "The servant's towel, not the throne. "
            "The cross, when You could have called ten thousand angels. "
            "I want to learn that way of living — "
            "not grasping, not pushing to the front, but trusting "
            "that what is given in love is always enough."
        )

    if "love" in themes:
        paragraphs.append(
            "Everything comes back to love. "
            "Not the feeling of love, but the choice — "
            "the daily decision to put another before myself, "
            "to see You in the face of the person in front of me. "
            "I have not always done that well. "
            "Help me to love the way You love."
        )

    if "prayer_confidence" in themes:
        paragraphs.append(
            "You told us to ask, to seek, to knock — "
            "and You promised that the door would be opened. "
            "So I am asking. Not because I deserve an answer, "
            "but because You invited me to come."
        )

    # Ensure at least one theological paragraph
    if not paragraphs:
        paragraphs.append(_default_theological(topic))

    return paragraphs[:3]  # keep the prayer at a human length


def topics_for(topic: str) -> list[str]:
    """Return a list containing the topic, so we can use `in` checks uniformly."""
    return [topic]


def _default_theological(topic: str) -> str:
    defaults = {
        "healing": (
            "You are the same God who healed the blind, who raised Lazarus, "
            "who made the leper clean with a touch. "
            "I do not know what Your will is in this particular situation. "
            "But I know that You are not indifferent to suffering. "
            "You wept. You healed. You came to make all things new."
        ),
        "grief": (
            "You wept at the tomb of Your friend. "
            "You did not stand at a distance and tell Martha and Mary to feel better. "
            "You stood with them in their grief and You wept. "
            "I want to believe You are here like that now — "
            "not fixing it, not explaining it, just close."
        ),
        "guidance": (
            "You are the Good Shepherd. Not a distant manager — a shepherd "
            "who knows his sheep by name and leads them, one by one, on the right path. "
            "I believe that. Help me to be still enough to hear Your voice."
        ),
        "anxiety": (
            "You told Your disciples not to worry — about food, about clothes, about tomorrow. "
            "Not because those things do not matter, but because You know what we need "
            "and You have not stopped providing. "
            "Help me to live in that truth instead of circling the same fears."
        ),
        "forgiveness": (
            "There is nowhere I can go where Your mercy does not reach. "
            "Not in the depth of what I have done, not in how long I have carried it. "
            "Your mercy is not a reward for good behaviour. "
            "It is a gift — and You have already paid the price for it."
        ),
        "strength": (
            "You have never asked me to be strong enough on my own. "
            "You have only asked me to come to You when I am weak. "
            "I am weak. I am here."
        ),
        "trust": (
            "I have seen — in the lives of the saints, in the Scriptures, in my own story — "
            "that You can be trusted. Not because everything always works out easily, "
            "but because You are faithful even when the road is hard."
        ),
    }
    return defaults.get(
        topic,
        "You are good. You are near. You have not forgotten me. "
        "I do not always feel that — but I am choosing to believe it."
    )


def _surrender(topic: str, themes: list[str]) -> str:
    """The closing movement: bringing the situation back to trust."""
    surrenders = {
        "patience": (
            "Teach me Your patience. Not the gritted-teeth kind — "
            "the kind that trusts that Your timing is always right, "
            "that Your silence is not absence, "
            "and that what You are building in me through the waiting "
            "is worth more than whatever I wanted to rush toward.\n\n"
            "I give this to You. Take it. Do what only You can do with it."
        ),
        "healing": (
            "I ask for healing — full healing, if it is Your will. "
            "But most of all I ask for Your presence in this. "
            "Let the one who is sick feel that You are near. "
            "Let Your peace that passes understanding settle over them. "
            "And in all things — let Your will be done, not ours."
        ),
        "grief": (
            "I do not ask You to take the grief away — "
            "I think grief is the shape love makes when it loses something. "
            "But I ask You to sit with me in it. "
            "And to remind me, when I am ready, that You are the resurrection and the life."
        ),
        "anxiety": (
            "I give You these worries. All of them. "
            "I know I may take them back by tomorrow morning — "
            "but right now, in this moment, I am letting go. "
            "You are holding what I cannot hold."
        ),
        "guidance": (
            "Show me the way. Open the door that is meant to be opened. "
            "Close the ones that are not for me. "
            "And give me the courage to walk through when You do."
        ),
        "forgiveness": (
            "I receive Your forgiveness. Not because I feel worthy of it, "
            "but because You have offered it freely. "
            "Help me to forgive myself the way You have forgiven me. "
            "And help me, with Your grace, to begin again."
        ),
        "anger": (
            "Take this anger. I do not want to carry it anymore. "
            "If there is something righteous in it, show me how to act on it rightly. "
            "If there is something I need to let go of, give me the grace to release it. "
            "Free me from it."
        ),
        "humility": (
            "Make me small in the best sense — "
            "small enough to see the person in front of me, "
            "small enough to receive correction, "
            "small enough to be surprised by grace. "
            "Let Your life grow where my ego used to be."
        ),
        "trust": (
            "I choose to trust You — not because I understand everything, "
            "but because I have seen enough to know You are worth trusting. "
            "Hold me to that when my fear tries to take back control."
        ),
        "family": (
            "I release them into Your hands. "
            "I cannot love them perfectly — but You can. "
            "Be the Father, the protector, the healer, the guide "
            "that I cannot be on my own."
        ),
        "strength": (
            "I stop trying to be enough on my own. "
            "I bring my exhaustion to You. "
            "Be my strength. "
            "It is enough that You are with me."
        ),
        "peace": (
            "I lay this down at Your feet and I am asking for the grace to leave it there. "
            "Settle my heart. Be my peace. "
            "The kind that does not depend on the circumstances changing."
        ),
        "loneliness": (
            "Fill this loneliness with Your presence. "
            "And if it is Your will — lead me to the people "
            "and the community where I can be known and loved as You made me to be."
        ),
        "morning": (
            "This day is Yours. All of it. "
            "The meetings and the meals and the small moments no one will see. "
            "May I live it in a way that honours You."
        ),
        "evening": (
            "I release this day back to You — the good parts and the parts I wish I could redo. "
            "Your mercies are new every morning. "
            "Let me rest in that."
        ),
        "eucharist": (
            "Come into me. Not just into my body, but into my habits, "
            "my words, my way of seeing other people. "
            "Let this Eucharist do in me what I cannot do for myself."
        ),
        "confession": (
            "Give me the honesty to name what I have done. "
            "The humility to receive what You have already decided to give. "
            "And the faith to believe that I am not the sum of my worst moments — "
            "I am who You say I am."
        ),
    }
    default = (
        "I give this to You. "
        "I trust that You are at work even when I cannot see it. "
        "May Your will be done — not mine."
    )
    return surrenders.get(topic, default)


# ── Intro and closing wrappers ────────────────────────────────────────────────

def _compose_intro(topic: str) -> str:
    intros = {
        "patience":   "Here is a prayer for patience:",
        "healing":    "Here is a prayer for healing:",
        "grief":      "Here is a prayer for comfort in grief:",
        "anxiety":    "Here is a prayer for peace in anxious times:",
        "guidance":   "Here is a prayer for guidance and discernment:",
        "gratitude":  "Here is a prayer of thanksgiving:",
        "forgiveness":"Here is a prayer for forgiveness and mercy:",
        "anger":      "Here is a prayer to bring your anger to God:",
        "humility":   "Here is a prayer for humility:",
        "trust":      "Here is a prayer for trust:",
        "family":     "Here is a prayer for your family:",
        "vocation":   "Here is a prayer for your work and calling:",
        "protection": "Here is a prayer for protection:",
        "loneliness": "Here is a prayer for times of loneliness:",
        "strength":   "Here is a prayer for strength in difficulty:",
        "peace":      "Here is a prayer for peace of heart:",
        "morning":    "Here is a morning prayer to start your day:",
        "evening":    "Here is an evening prayer to close your day:",
        "eucharist":  "Here is a prayer for before or after receiving Communion:",
        "confession": "Here is a prayer to prepare your heart for Confession:",
    }
    return intros.get(
        topic,
        "Here is a prayer you can make your own:"
    )


def _compose_closing(topic: str, sources: _SourceMaterial) -> str:
    """A brief note after the prayer — practical guidance, not a citation list."""
    practical = {
        "patience": (
            "If patience is something you want to grow in over time, "
            "the Ignatian practice of the daily Examen — reviewing your day with God each evening — "
            "is a quiet way to notice where you are growing and where you still need grace."
        ),
        "healing": (
            "If the person you are praying for is seriously ill, "
            "the Church's Sacrament of the Anointing of the Sick can bring real peace — "
            "not just for the body, but for the soul. A priest can administer it at home or in hospital."
        ),
        "grief": (
            "Praying for the dead is a deeply Catholic instinct. "
            "The Church believes our prayers truly help those who have died, "
            "and that death does not sever the bonds of love. "
            "You are still connected to the ones you have lost."
        ),
        "forgiveness": (
            "If you are carrying something heavy, the Sacrament of Reconciliation "
            "is where forgiveness becomes tangible — not just a feeling, but a real encounter. "
            "A priest will walk you through it gently."
        ),
        "guidance": (
            "If you are facing a major decision, a spiritual director "
            "can walk alongside you through the discernment. "
            "St. Ignatius of Loyola's method of discernment — watching for consolation and desolation — "
            "is one of the richest tools the Church offers for this."
        ),
    }
    base = practical.get(
        topic,
        "These words are a starting point. God hears the prayer of the heart — "
        "talk to Him in your own voice, too. There is no wrong way to begin."
    )
    return base


# ── Utilities ─────────────────────────────────────────────────────────────────

def _clean_intention(intention: str) -> str:
    i = intention.strip().rstrip("?.,!")
    for prefix in ("for ", "about ", "with ", "a ", "my ", "the "):
        if i.lower().startswith(prefix):
            i = i[len(prefix):]
            break
    if i and i[0].isalpha():
        i = i[0].lower() + i[1:]
    return i if i else "this intention"


# ── The specialist ─────────────────────────────────────────────────────────────

class PrayerComposerSLM:
    """Composes personalised Catholic prayers grounded in retrieved source material.

    The retrieved Scripture, Catechism, and Church Fathers passages are used
    to identify which theological themes are most relevant to the user's
    specific situation. Those themes — not the passages themselves — drive
    which prayer paragraphs are assembled. The result reads as genuine
    prayer language, not a citation list.
    """

    name = "prayer_composer"

    async def draft(
        self,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
    ) -> SpecialistDraft:
        if not is_prayer_composition_request(request.question):
            return SpecialistDraft(
                specialist=self.name,
                content="Prayer composition not requested.",
                status="no_context",
            )

        topic = _detect_prayer_topic(request.question)
        raw_intention = _detect_intention(request.question)
        sources = _SourceMaterial(passages)

        prayer = _compose_prayer(topic, raw_intention, sources)
        intro = _compose_intro(topic)
        closing = _compose_closing(topic, sources)

        content = f"{intro}\n\n{prayer}\n\n{closing}"
        citations = _build_citations(sources)

        return SpecialistDraft(
            specialist=self.name,
            content=content,
            citations=citations,
        )


def _build_citations(sources: _SourceMaterial) -> tuple[Citation, ...]:
    used: list[SourcePassage] = (
        sources.scripture[:2]
        + sources.catechism[:1]
        + sources.fathers[:1]
    )
    return tuple(
        Citation(
            source_title=p.source_title,
            section_ref=p.section_ref,
            quote=p.content[:200],
            url=p.url,
        )
        for p in used
    )
