"""Classification (FR-02, acceptance criterion A3): every ticket gets an intent and an urgency, each with a
confidence in [0, 1] and alternatives, the same way every time, without looking at the labels."""
from dataclasses import replace

import pytest

from src import config
from src.classify import UNCLEAR, URGENCY_LEVELS, TicketClassifier, default_classifier, urgency_cues
from src.ingest import CHANNELS, Ticket, load_tickets, normalise


@pytest.fixture(scope="module")
def classifier():
    return default_classifier()


@pytest.fixture(scope="module")
def validation():
    return load_tickets(config.DATA_DIR / "validation_tickets.json")


def test_every_ticket_gets_intent_and_urgency_with_confidence(classifier, validation):
    for ticket in [next(t for t in validation if t.channel == ch) for ch in CHANNELS]:
        result = classifier.classify(ticket)
        assert 0.0 <= result.intent.confidence <= 1.0 and 0.0 <= result.urgency.confidence <= 1.0
        assert result.urgency.label in URGENCY_LEVELS
        assert len(result.intent.alternatives) == 3
        confidences = [result.intent.confidence] + [c for _, c in result.intent.alternatives]
        assert confidences == sorted(confidences, reverse=True)
        assert result.model_version.startswith("tfidf-svm-")


def test_validation_intents_are_mostly_right(classifier, validation):
    results = classifier.classify_many(validation)
    right = sum(r.intent.label == t.gold["labels"]["intent"] for r, t in zip(results, validation))
    assert right / len(validation) >= 0.9


def test_a_ticket_with_no_text_is_unclear_with_zero_confidence(classifier):
    result = classifier.classify(normalise({"ticket_id": "E1", "channel": "chat", "body": ""}))
    assert result.intent.label == UNCLEAR and result.intent.confidence == 0.0


def test_results_do_not_depend_on_the_labels(classifier, validation):
    ticket = validation[0]
    assert classifier.classify(ticket) == classifier.classify(replace(ticket, gold=None))


def test_same_ticket_same_result_and_training_is_repeatable(validation):
    dev = load_tickets(config.DATA_DIR / "development_tickets.json")
    first, second = TicketClassifier.train(dev), TicketClassifier.train(dev)
    assert first.version == second.version
    assert first.classify_many(validation[:20]) == second.classify_many(validation[:20])


def test_urgency_cues_are_found():
    assert urgency_cues("URGENT: production is down for all our users") == ("urgent", "outage", "production",
                                                                            "everyone")
    assert urgency_cues("How do I export last month's invoices?") == ()


def test_training_needs_labels_from_two_intents():
    unlabelled = [normalise({"ticket_id": "U1", "body": "hello"})]
    with pytest.raises(ValueError, match="two intents"):
        TicketClassifier.train(unlabelled)


def test_training_works_on_a_tiny_set():
    def labelled(i, text, intent):
        return normalise({"ticket_id": f"S{i}", "channel": "email", "body": text,
                          "labels": {"intent": intent, "urgency": "low"}})
    tiny = [labelled(1, "invoice is too high", "billing_query"), labelled(2, "card was charged twice", "billing_query"),
            labelled(3, "deploy failed health check", "deployment_failure")]
    model = TicketClassifier.train(tiny)
    assert model.classify(normalise({"ticket_id": "Q", "body": "my invoice looks too high"})).intent.label == \
        "billing_query"
    assert isinstance(tiny[0], Ticket)
