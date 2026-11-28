import requests

class HttpClient:

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "DiariosOficiaisCollector/1.0"})

    def get(self, url: str, **kwargs) -> requests.Response:
        response = self.session.get(url, timeout = self.timeout,**kwargs)
        response.raise_for_status()
        return response

    def post(self, url: str, **kwargs) -> requests.Response:
        response = self.session.post(url, timeout = self.timeout, **kwargs)
        response.raise_for_status()
        return response

    def close(self) -> None:
        self.session.close()
