"""The fixed rules that read a company's reply."""

from __future__ import annotations

import pytest

from custom_components.friedafetch_dropit.classify import read, tickets


@pytest.mark.parametrize(
    ("subject", "body", "headers"),
    [
        ("[Support Request received] Antrag auf Löschung [DI-VTHSJA]", "", ""),
        ("Automatische Antwort: Antrag", "", ""),
        ("Re: Antrag", "", "Auto-Submitted: auto-replied\nX-Mailer: x"),
        ("Your request #48213", "This is an automated message. Our team will get back to you within 30 days.", ""),
        ("Eingangsbestätigung Ihrer Anfrage", "Ihre Anfrage wird bearbeitet.", ""),
        ("Thank you for contacting us", "", ""),
    ],
)
def test_confirmations_of_receipt(subject: str, body: str, headers: str) -> None:
    assert read(subject, body, headers).auto


@pytest.mark.parametrize(
    ("body", "suggest"),
    [
        ("We have deleted all personal data we held about you.", "deleted"),
        ("Ihre Daten wurden gelöscht und Ihre Adresse auf unsere Sperrliste gesetzt.", "deleted"),
        ("We could not locate any records matching your e-mail address.", "no_data"),
        ("Zu Ihrer Person liegen uns keine Daten vor.", "no_data"),
        ("Ihre Daten wurden nicht gelöscht, da keine Daten gespeichert sind. Es liegen keine Einträge vor.", "no_data"),
        ("Please verify your identity by clicking the link below.", "verify"),
        ("Bitte senden Sie uns einen Identitätsnachweis.", "verify"),
        ("Please submit your request through our privacy portal.", "form"),
        ("We are unable to comply with your request.", "refused"),
        ("Thanks, we will look into it.", None),
    ],
)
def test_suggestions(body: str, suggest: str | None) -> None:
    reading = read("Re: Antrag auf Löschung [DI-ABCDEF]", body)
    assert reading.suggest == suggest
    assert not reading.auto


def test_an_automatic_mail_that_already_answers_is_an_answer() -> None:
    reading = read("Request received", "This is an automated message. Your data has been deleted.")
    assert reading.suggest == "deleted" and not reading.auto


def test_ticket_numbers_but_never_our_reference() -> None:
    assert tickets("[Ticket #123456] Re: Antrag [DI-VTHSJA]") == ["123456"]
    assert tickets("Your case number: CS-20391 has been created") == ["CS-20391"]
    assert tickets("Anfrage Nr. 2024-118 eingegangen") == ["2024-118"]
    assert tickets("Re: Antrag auf Löschung") == []


def test_real_abis_confirmation_only_in_the_text() -> None:
    body = (
        "Sehr geehrte Damen und Herren,\n\nIhre Nachricht ist bei uns eingegangen und wird unter der Ticketnummer "
        "ABISPRIVACY-516 geführt.\nBitte beziehen Sie sich bei Rückfragen stets auf diese Nummer."
    )
    reading = read("(ABISPRIVACY-516) Antrag auf Löschung und Widerspruch nach Art. 17 und 21 DSGVO [DI-V6KHWT]", body)
    assert reading.auto and reading.suggest is None
    assert "ABISPRIVACY-516" in reading.tickets


def test_real_33across_points_to_its_opt_out_page() -> None:
    body = (
        "Thank you for contacting 33Across!\nWe believe consumers should be informed about online advertising "
        "technologies ... Please visit our opt-out page located at https://www.33across.com/opt-out to set your "
        "preferences.\nThank you,\n33Across Privacy Officer"
    )
    reading = read(
        "Re: Erasure request and objection under Articles 17 and 21 GDPR [DI-6NMTTT]",
        body,
        "Auto-Submitted: auto-replied",
    )
    assert reading.suggest == "form" and not reading.auto
