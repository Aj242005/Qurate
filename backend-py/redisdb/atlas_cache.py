"""Shared short-lived state for the unmetered beta without a Redis integration."""
import hashlib
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


def _now():
    return datetime.now(timezone.utc)


class AtlasCache:
    """Only the operations used by RedisBasic. TTL cleanup is asynchronous,
    so all reads and one-shot consumption also enforce the deadline in the query.
    """
    def __init__(self, database):
        self.items = database["temporary_state"]
        self.items.create_index("expires", expireAfterSeconds=0)

    @staticmethod
    def _id(key):
        return hashlib.sha256(key.encode("utf8")).hexdigest()

    def _active(self, key):
        return {"_id": self._id(key), "expires": {"$gt": _now()}}

    def set(self, key, value, *, ex, nx=False):
        query = {"_id": self._id(key)}
        current = _now()
        if nx:
            query["expires"] = {"$lte": current}
        try:
            self.items.update_one(query, {"$set": {
                "value": value, "expires": current + timedelta(seconds=ex),
            }}, upsert=True)
            return True
        except DuplicateKeyError:
            if nx:
                return False
            raise

    def get(self, key):
        return (self.items.find_one(self._active(key)) or {}).get("value")

    def getdel(self, key):
        return (self.items.find_one_and_delete(self._active(key)) or {}).get("value")

    def delete(self, key):
        return self.items.delete_one({"_id": self._id(key)}).deleted_count

    def exists(self, key):
        return int(self.items.find_one(self._active(key), {"_id": 1}) is not None)

    def expire(self, key, seconds):
        return self.items.update_one(self._active(key), {
            "$set": {"expires": _now() + timedelta(seconds=seconds)}
        }).matched_count

    def incr(self, key):
        current = _now()
        return self.items.find_one_and_update({"_id": self._id(key)}, [{"$set": {
            "value": {"$cond": [{"$gt": ["$expires", current]}, {"$add": ["$value", 1]}, 1]},
            "expires": current + timedelta(minutes=5),
        }}], upsert=True, return_document=ReturnDocument.AFTER)["value"]

    def hset(self, key, mapping):
        # Tokens are never persisted in clear text or used as dotted BSON keys.
        tokens = key.startswith("refresh:")
        fields = {self._id(k) if tokens else k: v for k, v in mapping.items()}
        current = _now()
        self.items.update_one({"_id": self._id(key)}, [{"$set": {
            "value": {"$mergeObjects": [
                {"$cond": [{"$gt": ["$expires", current]}, "$value", {}]},
                {"$literal": fields},
            ]},
            "expires": current + timedelta(seconds=604800 if tokens else 1800),
        }}], upsert=True)
        return len(fields)

    def hget(self, key, field):
        return self.hgetall(key).get(self._id(field) if key.startswith("refresh:") else field)

    def hgetall(self, key):
        return self.get(key) or {}
