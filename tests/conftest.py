import itertools

import pytest

from jobradar.storage import Database

OWNER = 111


class FakeTelegram:
    """Records what the bot sends instead of calling the Bot API."""

    def __init__(self):
        self.sent: list[dict] = []
        self.callbacks: list[tuple[str, str]] = []
        self.markups: list[tuple[int, dict]] = []
        self.deleted: list[int] = []
        self.edits: list[dict] = []
        self.can_delete = True
        self._ids = itertools.count(1000)

    async def send_message(self, chat_id, text, *, silent=False, reply_markup=None, reply_to=None):
        msg = {"chat_id": chat_id, "text": text, "silent": silent, "reply_markup": reply_markup,
               "reply_to": reply_to, "message_id": next(self._ids)}
        self.sent.append(msg)
        return msg

    async def answer_callback(self, callback_id, text=""):
        self.callbacks.append((callback_id, text))

    async def edit_reply_markup(self, chat_id, message_id, reply_markup):
        self.markups.append((message_id, reply_markup))

    async def edit_message(self, chat_id, message_id, text, reply_markup=None):
        self.edits.append({"message_id": message_id, "text": text, "reply_markup": reply_markup})

    async def delete_message(self, chat_id, message_id):
        if not self.can_delete:
            return False
        self.deleted.append(message_id)
        return True


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def tg():
    return FakeTelegram()
