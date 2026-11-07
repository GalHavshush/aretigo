from app.config import get_settings


async def test_legal_says_where_the_documents_are_and_their_version(client):
    response = await client.get("/legal")  # no login: shown before anyone has an account

    settings = get_settings()
    assert response.status_code == 200
    assert response.json() == {
        "version": settings.legal_version,
        "terms_url": settings.terms_url,
        "privacy_url": settings.privacy_url,
    }
