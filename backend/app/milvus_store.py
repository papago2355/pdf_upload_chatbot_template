"""
Milvus 2.4 hybrid store: dense + sparse vectors, both from BGE-M3.
Uses MilvusClient v2 API with AnnSearchRequest + RRFRanker hybrid search.
"""
from __future__ import annotations

import logging

from pymilvus import (
    MilvusClient,
    DataType,
    AnnSearchRequest,
    RRFRanker,
)

from .config import get_settings

log = logging.getLogger(__name__)

DENSE_DIM = 1024  # bge-m3


class MilvusStore:
    def __init__(self) -> None:
        s = get_settings()
        self.client = MilvusClient(uri=s.milvus_uri)
        self.collection = s.milvus_collection
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        if self.client.has_collection(self.collection):
            return

        schema = self.client.create_schema(auto_id=True, enable_dynamic_field=False)
        schema.add_field("id", DataType.INT64, is_primary=True)
        schema.add_field("file_name", DataType.VARCHAR, max_length=512)
        schema.add_field("doc_id", DataType.VARCHAR, max_length=128)
        schema.add_field("page_start", DataType.INT32)
        schema.add_field("page_end", DataType.INT32)
        schema.add_field("ordinal", DataType.INT32)
        schema.add_field("context", DataType.VARCHAR, max_length=4096)
        schema.add_field("text", DataType.VARCHAR, max_length=8192)
        schema.add_field("dense_vec", DataType.FLOAT_VECTOR, dim=DENSE_DIM)
        schema.add_field("sparse_vec", DataType.SPARSE_FLOAT_VECTOR)

        index_params = self.client.prepare_index_params()
        index_params.add_index(
            field_name="dense_vec",
            index_type="HNSW",
            metric_type="COSINE",
            params={"M": 16, "efConstruction": 200},
        )
        index_params.add_index(
            field_name="sparse_vec",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
        )
        self.client.create_collection(
            collection_name=self.collection,
            schema=schema,
            index_params=index_params,
            consistency_level="Strong",
        )
        log.info("created milvus collection %s", self.collection)

    # ---- writes ----
    def insert(self, rows: list[dict]) -> None:
        if not rows:
            return
        self.client.insert(collection_name=self.collection, data=rows)

    def delete_by_file(self, file_name: str) -> int:
        safe = file_name.replace('"', '\\"')
        res = self.client.delete(
            collection_name=self.collection,
            filter=f'file_name == "{safe}"',
        )
        try:
            return int(res.get("delete_count", 0)) if isinstance(res, dict) else 0
        except Exception:
            return 0

    def list_files(self) -> list[dict]:
        rows = self.client.query(
            collection_name=self.collection,
            filter="",
            output_fields=["file_name"],
            limit=16384,
        )
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["file_name"]] = counts.get(r["file_name"], 0) + 1
        return [{"file_name": k, "chunks": v} for k, v in sorted(counts.items())]

    # ---- read ----
    def hybrid_search(
        self,
        query_dense: list[float],
        query_sparse: dict,
        top_k_dense: int,
        top_k_sparse: int,
        limit: int,
    ) -> list[dict]:
        dense_req = AnnSearchRequest(
            data=[query_dense],
            anns_field="dense_vec",
            param={"metric_type": "COSINE", "params": {"ef": 128}},
            limit=top_k_dense,
        )
        sparse_req = AnnSearchRequest(
            data=[query_sparse],
            anns_field="sparse_vec",
            param={"metric_type": "IP"},
            limit=top_k_sparse,
        )
        results = self.client.hybrid_search(
            collection_name=self.collection,
            reqs=[dense_req, sparse_req],
            ranker=RRFRanker(60),
            limit=limit,
            output_fields=[
                "file_name",
                "doc_id",
                "page_start",
                "page_end",
                "ordinal",
                "context",
                "text",
            ],
        )
        hits = results[0] if results else []
        out: list[dict] = []
        for h in hits:
            ent = h.get("entity", {}) if isinstance(h, dict) else {}
            out.append(
                {
                    "score": float(h.get("distance", 0.0)) if isinstance(h, dict) else 0.0,
                    **ent,
                }
            )
        return out
