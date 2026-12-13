"""The letters and the shipped catalogue."""

from __future__ import annotations

import pytest

from custom_components.friedafetch_dropit.catalog import Catalog
from custom_components.friedafetch_dropit.letters import (
    Person,
    complaint_draft,
    find_refs,
    new_ref,
    reminder_letter,
    request_letter,
)

PERSON = Person.from_options(
    {
        "full_name": "Erika Mustermann",
        "address": " Heidestraße 17 \n\n51147 Köln",
        "former_addresses": "Alte Gasse 1\n10115 Berlin",
        "emails": "erika@example.org, ERIKA@example.org;  zweite@example.org",
    },
    fallback_email="me@icloud.com",
)


def test_person_keeps_order_and_adds_the_account_address() -> None:
    assert PERSON.emails == ("me@icloud.com", "erika@example.org", "ERIKA@example.org", "zweite@example.org")
    assert PERSON.address == "Heidestraße 17\n51147 Köln"
    assert PERSON.complete
    assert not Person.from_options({"full_name": "X"}).complete


def test_refs_are_unique_and_found_again() -> None:
    refs = {new_ref() for _ in range(200)}
    assert len(refs) == 200
    ref = next(iter(refs))
    assert find_refs(f"Re: Antrag [{ref}] – AW") == [ref]
    assert find_refs("DI-0OOOOO DI-abcdef") == []  # no 0/O/1/I, upper case only


def test_german_broker_gets_a_german_erasure_request(catalog: Catalog) -> None:
    letter = request_letter(catalog.brokers["da-acme"], PERSON, "de", "DI-ABCDEF")
    assert letter.to == "datenschutz@acme.example"
    assert letter.language == "de"
    assert letter.subject.endswith("[DI-ABCDEF]")
    assert "Art. 17" in letter.body and "Art. 21" in letter.body and "Sperrliste" in letter.body
    assert "Alte Gasse 1" in letter.body and "zweite@example.org" in letter.body
    assert "Art. 3 Abs. 2" not in letter.body  # an EU company needs no territorial clause
    assert letter.body.startswith("Sehr geehrte Damen und Herren,\n\nhiermit")


def test_international_and_us_brokers_get_english_with_article_3(catalog: Catalog) -> None:
    eu = request_letter(catalog.brokers["da-adtech"], PERSON, "de", "DI-ABCDEF")
    us = request_letter(catalog.brokers["ca-1"], PERSON, "de", "DI-ABCDEF")
    assert eu.language == us.language == "en"
    assert "Article 3(2)" not in eu.body
    assert "Article 3(2)" in us.body and "Article 17(1)" in us.body


def test_credit_agency_gets_access_request_only(catalog: Catalog) -> None:
    letter = request_letter(catalog.brokers["da-credit"], PERSON, "de", "DI-ABCDEF")
    assert "Art. 15" in letter.subject
    assert "Löschung" not in letter.body


def test_reminder_and_complaint(catalog: Catalog) -> None:
    broker = catalog.brokers["da-acme"]
    reminder = reminder_letter(broker, PERSON, "de", "DI-ABCDEF", "2027-01-02T10:00:00+01:00")
    assert "02.01.2027" in reminder.body and "DI-ABCDEF" in reminder.subject
    record = {"sent_at": "2027-01-02T10:00:00+01:00", "reminded_at": "2027-02-03T10:00:00+01:00"}
    complaint = complaint_draft(broker, PERSON, "DI-ABCDEF", record, "de")
    assert complaint.to == ""  # never addressed: the user lodges it
    assert "Art. 77" in complaint.body and "03.02.2027" in complaint.body


def test_shipped_catalogue() -> None:
    catalog = Catalog.load()
    assert len(catalog.brokers) > 500
    assert all(b.email or b.webform for b in catalog.brokers.values())
    # platforms where the user may have an account are never in it
    names = " ".join(b.name.lower() for b in catalog.brokers.values())
    for platform in ("google", "payback", "check24", "facebook", "amazon"):
        assert platform not in names, platform
    scope = catalog.in_scope(country="de", eu=True, us=False, credit=False)
    assert scope and all(b.region == "eu" and not b.credit for b in scope)
    assert any(b.credit for b in catalog.in_scope(country="de", eu=True, us=False, credit=True))


def test_scope_filters(catalog: Catalog) -> None:
    ids = [b.id for b in catalog.in_scope(country="de", eu=True, us=True, credit=False)]
    assert ids == ["da-acme", "da-adtech", "da-formonly", "ca-1"]  # Europe first, then the US
    assert "da-gb-only" in [b.id for b in catalog.in_scope(country="other", eu=True, us=False, credit=False)]
    assert [b.id for b in catalog.in_scope(country="de", eu=False, us=True, credit=True)] == ["ca-1"]


def test_templates_check_and_render(catalog: Catalog) -> None:
    from custom_components.friedafetch_dropit.letters import TemplateError, check_template, render  # noqa: PLC0415

    with pytest.raises(TemplateError) as err:
        check_template("erasure.de", "Betreff", "Hallo {name}")  # the identity block must stay
    assert err.value.code == "missing_placeholder" and err.value.names == ("identity",)
    for body in ("{identity} {__class__}", "{identity} {sent_date}"):  # unknown here; never Python attributes
        with pytest.raises(TemplateError) as err:
            check_template("erasure.de", "Betreff", body)
        assert err.value.code == "unknown_placeholder"
    with pytest.raises(TemplateError):
        check_template("erasure.xx", "a", "{identity}")
    with pytest.raises(TemplateError):
        check_template("erasure.de", " ", "{identity}")
    with pytest.raises(TemplateError):
        check_template("erasure.de", "a" * 301, "{identity}")
    ok = check_template("erasure.de", "  Löschung  bitte ", "Hallo {company},\r\n{identity}\r\n{name.attr} {name}")
    assert ok["subject"] == "Löschung bitte" and "\r" not in ok["body"]
    subject, body = render(
        "erasure.de", {"company": "ACME", "identity": "ID", "name": "Erika", "ref": "DI-ABCDEF"}, {"erasure.de": ok}
    )
    assert subject == "Löschung bitte [DI-ABCDEF]"  # the reference is always added
    assert body == "Hallo ACME,\nID\n{name.attr} Erika"  # only plain names are filled
    own = check_template("reminder.de", "Zeichen {ref}", "Am {sent_date} an {company}")
    subject, _ = render(
        "reminder.de", {"ref": "DI-ABCDEF", "sent_date": "1.1.2027", "company": "X"}, {"reminder.de": own}
    )
    assert subject == "Zeichen DI-ABCDEF"  # no second reference


def test_own_template_is_used_for_letters(catalog: Catalog) -> None:
    own = {"erasure.de": {"subject": "Weg damit", "body": "Liebe {company},\n\n{territorial}\n\n{identity}\n\n{name}"}}
    letter = request_letter(catalog.brokers["da-acme"], PERSON, "de", "DI-ABCDEF", own)
    assert letter.subject == "Weg damit [DI-ABCDEF]"
    assert (
        letter.body.startswith("Liebe ACME Adressen GmbH") and "\n\n\n" not in letter.body
    )  # empty {territorial}: no gap
    assert letter.body.endswith("Erika Mustermann")
    other = request_letter(catalog.brokers["ca-1"], PERSON, "de", "DI-ABCDEF", own)  # English: the standard
    assert other.subject.startswith("Erasure request")
