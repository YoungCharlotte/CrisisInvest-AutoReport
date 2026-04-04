"""Snapshot 治理数据客户端 — 无需 API Key"""
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, PROXY_URL

GRAPHQL_URL = "https://hub.snapshot.org/graphql"
TIMEOUT = 15


class SnapshotClient:
    def _query(self, gql: str, variables: dict = None) -> dict | None:
        payload = {"query": gql}
        if variables:
            payload["variables"] = variables
        try:
            r = httpx.post(GRAPHQL_URL, json=payload, timeout=TIMEOUT, proxy=PROXY_URL)
            r.raise_for_status()
            result = r.json()
            if "errors" in result:
                print(f"[Snapshot] GraphQL 错误: {result['errors']}")
                return None
            return result.get("data")
        except Exception as e:
            print(f"[Snapshot] 查询失败: {e}")
            return None

    def get_space(self, space_id: str) -> dict | None:
        """获取治理空间基本信息"""
        key = f"snapshot_space_{space_id}"
        cached = cache.get(key, CACHE_TTL["snapshot"])
        if cached is not None:
            return cached
        gql = """
        query Space($id: String!) {
          space(id: $id) {
            id
            name
            about
            network
            members
            admins
            followersCount
            proposalsCount
            votesCount
          }
        }
        """
        data = self._query(gql, {"id": space_id})
        if data and data.get("space"):
            cache.set(key, data["space"])
            return data["space"]
        return None

    def get_proposals(self, space_id: str, limit: int = 30) -> list | None:
        """获取提案列表"""
        key = f"snapshot_proposals_{space_id}_{limit}"
        cached = cache.get(key, CACHE_TTL["snapshot"])
        if cached is not None:
            return cached
        gql = """
        query Proposals($space: String!, $limit: Int!) {
          proposals(
            first: $limit,
            skip: 0,
            where: { space: $space },
            orderBy: "created",
            orderDirection: desc
          ) {
            id
            title
            state
            start
            end
            votes
            scores_total
            scores
            choices
            quorum
            type
            body
          }
        }
        """
        data = self._query(gql, {"space": space_id, "limit": limit})
        if data and data.get("proposals"):
            cache.set(key, data["proposals"])
            return data["proposals"]
        return None

    def get_votes(self, proposal_id: str, limit: int = 100) -> list | None:
        """获取提案投票详情"""
        key = f"snapshot_votes_{proposal_id}"
        cached = cache.get(key, CACHE_TTL["snapshot"])
        if cached is not None:
            return cached
        gql = """
        query Votes($proposal: String!, $limit: Int!) {
          votes(first: $limit, where: { proposal: $proposal }) {
            id
            voter
            vp
            choice
            created
          }
        }
        """
        data = self._query(gql, {"proposal": proposal_id, "limit": limit})
        if data and data.get("votes"):
            cache.set(key, data["votes"])
            return data["votes"]
        return None

    def search_space(self, project_name: str) -> list[dict]:
        """按项目名搜索 Snapshot Space"""
        key = f"snapshot_search_{project_name}"
        cached = cache.get(key, CACHE_TTL["snapshot"])
        if cached is not None:
            return cached
        gql = """
        query SearchSpaces($query: String!) {
          spaces(
            first: 10,
            where: { id_contains: $query }
          ) {
            id
            name
            followersCount
          }
        }
        """
        data = self._query(gql, {"query": project_name.lower()})
        results = []
        if data and data.get("spaces"):
            results = data["spaces"]
        cache.set(key, results)
        return results

    def get_governance_summary(self, space_id: str) -> dict:
        """获取治理概要统计"""
        space = self.get_space(space_id)
        proposals = self.get_proposals(space_id, limit=50)

        summary = {
            "space_id": space_id,
            "space_info": space,
            "total_proposals": 0,
            "active_proposals": 0,
            "passed_proposals": 0,
            "avg_participation_rate": None,
            "recent_proposals": [],
        }

        if not proposals:
            return summary

        summary["total_proposals"] = len(proposals)
        passed = [p for p in proposals if p.get("state") == "closed"]
        active = [p for p in proposals if p.get("state") == "active"]
        summary["passed_proposals"] = len(passed)
        summary["active_proposals"] = len(active)

        summary["recent_proposals"] = [
            {"title": p.get("title"), "state": p.get("state"), "votes": p.get("votes")}
            for p in proposals[:5]
        ]

        return summary
