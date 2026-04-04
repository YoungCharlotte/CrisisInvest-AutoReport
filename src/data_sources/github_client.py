"""GitHub API 客户端 — 5000次/小时"""
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, GITHUB_TOKEN, PROXY_URL

BASE_URL = "https://api.github.com"
TIMEOUT = 15


class GitHubClient:
    def _get(self, path: str, params: dict = None) -> Any | None:
        headers = {"Accept": "application/vnd.github+json"}
        if GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
        try:
            r = httpx.get(f"{BASE_URL}{path}", params=params, headers=headers,
                          timeout=TIMEOUT, proxy=PROXY_URL, follow_redirects=True)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[GitHub] 请求失败 {path}: {e}")
            return None

    def get_commit_activity(self, owner: str, repo: str) -> list | None:
        """近52周每周提交数"""
        key = f"gh_commits_{owner}_{repo}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get(f"/repos/{owner}/{repo}/stats/commit_activity")
        if data:
            cache.set(key, data)
        return data

    def get_contributors(self, owner: str, repo: str) -> list | None:
        """贡献者列表及提交量"""
        key = f"gh_contributors_{owner}_{repo}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get(f"/repos/{owner}/{repo}/stats/contributors")
        if data:
            cache.set(key, data)
        return data

    def get_releases(self, owner: str, repo: str, limit: int = 20) -> list | None:
        """Release 历史（路线图兑现率代理指标）"""
        key = f"gh_releases_{owner}_{repo}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get(f"/repos/{owner}/{repo}/releases", params={"per_page": limit})
        if data:
            cache.set(key, data)
        return data

    def get_repo_info(self, owner: str, repo: str) -> dict | None:
        """仓库基本信息"""
        key = f"gh_repo_{owner}_{repo}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get(f"/repos/{owner}/{repo}")
        if data:
            cache.set(key, data)
        return data

    def search_repos(self, project_name: str) -> list[dict]:
        """搜索项目仓库"""
        key = f"gh_search_{project_name}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get("/search/repositories", params={
            "q": project_name,
            "sort": "stars",
            "order": "desc",
            "per_page": 5,
        })
        if not data:
            return []
        results = []
        for item in data.get("items", []):
            results.append({
                "full_name": item.get("full_name"),
                "owner": item.get("owner", {}).get("login"),
                "name": item.get("name"),
                "stars": item.get("stargazers_count"),
                "description": item.get("description"),
            })
        cache.set(key, results)
        return results

    def get_org_repos(self, org: str) -> list | None:
        """获取组织所有核心仓库"""
        key = f"gh_org_repos_{org}"
        cached = cache.get(key, CACHE_TTL["github"])
        if cached is not None:
            return cached
        data = self._get(f"/orgs/{org}/repos", params={"sort": "updated", "per_page": 30})
        if data:
            cache.set(key, data)
        return data

    def get_dev_summary(self, org: str, repos: list[str]) -> dict:
        """汇总组织开发活跃度"""
        total_commits_last_4w = 0
        total_active_contributors = set()
        all_releases = []

        for repo in repos:
            activity = self.get_commit_activity(org, repo)
            if activity:
                recent = activity[-4:] if len(activity) >= 4 else activity
                total_commits_last_4w += sum(w.get("total", 0) for w in recent)

            contributors = self.get_contributors(org, repo)
            if contributors:
                for c in contributors:
                    weeks = c.get("weeks", [])
                    recent_weeks = weeks[-4:] if len(weeks) >= 4 else weeks
                    if any(w.get("c", 0) > 0 for w in recent_weeks):
                        total_active_contributors.add(c.get("author", {}).get("login"))

            releases = self.get_releases(org, repo, limit=5)
            if releases:
                for r in releases[:3]:
                    all_releases.append({
                        "repo": repo,
                        "tag": r.get("tag_name"),
                        "published_at": r.get("published_at"),
                        "name": r.get("name"),
                    })

        total_active_contributors.discard(None)

        return {
            "commits_last_4_weeks": total_commits_last_4w,
            "active_contributors_count": len(total_active_contributors),
            "recent_releases": sorted(all_releases, key=lambda x: x.get("published_at") or "", reverse=True)[:5],
        }
