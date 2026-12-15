"""Reading the pages of new vacancies before the filter decides."""

import asyncio

from jobradar.http import Blocked, FetchError
from jobradar.models import RawJob
from jobradar.pipeline import Pipeline
from jobradar.sources.base import Source

TEXTS = {
    "1": "As a senior AI engineer you will own the platform.",
    "2": "Learn from senior engineers. No experience needed.",
    "3": "We build agents with LangChain, RAG and OpenAI.",
}


class Board(Source):
    name = "board"
    title = "Board"
    reads_descriptions = True

    def __init__(self, options=None, error=None):
        super().__init__(options)
        self.opened, self.error = [], error

    async def fetch(self, ctx):
        titles = {"1": "AI Engineer", "2": "ML Engineer", "3": "Python Developer", "4": "Senior AI Engineer"}
        return [RawJob(source="board", source_id=i, url=i, title=title, company=f"Firma {i}", location="Praha")
                for i, title in titles.items()]

    async def fetch_description(self, ctx, url):
        self.opened.append(url)
        if self.error:
            raise self.error
        return TEXTS[url]


def run(db, board):
    result = asyncio.run(Pipeline(db, None, [board], {}).run_source(board))
    return result, sorted(db.get_job(i).title for i in db.pending())


def test_the_text_decides_level_and_stack(db):
    board = Board()
    _, passed = run(db, board)
    assert board.opened == ["1", "2", "3"]  # the title already rules out the fourth
    assert passed == ["ML Engineer", "Python Developer"]
    run(db, board)
    assert board.opened == ["1", "2", "3"]  # stored ones are not opened again


def test_pages_over_the_limit_wait_for_the_next_run(db):
    board = Board({"max_details": 1})
    result, _ = run(db, board)
    assert board.opened == ["1"] and result.new == 2  # the opened one and the fourth
    run(db, board)
    assert board.opened == ["1", "2"]


def test_blocked_or_missing_pages_do_not_lose_vacancies(db):
    blocked = Board(error=Blocked("403"))
    _, passed = run(db, blocked)
    assert blocked.opened == ["1"] and passed == ["AI Engineer", "ML Engineer"]


def test_a_missing_page_does_not_stop_the_others(db):
    board = Board(error=FetchError("404"))
    _, passed = run(db, board)
    assert board.opened == ["1", "2", "3"] and passed == ["AI Engineer", "ML Engineer"]
