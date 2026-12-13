"""Constants for Frieda Drop It (GDPR erasure requests to data brokers, on top of Frieda)."""

from __future__ import annotations

DOMAIN = "friedafetch_dropit"
CORE_DOMAIN = "friedafetch"  # the Frieda connector whose mail account sends the requests
MIN_FRIEDA_VERSION = "3.0.0"  # display names and the account switch of the panels; other mail providers

CONF_ACCOUNT = "account"  # entry_id of the Frieda account

# The person the requests are about (options, so they can be changed later; all redacted in diagnostics)
CONF_FULL_NAME = "full_name"
CONF_ADDRESS = "address"
CONF_FORMER_ADDRESSES = "former_addresses"
CONF_EMAILS = "emails"
CONF_COUNTRY = "country"
PERSON_KEYS = (CONF_FULL_NAME, CONF_ADDRESS, CONF_FORMER_ADDRESSES, CONF_EMAILS)

# Scope
CONF_REGION_EU = "region_eu"
CONF_REGION_US = "region_us"
CONF_CREDIT = "credit_agencies"  # credit agencies get an access request (Art. 15), never an erasure request
CONF_REPEAT_MONTHS = "repeat_months"  # 0 = never repeat on its own

# Sending
CONF_TEST_MODE = "test_mode"  # optional: every letter goes to the user's own address instead of the company
CONF_DAILY_LIMIT = "daily_limit"

DEFAULT_COUNTRY = "de"
COUNTRIES = ["de", "at", "ch", "other"]
DEFAULT_REGION_EU = True
DEFAULT_REGION_US = True
DEFAULT_CREDIT = False
DEFAULT_REPEAT_MONTHS = 6
MAX_REPEAT_MONTHS = 24
DEFAULT_TEST_MODE = False  # off: letters go to the companies; nothing leaves before the user starts a round
DEFAULT_DAILY_LIMIT = 20
MAX_DAILY_LIMIT = 50  # iCloud allows more, but bursts of formal letters look like spam to the receiving servers

# Deadlines (Art. 12(3) GDPR: one month; a reminder gives two more weeks)
ANSWER_MONTHS = 1
REMINDER_DAYS = 14
SEND_HOURS = (7, 21)  # letters leave only between 07:00 and 21:00 local time

STORE_VERSION = 1
SERVICE_START_ROUND = "start_round"
EVENT = f"{DOMAIN}_event"  # fired for automations: reply, acknowledged, overdue, failed, round_done

# Statuses of a request. A broker without a record is "new".
ST_NEW = "new"
ST_QUEUED = "queued"  # waits in the send queue
ST_SENT = "sent"  # waiting for the answer
ST_REMIND = "remind"  # the deadline passed, the reminder waits in the queue
ST_REMINDED = "reminded"  # reminder sent, waiting
ST_OVERDUE = "overdue"  # no answer after the reminder: complaint draft ready
ST_ANSWERED = "answered"  # a reply came in: to review
ST_ACTION = "action"  # the broker wants something (identity check, its own form)
ST_FORM = "form"  # no e-mail address: the request goes through the broker's web form
ST_FAILED = "failed"  # bounced or could not be sent
ST_DONE = "done"  # settled; repeats after repeat_months
ST_EXCLUDED = "excluded"  # the user left this broker out

OPEN = (ST_SENT, ST_REMIND, ST_REMINDED)
TODO = (ST_ANSWERED, ST_OVERDUE, ST_ACTION, ST_FORM, ST_FAILED)
STATUSES = (
    ST_NEW,
    ST_QUEUED,
    ST_SENT,
    ST_REMIND,
    ST_REMINDED,
    ST_OVERDUE,
    ST_ANSWERED,
    ST_ACTION,
    ST_FORM,
    ST_FAILED,
    ST_DONE,
    ST_EXCLUDED,
)
OUTCOMES = ("deleted", "no_data", "refused", "manual")
