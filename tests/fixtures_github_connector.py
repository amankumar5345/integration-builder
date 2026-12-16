# Example GitHub-style connector used by tests/test_link_pagination.py (written like an AI-generated one).
from runtime import BaseConnector, UnifiedUser, AuthError, ConnectorError, RateLimitError


class Connector(BaseConnector):
    app_name = "GitHub"

    def authenticate(self):
        token = self.secrets.get("api_token")
        if not token:
            raise AuthError("Missing api_token")
        self.http.default_headers["Authorization"] = "Bearer " + token
        self.http.default_headers["Accept"] = "application/vnd.github+json"
        orgs = self._get("/user/orgs")
        if not orgs:
            raise ConnectorError("Token user belongs to no organizations")
        self.org = orgs[0]["login"]
        self.log.info("Using organization " + self.org)

    def _get(self, url, params=None):
        r = self.http.get(url, params=params)
        if r.status in (401, 403):
            raise AuthError("GitHub rejected the token (%d). Needs read:org scope." % r.status)
        if r.status == 429:
            raise RateLimitError("Rate limited")
        if not r.ok:
            raise ConnectorError("GitHub error %d on %s" % (r.status, url))
        return r.json() if r.status != 204 else []

    def list_users(self):
        url, params, seen = "/orgs/%s/members" % self.org, {"per_page": 30}, set()
        while url and url not in seen:
            seen.add(url)
            r = self.http.get(url, params=params)
            if r.status in (401, 403):
                raise AuthError("GitHub rejected the token")
            if not r.ok:
                raise ConnectorError("GitHub error %d" % r.status)
            items = r.json()
            self.log.info("members page: %d" % len(items))
            yield from items
            url, params = self._next(r.headers.get("link", "")), None

    def _next(self, link):
        for part in link.split(","):
            if 'rel="next"' in part:
                return part[part.find("<") + 1: part.find(">")]
        return None

    def normalize_user(self, raw, usage):
        return UnifiedUser(external_id=str(raw["id"]), name=raw.get("login"), role="admin" if raw.get("site_admin") else "member",
                           status="active", license_type="org seat", source_app="GitHub")
