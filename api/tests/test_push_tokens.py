from sqlalchemy import select

from app.models import PushToken
from tests.test_account_deletion import delete_me, login, with_password

TOKEN = "ExponentPushToken[abc123_-XYZ]"


def auth(two_tenants, studio, role) -> dict[str, str]:
    return {"Authorization": two_tenants.headers(studio.users[role], studio.id)["Authorization"]}


async def register(client, headers, token=TOKEN, platform="ios"):
    return await client.put(
        "/me/push-tokens", json={"token": token, "platform": platform}, headers=headers
    )


async def remove(client, headers, token=TOKEN):
    return await client.request("DELETE", "/me/push-tokens", json={"token": token}, headers=headers)


async def rows(db_session) -> list[tuple]:
    result = await db_session.execute(select(PushToken.token, PushToken.user_id, PushToken.platform))
    return [tuple(r) for r in result]


async def test_registering_stores_the_token_for_the_caller(client, two_tenants, db_session):
    a = two_tenants.a

    response = await register(client, auth(two_tenants, a, "member"), platform="android")

    assert response.status_code == 204
    assert await rows(db_session) == [(TOKEN, a.users["member"], "android")]


async def test_registering_again_changes_nothing_but_the_time(client, two_tenants, db_session):
    headers = auth(two_tenants, two_tenants.a, "member")
    await register(client, headers)
    first = await db_session.scalar(select(PushToken.last_seen_at))

    again = await register(client, headers)
    await db_session.commit()  # end the open read so the next one sees the update

    assert again.status_code == 204
    assert len(await rows(db_session)) == 1
    assert await db_session.scalar(select(PushToken.last_seen_at)) >= first


async def test_a_token_moves_to_whoever_registers_it_last(client, two_tenants, db_session):
    a = two_tenants.a
    await register(client, auth(two_tenants, a, "member"))

    await register(client, auth(two_tenants, a, "coach"))

    assert await rows(db_session) == [(TOKEN, a.users["coach"], "ios")]  # the member no longer has it


async def test_it_works_without_a_studio(client, two_tenants, db_session):
    # A token belongs to a person, not to a studio: no X-Tenant-Id is needed.
    response = await register(client, auth(two_tenants, two_tenants.a, "owner"))

    assert response.status_code == 204


async def test_anything_but_an_expo_token_is_refused(client, two_tenants, db_session):
    headers = auth(two_tenants, two_tenants.a, "member")

    for bad in ["", "abc", "ExponentPushToken[]", "ExponentPushToken[a b]", "fcm:APA91b"]:
        assert (await register(client, headers, token=bad)).status_code == 422
    assert (await register(client, headers, platform="windows")).status_code == 422
    assert await rows(db_session) == []


async def test_registering_needs_a_login(client, two_tenants, db_session):
    assert (await register(client, {})).status_code == 401


async def test_removing_deletes_the_callers_own_token_and_is_repeatable(
    client, two_tenants, db_session
):
    headers = auth(two_tenants, two_tenants.a, "member")
    await register(client, headers)

    first = await remove(client, headers)
    again = await remove(client, headers)

    assert (first.status_code, again.status_code) == (204, 204)
    assert await rows(db_session) == []


async def test_removing_never_touches_someone_elses_token(client, two_tenants, db_session):
    a = two_tenants.a
    await register(client, auth(two_tenants, a, "member"))

    response = await remove(client, auth(two_tenants, a, "coach"))

    assert response.status_code == 204
    assert await rows(db_session) == [(TOKEN, a.users["member"], "ios")]


async def test_deleting_the_account_erases_its_tokens_and_only_its_own(
    client, two_tenants, db_session
):
    a = two_tenants.a
    await register(client, auth(two_tenants, a, "member"), token="ExponentPushToken[mine]")
    await register(client, auth(two_tenants, a, "coach"), token="ExponentPushToken[theirs]")
    _, email = await with_password(db_session, a, "member")
    access, _ = await login(client, email)

    assert (await delete_me(client, access)).status_code == 204

    assert await rows(db_session) == [("ExponentPushToken[theirs]", a.users["coach"], "ios")]
