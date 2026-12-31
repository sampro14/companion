from typing import Any

from httpx import AsyncClient

from companion.actions.payloads import ProposeRemember
from companion.assistant.proposer import Context, Understanding

from .conftest import Clock, NewClient, propose, say

FACT = "Yaad rakhna, Ravi ka budget 5 lakh hai"
QUESTION = "Ravi ka budget kitna tha?"


async def memory(client: AsyncClient) -> list[dict[str, Any]]:
    body: list[dict[str, Any]] = (await client.get("/v1/memory")).json()
    return body


async def save(client: AsyncClient, text: str) -> str:
    action_id = await propose(client, text)
    assert (await client.post(f"/v1/actions/{action_id}/approve")).json()["status"] == "executed"
    return action_id


class Corrects:
    """Proposes a new version of the only saved fact."""

    name = "corrects"

    def __init__(self, text: str) -> None:
        self.text = text

    async def understand(self, text: str, context: Context) -> Understanding:
        [fact] = context.facts
        return Understanding(
            reply="", proposals=(ProposeRemember(text=self.text, replaces=fact.id),)
        )


async def test_a_fact_is_remembered_only_after_approval(client: AsyncClient, clock: Clock) -> None:
    action_id = await propose(client, FACT)
    assert await memory(client) == []
    assert "budget" not in (await say(client, QUESTION))["reply"]

    await client.post(f"/v1/actions/{action_id}/approve")
    [fact] = await memory(client)
    assert (fact["text"], fact["said"]) == ("Ravi ka budget 5 lakh hai", FACT)

    clock.advance(days=1)
    answer = await say(client, QUESTION)
    assert answer["reply"] == "Ravi ka budget 5 lakh hai. You told me yesterday."
    assert answer["steps"][0]["text"] == "From your memory: “Ravi ka budget 5 lakh hai”"
    assert answer["actions"] == []


async def test_undo_forgets(client: AsyncClient) -> None:
    action_id = await save(client, FACT)
    await client.post(f"/v1/actions/{action_id}/undo")
    assert await memory(client) == []


async def test_a_correction_replaces_the_old_fact_and_can_be_undone(
    app: Any, client: AsyncClient
) -> None:
    first = await save(client, FACT)
    app.state.proposer = Corrects("Ravi ka budget 6 lakh hai")
    message = await say(client, "ab 6 lakh hai")
    [action] = message["actions"]
    assert action["payload"]["replaces_text"] == "Ravi ka budget 5 lakh hai"

    await client.post(f"/v1/actions/{action['id']}/approve")
    assert [f["text"] for f in await memory(client)] == ["Ravi ka budget 6 lakh hai"]
    # The older fact is no longer current, so undoing it on its own makes no sense.
    assert (await client.post(f"/v1/actions/{first}/undo")).status_code == 409

    await client.post(f"/v1/actions/{action['id']}/undo")
    assert [f["text"] for f in await memory(client)] == ["Ravi ka budget 5 lakh hai"]


async def test_a_correction_fails_if_the_fact_changed_after_it_was_shown(
    app: Any, client: AsyncClient
) -> None:
    await save(client, FACT)
    app.state.proposer = Corrects("Ravi ka budget 6 lakh hai")
    [action] = (await say(client, "ab 6 lakh hai"))["actions"]
    [fact] = await memory(client)
    await client.patch(f"/v1/memory/{fact['id']}", json={"text": "Ravi ka budget 7 lakh hai"})

    result = (await client.post(f"/v1/actions/{action['id']}/approve")).json()
    assert result["status"] == "failed"
    [fact] = await memory(client)
    assert fact["text"] == "Ravi ka budget 7 lakh hai"
    assert fact["edited_at"] is not None


async def test_deleting_a_corrected_fact_does_not_bring_back_the_old_one(
    app: Any, client: AsyncClient
) -> None:
    await save(client, FACT)
    app.state.proposer = Corrects("Ravi ka budget 6 lakh hai")
    [action] = (await say(client, "ab 6 lakh hai"))["actions"]
    await client.post(f"/v1/actions/{action['id']}/approve")
    [fact] = await memory(client)

    assert (await client.delete(f"/v1/memory/{fact['id']}")).status_code == 204
    assert await memory(client) == []
    assert (await client.post(f"/v1/actions/{action['id']}/undo")).status_code == 409
    assert await memory(client) == []


async def test_memory_is_private(new_client: NewClient) -> None:
    mine, other = await new_client(), await new_client()
    await save(mine, FACT)
    [fact] = await memory(mine)
    assert await memory(other) == []
    assert "budget" not in (await say(other, QUESTION))["reply"]
    url = f"/v1/memory/{fact['id']}"
    assert (await other.delete(url)).status_code == 404
    assert (await other.patch(url, json={"text": "changed"})).status_code == 404
    assert [f["text"] for f in await memory(mine)] == ["Ravi ka budget 5 lakh hai"]


async def test_the_same_fact_is_not_saved_twice(client: AsyncClient) -> None:
    await save(client, FACT)
    again = await say(client, FACT)
    assert (again["reply"], again["actions"]) == ("I already remember that.", [])
