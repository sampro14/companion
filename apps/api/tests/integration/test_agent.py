from datetime import date

from fastapi import FastAPI
from httpx import AsyncClient

from companion.actions.payloads import AddTask
from companion.assistant.proposer import PROPOSAL_REPLY, Context, Understanding
from companion.core.config import Settings

from .conftest import Clock, planner, say

BOTH = "Ravi ko Friday tak proposal bhejna hai, aur Monday ko Ravi ke saath call rakho"


class Recorder:
    """Remembers the context it was given."""

    name = "recorder"

    def __init__(self) -> None:
        self.context: Context | None = None

    async def understand(self, text: str, context: Context) -> Understanding:
        self.context = context
        return Understanding(reply="Which day?")


async def test_each_proposal_is_approved_on_its_own(client: AsyncClient) -> None:
    before = await planner(client)
    message = await say(client, BOTH)
    task, event = message["actions"]
    assert [task["payload"]["kind"], event["payload"]["kind"]] == ["add_task", "create_event"]
    assert await planner(client) == before

    await client.post(f"/v1/actions/{event['id']}/approve")
    after = await planner(client)
    assert after["tasks"] == []
    assert len(after["events"]) == len(before["events"]) + 1

    [stored] = (await client.get("/v1/messages")).json()
    assert [a["status"] for a in stored["actions"]] == ["pending", "executed"]


async def test_a_clash_is_explained(client: AsyncClient) -> None:
    # The sample calendar has a design review tomorrow from 3 to 4 pm.
    message = await say(client, "Schedule a call with Amit tomorrow at 3 pm")
    [step] = message["steps"]
    assert step["important"] is True
    assert "Design review" in step["text"]
    assert message["actions"][0]["payload"]["starts_at"] == "2026-12-31T14:30:00+05:30"
    assert message["actions"][0]["payload"]["clashes_with"] == []


async def test_an_overlap_that_appears_later_is_shown(client: AsyncClient) -> None:
    await say(client, "Schedule a call with Amit on Monday at 4 pm")
    first = (await client.get("/v1/messages")).json()[0]["actions"][0]
    second = (await say(client, "Schedule a call with Neha on Monday at 4 pm"))["actions"][0]
    # Neither is on the calendar yet, so neither clashes.
    assert second["payload"]["clashes_with"] == []
    await client.post(f"/v1/actions/{first['id']}/approve")
    third = await say(client, "Schedule a call with Priya on Monday at 4 pm")
    assert "Call with Amit" in third["steps"][0]["text"]


async def test_the_proposer_sees_recent_turns_and_open_tasks(
    app: FastAPI, client: AsyncClient, clock: Clock
) -> None:
    message = await say(client, "Ravi ko Friday tak proposal bhejna hai")
    await client.post(f"/v1/actions/{message['actions'][0]['id']}/approve")
    recorder = Recorder()
    app.state.proposer = recorder
    await say(client, "hello")
    assert recorder.context is not None
    [turn] = recorder.context.history
    assert turn.text == "Ravi ko Friday tak proposal bhejna hai"
    assert "now executed" in turn.reply
    assert [t.due_on for t in recorder.context.tasks] == [date(2027, 1, 1)]

    clock.advance(hours=1)
    await say(client, "hello again")
    assert recorder.context.history == ()


async def test_proposals_over_the_limit_are_left_out(
    app: FastAPI, client: AsyncClient, settings: Settings
) -> None:
    class Eager:
        name = "eager"

        async def understand(self, text: str, context: Context) -> Understanding:
            return Understanding("Here.", tuple(AddTask(title=str(i)) for i in range(4)))

    app.state.proposer = Eager()
    settings.max_pending_actions = 2
    message = await say(client, "lots")
    assert len(message["actions"]) == 2
    assert "Too many proposals" in message["reply"]


class HalfUnderstood:
    name = "half"

    async def understand(self, text: str, context: Context) -> Understanding:
        return Understanding(
            reply=f"{PROPOSAL_REPLY} Which day is the call?",
            proposals=(AddTask(title="Send the proposal"),),
        )


async def test_an_open_question_is_returned_apart_from_the_proposals(
    app: FastAPI, client: AsyncClient
) -> None:
    assert (await say(client, BOTH))["follow_up"] == ""
    app.state.proposer = HalfUnderstood()
    assert (await say(client, BOTH))["follow_up"] == "Which day is the call?"
