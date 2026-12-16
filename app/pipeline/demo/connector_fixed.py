from datetime import datetime, timedelta, timezone

from runtime import AuthError, BaseConnector, ConnectorError, RateLimitError, UnifiedUser


class Connector(BaseConnector):
    """Calendly connector.

    Users:  GET /organization_memberships?organization=<org uri>  (cursor pagination)
    Usage:  GET /scheduled_events?organization=<org uri>&min_start_time=<30 days ago>
    Auth:   Authorization: Bearer <api_token>
    """

    app_name = "Calendly"
    PAGE_SIZE = 50

    # ------------------------------------------------------------------ auth
    def authenticate(self):
        token = self.secrets.get("api_token")
        if not token:
            raise AuthError("Missing 'api_token'. Add a Calendly personal access token with users:read scope.")
        self.http.default_headers["Authorization"] = f"Bearer {token}"
        me = self._get("/users/me")
        self.org_uri = (me.get("resource") or {}).get("current_organization")
        if not self.org_uri:
            raise ConnectorError("Could not find current_organization in /users/me response")
        self.log.info(f"Authenticated. Organization: {self.org_uri}")

    # ------------------------------------------------------------ http + errors
    def _get(self, path, params=None):
        r = self.http.get(path, params=params)
        if r.ok:
            return r.json()
        try:
            message = r.json().get("message", "")
        except Exception:
            message = r.text[:200]
        if r.status in (401, 403):
            raise AuthError(f"Calendly rejected the credentials ({r.status}): {message}. "
                            "Check the token is valid and has users:read and scheduled_events:read scopes.")
        if r.status == 429:
            raise RateLimitError("Calendly rate limit still exceeded after retries; try again later.")
        if r.status == 404:
            raise ConnectorError(f"Endpoint not found: {path}")
        raise ConnectorError(f"Calendly API error {r.status} on {path}: {message}")

    def _paginate(self, path, params):
        params = dict(params, count=self.PAGE_SIZE)
        page = 0
        while True:
            data = self._get(path, params)
            page += 1
            items = data.get("collection") or []
            self.log.info(f"{path}: page {page} returned {len(items)} items")
            yield from items
            next_token = (data.get("pagination") or {}).get("next_page_token")
            if not next_token:
                break
            params["page_token"] = next_token

    # ------------------------------------------------------------------ data
    def list_users(self):
        yield from self._paginate("/organization_memberships", {"organization": self.org_uri})

    def get_usage(self, raw_users):
        since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        counts, last_seen = {}, {}
        for event in self._paginate("/scheduled_events", {"organization": self.org_uri, "min_start_time": since}):
            start = event.get("start_time")
            for m in event.get("event_memberships") or []:
                uri = m.get("user")
                if not uri:
                    continue
                counts[uri] = counts.get(uri, 0) + 1
                if start and (uri not in last_seen or start > last_seen[uri]):
                    last_seen[uri] = start
        usage = {}
        for raw in raw_users:
            uri = (raw.get("user") or {}).get("uri")
            if uri:
                usage[uri] = {"usage_events_30d": counts.get(uri, 0), "last_active_at": last_seen.get(uri)}
        self.log.info(f"Usage collected for {len(usage)} users ({sum(1 for u in usage.values() if u['usage_events_30d'])} active in 30 days)")
        return usage

    def normalize_user(self, raw, usage):
        user = raw.get("user") or {}
        usage = usage or {}
        return UnifiedUser(
            external_id=user.get("uri") or raw.get("uri"),
            email=user.get("email"),
            name=user.get("name"),
            role=raw.get("role"),
            status="active",
            created_at=user.get("created_at"),
            last_active_at=usage.get("last_active_at"),
            usage_events_30d=usage.get("usage_events_30d"),
            license_type="paid seat",
            source_app="Calendly",
        )
