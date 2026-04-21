import os
import urllib.parse

import httpx

from core.helper.http_client_pooling import get_pooled_http_client
from libs.oauth import JSON_OBJECT_ADAPTER, OAuth, OAuthUserInfo
from libs.oauth import JsonObject

_http_client: httpx.Client = get_pooled_http_client(
    "oauth:generic",
    lambda: httpx.Client(limits=httpx.Limits(max_keepalive_connections=50, max_connections=100)),
)


def _parse_json(response: httpx.Response) -> JsonObject:
    try:
        return JSON_OBJECT_ADAPTER.validate_python(response.json())
    except Exception:
        raise ValueError(f"Invalid JSON response: {response.text[:200]}")


class GenericOAuth2Provider(OAuth):
    """
    通用 OAuth2 Authorization Code Provider。
    适用于任何兼容 RFC 6749 的 OAuth2 服务端（如天玑 SSO）。
    """

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        authorization_url: str,
        token_url: str,
        userinfo_url: str,
        provider_name: str = "SSO",
    ):
        super().__init__(client_id, client_secret, redirect_uri)
        self._authorization_url = authorization_url
        self._token_url = token_url
        self._userinfo_url = userinfo_url
        self._provider_name = provider_name

    def get_authorization_url(self, invite_token: str | None = None) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "state": invite_token or os.urandom(16).hex(),
        }
        return f"{self._authorization_url}?{urllib.parse.urlencode(params)}"

    def get_access_token(self, code: str) -> str:
        data = {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": self.redirect_uri,
        }
        headers = {"Accept": "application/json"}
        response = _http_client.post(self._token_url, data=data, headers=headers)
        response.raise_for_status()

        response_json = _parse_json(response)
        access_token = response_json.get("access_token")

        if not access_token:
            raise ValueError(f"Error in {self._provider_name} OAuth: {response_json}")

        return str(access_token)

    def get_raw_user_info(self, token: str) -> JsonObject:
        headers = {"Authorization": f"Bearer {token}"}
        response = _http_client.get(self._userinfo_url, headers=headers)
        response.raise_for_status()
        return _parse_json(response)

    def _transform_user_info(self, raw_info: JsonObject) -> OAuthUserInfo:
        user_id = str(raw_info.get("sub", ""))
        user_name = str(raw_info.get("name", "") or raw_info.get("username", ""))
        user_email = str(raw_info.get("email", ""))

        if not user_email:
            raise ValueError("您的天玑账号未设置邮箱，请在个人中心修改邮箱信息后再登录。")

        return OAuthUserInfo(id=user_id, name=user_name, email=user_email)
