from src.utils.http_client import HttpClient

def test_http_client_initialization():
    client = HttpClient()
    assert client.timeout == 30
    assert client.session is not None
    client.close()

def test_http_client_custom_timeout():
    client = HttpClient(timeout=60)
    assert client.timeout == 60
    client.close()
