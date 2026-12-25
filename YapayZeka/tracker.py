"""
Çoklu Nesne Takipçisi (Centroid Tracker + ID Atama + Paper/Plastic Oylama)
Konveyör banttan geçen her cisme benzersiz ID atar, kareler boyunca takip eder
ve çoklu kare oylaması ile SADECE 'paper' veya 'plastic' kararını kilitler.
"""

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.spatial import distance as dist


@dataclass
class TrackedObject:
    """Konveyör bantta takip edilen tek bir cismin durum kaydı."""

    object_id: int
    bbox: Tuple[int, int, int, int]      # (x, y, w, h)
    centroid: Tuple[int, int]            # (cx, cy)
    disappeared: int = 0
    frames_seen: int = 1
    votes: List[Tuple[str, float]] = field(default_factory=list)  # (category, conf)
    final_category: Optional[str] = None      # Sadece "paper" | "plastic"
    final_confidence: float = 0.0
    saved_to_json: bool = False

    def add_vote(self, category: str, confidence: float, min_votes: int = 5):
        """Yeni bir sınıflandırma oyu ekler; yeterli oya ulaşınca kararı kilitler."""
        if self.final_category is not None or category not in ("paper", "plastic"):
            return

        self.votes.append((category, confidence))

        if len(self.votes) >= min_votes:
            score_by_cat: Dict[str, float] = {"paper": 0.0, "plastic": 0.0}
            for cat, conf in self.votes:
                score_by_cat[cat] += conf

            winner_cat = "plastic" if score_by_cat["plastic"] >= score_by_cat["paper"] else "paper"
            winner_confs = [c for cat, c in self.votes if cat == winner_cat]
            self.final_category = winner_cat
            self.final_confidence = float(np.mean(winner_confs)) if winner_confs else 0.0


class CentroidTracker:
    """Bounding box merkezlerine göre kalıcı ID atayan hafif takipçi."""

    def __init__(self, max_disappeared: int = 20, max_distance: int = 110):
        self.next_object_id = 1
        self.objects: "OrderedDict[int, TrackedObject]" = OrderedDict()
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance

    def _register(self, bbox: Tuple[int, int, int, int], centroid: Tuple[int, int]):
        obj = TrackedObject(
            object_id=self.next_object_id,
            bbox=bbox,
            centroid=centroid,
        )
        self.objects[self.next_object_id] = obj
        self.next_object_id += 1

    def _deregister(self, object_id: int):
        if object_id in self.objects:
            del self.objects[object_id]

    def reset(self):
        """Tüm aktif nesneleri temizler (ID sayacı korunur)."""
        self.objects.clear()

    def update(self, bboxes: List[Tuple[int, int, int, int]]) -> "OrderedDict[int, TrackedObject]":
        """Yeni karedeki bounding box listesiyle aktif takip nesnelerini günceller."""
        if len(bboxes) == 0:
            for object_id in list(self.objects.keys()):
                self.objects[object_id].disappeared += 1
                if self.objects[object_id].disappeared > self.max_disappeared:
                    self._deregister(object_id)
            return self.objects

        input_centroids = np.zeros((len(bboxes), 2), dtype="int")
        for i, (x, y, w, h) in enumerate(bboxes):
            input_centroids[i] = (int(x + w / 2.0), int(y + h / 2.0))

        if len(self.objects) == 0:
            for i in range(len(bboxes)):
                self._register(bboxes[i], tuple(input_centroids[i]))
            return self.objects

        object_ids = list(self.objects.keys())
        object_centroids = np.array([self.objects[oid].centroid for oid in object_ids])

        D = dist.cdist(object_centroids, input_centroids)
        rows = D.min(axis=1).argsort()
        cols = D.argmin(axis=1)[rows]

        used_rows = set()
        used_cols = set()

        for row, col in zip(rows, cols):
            if row in used_rows or col in used_cols:
                continue
            if D[row, col] > self.max_distance:
                continue

            oid = object_ids[row]
            obj = self.objects[oid]
            obj.bbox = bboxes[col]
            obj.centroid = tuple(input_centroids[col])
            obj.disappeared = 0
            obj.frames_seen += 1

            used_rows.add(row)
            used_cols.add(col)

        unused_rows = set(range(D.shape[0])).difference(used_rows)
        unused_cols = set(range(D.shape[1])).difference(used_cols)

        for row in unused_rows:
            oid = object_ids[row]
            self.objects[oid].disappeared += 1
            if self.objects[oid].disappeared > self.max_disappeared:
                self._deregister(oid)

        for col in unused_cols:
            self._register(bboxes[col], tuple(input_centroids[col]))

        return self.objects
