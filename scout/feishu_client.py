from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
import uuid
from typing import Any

import requests

from .utils import utc_now_ts

log = logging.getLogger(__name__)


class FeishuAPIError(RuntimeError):
    pass


class FeishuClient:
    def __init__(
        self,
        *,
        app_id: str,
        app_secret: str,
        base_url: str = "https://open.feishu.cn",
        tenant_domain: str = "",
        doc_url_template: str = "https://{tenant_domain}/docx/{document_id}",
        webhook_url: str = "",
        webhook_secret: str = "",
        timeout_seconds: int = 20,
    ):
        self.app_id = app_id
        self.app_secret = app_secret
        self.base_url = base_url.rstrip("/")
        self.tenant_domain = tenant_domain
        self.doc_url_template = doc_url_template
        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.tenant_access_token: str | None = None
        self.token_expires_at = 0

    def _openapi_url(self, path: str) -> str:
        return f"{self.base_url}/open-apis/{path.lstrip('/')}"

    def get_tenant_access_token(self) -> str:
        if self.tenant_access_token and time.time() < self.token_expires_at:
            return self.tenant_access_token
        url = self._openapi_url("auth/v3/tenant_access_token/internal")
        resp = self.session.post(
            url,
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=self.timeout_seconds,
        )
        self._raise_on_http(resp, "tenant_access_token")
        payload = resp.json()
        if payload.get("code") != 0:
            raise FeishuAPIError(f"Feishu tenant token error: {payload}")
        token = payload.get("tenant_access_token")
        if not token:
            raise FeishuAPIError(f"Feishu tenant token missing: {payload}")
        expire = int(payload.get("expire", 7200))
        self.tenant_access_token = token
        self.token_expires_at = time.time() + max(60, expire - 300)
        return token

    def _post_openapi(self, path: str, body: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
        token = self.get_tenant_access_token()
        resp = self.session.post(
            self._openapi_url(path),
            params=params or {},
            json=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=self.timeout_seconds,
        )
        self._raise_on_http(resp, path)
        payload = resp.json()
        if payload.get("code") != 0:
            raise FeishuAPIError(f"Feishu API error on {path}: {payload}")
        return payload

    @staticmethod
    def _raise_on_http(resp: requests.Response, label: str) -> None:
        if resp.status_code < 200 or resp.status_code >= 300:
            raise FeishuAPIError(f"Feishu HTTP error on {label}: {resp.status_code} {resp.text[:800]}")

    def create_doc(self, *, title: str, folder_token: str = "") -> tuple[str, str]:
        body: dict[str, Any] = {"title": title}
        if folder_token:
            body["folder_token"] = folder_token
        payload = self._post_openapi("docx/v1/documents", body)
        data = payload.get("data") or {}
        document = data.get("document") or data
        document_id = document.get("document_id") or document.get("token") or data.get("document_id")
        if not document_id:
            raise FeishuAPIError(f"Cannot find document_id in create document response: {payload}")
        doc_url = (
            document.get("url")
            or document.get("document_url")
            or data.get("url")
            or self.doc_url_template.format(tenant_domain=self.tenant_domain, document_id=document_id)
        )
        return str(document_id), str(doc_url)

    def append_text_blocks(self, *, document_id: str, markdown_text: str, block_id: str | None = None) -> None:
        block_id = block_id or document_id
        blocks = markdown_to_feishu_text_blocks(markdown_text)
        # Feishu Docx create block API is rate-limited. Keep batches small and slow.
        for i in range(0, len(blocks), 20):
            batch = blocks[i : i + 20]
            path = f"docx/v1/documents/{document_id}/blocks/{block_id}/children"
            params = {"client_token": str(uuid.uuid4())}
            self._post_openapi(path, {"index": -1, "children": batch}, params=params)
            time.sleep(0.45)

    def send_group_webhook(self, text: str) -> None:
        if not self.webhook_url:
            raise FeishuAPIError("FEISHU_GROUP_WEBHOOK is empty")
        body: dict[str, Any] = {"msg_type": "text", "content": {"text": text}}
        if self.webhook_secret:
            timestamp = str(int(time.time()))
            body["timestamp"] = timestamp
            body["sign"] = self._webhook_sign(timestamp, self.webhook_secret)
        resp = self.session.post(self.webhook_url, json=body, timeout=self.timeout_seconds)
        self._raise_on_http(resp, "group webhook")
        try:
            payload = resp.json()
        except ValueError:
            return
        code = payload.get("code") or payload.get("StatusCode") or 0
        if code not in (0, "0"):
            raise FeishuAPIError(f"Feishu group webhook error: {payload}")

    @staticmethod
    def _webhook_sign(timestamp: str, secret: str) -> str:
        string_to_sign = f"{timestamp}\n{secret}".encode("utf-8")
        digest = hmac.new(string_to_sign, b"", digestmod=hashlib.sha256).digest()
        return base64.b64encode(digest).decode("utf-8")


def markdown_to_feishu_text_blocks(markdown_text: str, max_chars: int = 1800) -> list[dict[str, Any]]:
    """Convert Markdown into plain Feishu text blocks.

    This intentionally writes plain text instead of relying on complex rich-block conversion.
    It is robust for automated reports and avoids tables/images/files that carry extra limits.
    """
    chunks: list[str] = []
    current = ""
    paragraphs = markdown_text.replace("\r\n", "\n").split("\n\n")
    for para in paragraphs:
        para = para.strip("\n")
        if not para:
            continue
        if len(para) > max_chars:
            while para:
                part, para = para[:max_chars], para[max_chars:]
                chunks.append(part)
            continue
        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) > max_chars:
            chunks.append(current)
            current = para
        else:
            current = candidate
    if current:
        chunks.append(current)
    if not chunks:
        chunks = ["本轮无候选。"]
    return [
        {
            "block_type": 2,
            "text": {
                "elements": [
                    {
                        "text_run": {
                            "content": chunk,
                            "text_element_style": {},
                        }
                    }
                ],
                "style": {},
            },
        }
        for chunk in chunks
    ]
